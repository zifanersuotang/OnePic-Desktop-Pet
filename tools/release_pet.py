"""
本模块准备最小化打包素材，并验证完整目录 ZIP 的隐私、运行默认值、CRC 与 SHA-256。

它不生成图片、不上传网络；private-local、share-with-approved-selfie 和
share-no-selfie 三种模式都只复制运行时、最小审批状态及按策略允许的自拍。
原始参考、视频、候选、草稿、备份和客户工作区永不进入发布暂存区。
智能陪伴的 SQLite 数据库与 DPAPI 密文也属于用户本地数据，扫描时
会按扩展名与文件头特征硬性拒绝，并检查任意盘符或 UNC 绝对路径。
活动区域属于用户本机偏好；分享构建必须默认关闭且不能预置制作者屏幕坐标。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import zlib
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from onepic_desktop_pet.workflow import (
    character_is_approved,
    interaction_is_approved,
    load_workflow,
    require_custom_pet_approved,
    walk_is_approved,
)

try:
    from .pet_workspace import file_sha256, load_config, workspace_path
except ImportError:
    from pet_workspace import file_sha256, load_config, workspace_path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRIVACY_MODES = {
    "private-local",
    "share-with-approved-selfie",
    "share-no-selfie",
}
FORBIDDEN_SUFFIXES = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".webm",
    ".psd",
    ".kra",
    ".sqlite",
    ".sqlite3",
    ".dpapi",
}
FORBIDDEN_PARTS = {
    "source",
    "candidate",
    "drafts",
    "backups",
    "failed-builds",
    "staging",
}
TEXT_SUFFIXES = {".json", ".txt", ".md", ".ini", ".yaml", ".yml", ".cfg"}
ABSOLUTE_PATH_PATTERN = re.compile(
    r"(?:"
    r"(?<![A-Za-z0-9+.-])[A-Za-z]:[\\/]{1,2}(?![\\/])"
    r"|\\\\[^\\\s]+\\[^\\\s]+"
    r")",
    re.IGNORECASE,
)
PRIVATE_FILE_SIGNATURES = {
    b"SQLite format 3\x00": "SQLite 数据库文件头",
    b"ONEPIC-DPAPI": "OnePic DPAPI 密文文件头",
}


def validate_release_settings(path: Path | None = None) -> dict[str, Any]:
    """验证发布默认设置未启用活动区域或携带本机屏幕坐标。"""

    settings_path = path or PROJECT_ROOT / "config" / "settings.json"
    if not settings_path.is_file():
        raise FileNotFoundError(f"发布默认设置不存在：{settings_path}")
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"发布默认设置无法读取：{exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("发布默认设置必须是 JSON 对象")
    if data.get("movement_region_enabled") is not False:
        raise RuntimeError("分享包的活动区域默认开关必须明确为 false")
    if data.get("movement_region") is not None:
        raise RuntimeError("分享包不得预置制作者机器的活动区域坐标")
    return {
        "status": "passed",
        "movement_region_enabled": False,
        "movement_region": None,
    }


def _minimal_workflow(state: dict[str, Any]) -> dict[str, Any]:
    """返回运行门禁所需的最小、无来源路径审批状态。"""

    if not character_is_approved(state):
        raise RuntimeError("角色确认门禁未通过")
    character = state["character"]
    packaged: dict[str, Any] = {
        "version": 2,
        "pet_id": state.get("pet_id"),
        "character": {
            "status": "approved",
            "user_confirmed": True,
            "candidate_sha256": character["candidate_sha256"],
            "approved_candidate_sha256": character[
                "approved_candidate_sha256"
            ],
        },
    }
    if interaction_is_approved(state):
        interaction = state["interaction"]
        packaged["interaction"] = {
            "status": "approved",
            "user_confirmed": True,
            "mode": interaction["mode"],
            "preview_sha256": interaction["preview_sha256"],
            "approved_asset_sha256": interaction["approved_asset_sha256"],
        }
    elif walk_is_approved(state):
        walk = state["walk"]
        asset_hash = walk.get("asset_sha256") or walk["preview_sha256"]
        packaged["walk"] = {
            "status": "approved",
            "user_confirmed": True,
            "asset_sha256": asset_hash,
            "approved_asset_sha256": asset_hash,
        }
    else:
        raise RuntimeError("走路或替代互动门禁未通过")
    return packaged


def privacy_scan(root: Path) -> dict[str, Any]:
    """扫描私密目录、危险扩展名/文件头和任意本机绝对路径。"""

    failures: list[str] = []
    files: list[str] = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        files.append(relative)
        relative_parts = path.relative_to(root).parts
        lowered_parts = {part.lower() for part in relative_parts}
        is_bundled_vendor_runtime = (
            bool(relative_parts)
            and relative_parts[0].lower() == "_internal"
        )
        if not is_bundled_vendor_runtime and lowered_parts & FORBIDDEN_PARTS:
            failures.append(f"{relative}: 包含禁止的私密目录名")
        if path.suffix.lower() in FORBIDDEN_SUFFIXES:
            failures.append(f"{relative}: 禁止的私密/工程文件扩展名")
        try:
            with path.open("rb") as stream:
                header = stream.read(32)
        except OSError as exc:
            failures.append(f"{relative}: 无法读取文件头（{exc}）")
        else:
            for signature, label in PRIVATE_FILE_SIGNATURES.items():
                if header.startswith(signature):
                    failures.append(f"{relative}: 检测到{label}")
        if path.suffix.lower() in TEXT_SUFFIXES:
            try:
                text = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                failures.append(f"{relative}: 文本文件不是稳定 UTF-8")
            else:
                if ABSOLUTE_PATH_PATTERN.search(text):
                    failures.append(f"{relative}: 包含本机绝对路径")
    return {
        "status": "passed" if not failures else "failed",
        "failures": failures,
        "file_count": len(files),
        "files": files,
    }


def prepare_package(
    pet_id: str,
    mode: str,
    output: Path,
) -> dict[str, Any]:
    """建立供 PyInstaller 使用的最小 user_assets 暂存树。"""

    if mode not in PRIVACY_MODES:
        raise ValueError(f"未知隐私模式：{mode}")
    release_settings = validate_release_settings()
    if output.exists():
        raise FileExistsError(f"发布暂存目录已存在，拒绝覆盖：{output}")
    workspace = workspace_path(pet_id)
    config = load_config(workspace)
    workflow_path = workspace / "workflow.json"
    state = require_custom_pet_approved(workflow_path)
    runtime = workspace / str(config["runtime_directory"])
    qa_path = workspace / str(config["review_directory"]) / "assets-qa.json"
    if not runtime.is_dir() or not qa_path.is_file():
        raise FileNotFoundError("缺少已装配 runtime 或 QA 报告")
    qa = json.loads(qa_path.read_text(encoding="utf-8-sig"))
    if qa.get("status") != "passed":
        raise RuntimeError("素材 QA 未通过，禁止发布")

    user_root = output / "user_assets"
    packaged_workflow = user_root / "pets" / pet_id / "workflow.json"
    packaged_workflow.parent.mkdir(parents=True)
    packaged_workflow.write_text(
        json.dumps(_minimal_workflow(state), ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    (user_root / "active-pet.json").write_text(
        json.dumps(
            {
                "version": 2,
                "pet_id": pet_id,
                "display_name": config["display_name"],
                "workflow": f"pets/{pet_id}/workflow.json",
                "package_mode": mode,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    shutil.copytree(runtime, user_root / "pet")

    selfie = workspace / str(config["selfie_file"])
    include_selfie = mode == "private-local" and selfie.is_file()
    if mode == "share-with-approved-selfie":
        approved_hash = (
            config.get("sharing", {}).get("selfie_approved_sha256")
            if isinstance(config.get("sharing"), dict)
            else None
        )
        actual_hash = file_sha256(selfie) if selfie.is_file() else None
        if not approved_hash or approved_hash != actual_hash:
            raise RuntimeError(
                "share-with-approved-selfie 需要 pet-config.json 中"
                " sharing.selfie_approved_sha256 明确匹配当前自拍"
            )
        include_selfie = True
    if include_selfie:
        if not selfie.is_file():
            raise FileNotFoundError(f"缺少允许打包的自拍：{selfie}")
        shutil.copy2(selfie, user_root / "selfie.png")

    scan = privacy_scan(output)
    if scan["status"] != "passed":
        raise RuntimeError("发布暂存隐私扫描失败：\n" + "\n".join(scan["failures"]))
    report = {
        "pet_id": pet_id,
        "mode": mode,
        "selfie_included": include_selfie,
        "base_frame_count": qa.get("base_frame_count", 38),
        "optional_touch_frame_count": qa.get("optional_touch_frame_count", 0),
        "extension_frame_count": qa.get("extension_frame_count", 0),
        "directional_frame_count": qa.get("directional_frame_count", 0),
        "total_frame_count": qa.get("total_frame_count", qa.get("frame_count")),
        "total_asset_frame_count": qa.get(
            "total_asset_frame_count",
            qa.get("frame_count", qa.get("total_frame_count")),
        ),
        "release_settings": release_settings,
        "privacy_scan": scan,
    }
    (output / "package-preparation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def finalize_release(
    pet_id: str,
    mode: str,
    distribution: Path,
    output_directory: Path,
    *,
    preparation_report: Path | None = None,
    tests_passed: bool = False,
    source_smoke_passed: bool = False,
    packaged_smoke_passed: bool = False,
    hybrid_pet_window_smoke_passed: bool = False,
) -> dict[str, Any]:
    """压缩完整目录并验证逐文件 SHA/CRC、ZIP CRC 和归档 SHA。"""

    if not (distribution / "OnePicDesktopPet.exe").is_file():
        raise FileNotFoundError("dist/OnePicDesktopPet 缺少主程序")
    release_settings = validate_release_settings(
        distribution / "_internal" / "config" / "settings.json"
    )
    scan = privacy_scan(distribution)
    if scan["status"] != "passed":
        raise RuntimeError("打包目录隐私扫描失败：\n" + "\n".join(scan["failures"]))
    preparation: dict[str, Any] | None = None
    if preparation_report is not None:
        preparation = json.loads(
            preparation_report.read_text(encoding="utf-8-sig")
        )
        if (
            preparation.get("pet_id") != pet_id
            or preparation.get("mode") != mode
        ):
            raise RuntimeError("发布准备报告与当前 pet-id/隐私模式不一致")
    output_directory.mkdir(parents=True, exist_ok=True)
    archive = output_directory / f"OnePicDesktopPet-{pet_id}-{mode}.zip"
    if archive.exists():
        raise FileExistsError(f"发布 ZIP 已存在，拒绝覆盖：{archive}")

    records: list[dict[str, Any]] = []
    files = sorted(path for path in distribution.rglob("*") if path.is_file())
    with zipfile.ZipFile(
        archive,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as bundle:
        for path in files:
            relative = Path(distribution.name) / path.relative_to(distribution)
            data = path.read_bytes()
            bundle.writestr(relative.as_posix(), data)
            records.append(
                {
                    "path": relative.as_posix(),
                    "size": len(data),
                    "crc32": f"{zlib.crc32(data) & 0xFFFFFFFF:08X}",
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
    with zipfile.ZipFile(archive, "r") as bundle:
        failed_member = bundle.testzip()
        if failed_member:
            raise RuntimeError(f"ZIP CRC 校验失败：{failed_member}")
        zip_records = {item.filename: item for item in bundle.infolist()}
        for record in records:
            info = zip_records.get(record["path"])
            if info is None or f"{info.CRC:08X}" != record["crc32"]:
                raise RuntimeError(f"ZIP 条目 CRC 不一致：{record['path']}")

    archive_sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    report = {
        "schema_version": 1,
        "pet_id": pet_id,
        "privacy_mode": mode,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "delivery": archive.name,
        "directory": distribution.name,
        "file_count": len(records),
        "archive_size": archive.stat().st_size,
        "archive_sha256": archive_sha,
        "zip_crc": "passed",
        "verification": {
            "tests": "passed" if tests_passed else "not-recorded",
            "source_smoke": (
                "passed" if source_smoke_passed else "not-recorded"
            ),
            "packaged_exe_smoke": (
                "passed" if packaged_smoke_passed else "not-recorded"
            ),
            "hybrid_pet_window_smoke": (
                "passed"
                if hybrid_pet_window_smoke_passed
                else "not-applicable-or-not-recorded"
            ),
            "settings_scope": "isolated ONEPIC_SETTINGS_DIR",
            "companion_data_scope": "isolated ONEPIC_COMPANION_DATA_DIR",
        },
        "package_preparation": preparation,
        "release_settings": release_settings,
        "privacy_scan": scan,
        "files": records,
    }
    report_path = output_directory / f"release-report-{pet_id}-{mode}.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    markdown = output_directory / f"release-report-{pet_id}-{mode}.md"
    markdown.write_text(
        "\n".join(
            (
                f"# OnePic release report: {pet_id}",
                "",
                f"- Privacy mode: `{mode}`",
                f"- Delivery: `{archive.name}`",
                f"- Files: {len(records)}",
                f"- ZIP CRC: passed",
                f"- ZIP SHA-256: `{archive_sha}`",
                f"- Privacy scan: `{scan['status']}`",
                "- Movement region defaults: `disabled / null`",
                f"- Tests: `{report['verification']['tests']}`",
                f"- Source smoke: `{report['verification']['source_smoke']}`",
                "- Packaged EXE smoke: "
                f"`{report['verification']['packaged_exe_smoke']}`",
                "- Hybrid PetWindow smoke: "
                f"`{report['verification']['hybrid_pet_window_smoke']}`",
                "",
            )
        ),
        encoding="utf-8",
    )
    return {"archive": archive, "report": report_path, "details": report}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="准备并校验 OnePic 完整目录发布包")
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--pet-id", required=True)
    prepare.add_argument("--mode", choices=sorted(PRIVACY_MODES), required=True)
    prepare.add_argument("--output", type=Path, required=True)
    finalize = commands.add_parser("finalize")
    finalize.add_argument("--pet-id", required=True)
    finalize.add_argument("--mode", choices=sorted(PRIVACY_MODES), required=True)
    finalize.add_argument("--distribution", type=Path, required=True)
    finalize.add_argument("--output-directory", type=Path, required=True)
    finalize.add_argument("--preparation-report", type=Path)
    finalize.add_argument("--tests-passed", action="store_true")
    finalize.add_argument("--source-smoke-passed", action="store_true")
    finalize.add_argument("--packaged-smoke-passed", action="store_true")
    finalize.add_argument(
        "--hybrid-pet-window-smoke-passed",
        action="store_true",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.command == "prepare":
        result = prepare_package(
            args.pet_id,
            args.mode,
            args.output.resolve(),
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        result = finalize_release(
            args.pet_id,
            args.mode,
            args.distribution.resolve(),
            args.output_directory.resolve(),
            preparation_report=(
                args.preparation_report.resolve()
                if args.preparation_report is not None
                else None
            ),
            tests_passed=args.tests_passed,
            source_smoke_passed=args.source_smoke_passed,
            packaged_smoke_passed=args.packaged_smoke_passed,
            hybrid_pet_window_smoke_passed=(
                args.hybrid_pet_window_smoke_passed
            ),
        )
        print(result["archive"])
        print(result["report"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
