"""
本模块为下一只桌宠创建互不污染的私有制作工作区，并检查素材是否齐全。

职责范围：
- 从统一模板创建 `user_assets/pets/<pet-id>/`；
- 本地保存用户提供的图片或视频，图片可直接生成自拍成片；
- 为视频接受一张从原视频抽取的代表帧作为自拍成片；
- 默认建立升级基础款精灵路线，只有明确选择时才登记混合 Live2D 路线；
- 输出标准角色、八种动作、八相位走路和运行目录的固定路径；
- 要求每个动作从 2–3 个独立候选中选择，并记录肢体完整性质检；
- 校验可选养成玩法、多帧扩展动作与八向视线配置，使额外能力仍由每宠物 JSON 驱动；
- 校验默认关闭的休息提醒、喝水、久坐和角色番茄钟配置；
- 检查透明通道、走路画布一致性和必需文件，但不代替人工视觉验收。

本工具不访问网络、不覆盖已有工作区，也不把私有素材复制到公开 `assets/`。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageOps
from onepic_desktop_pet.care import (
    care_config_sha256,
    normalize_care_config,
)
from onepic_desktop_pet.break_scheduler import (
    canonical_break_reminder_manifest,
)
from onepic_desktop_pet.workflow import (
    character_is_approved,
    interaction_is_approved,
    load_workflow as load_gate_state,
    require_character_approved,
    walk_is_approved,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
USER_ROOT = Path(
    os.environ.get("ONEPIC_USER_ROOT", PROJECT_ROOT / "user_assets")
).expanduser().resolve()
PETS_ROOT = USER_ROOT / "pets"
TEMPLATE_PATH = PROJECT_ROOT / "templates" / "pet-workspace" / "pet-config.json"
PET_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,47}$")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
PET_MODES = {
    "full-body",
    "half-body",
    "animal",
    "vehicle-seated",
    "static",
}
RENDERING_MODES = {"sprite", "hybrid-live2d"}
ACTION_NAMES = (
    "wave",
    "happy",
    "selfie",
    "surprised",
    "annoyed",
    "sit",
    "sleep",
    "drag",
)
ACTION_REVIEW_CHECKS = (
    "limb_integrity",
    "single_action",
    "identity_consistency",
    "no_fused_props",
    "clean_silhouette",
)
WORKSPACE_DIRECTORIES = (
    "source",
    "candidate",
    "actions/key",
    "actions/candidates",
    "actions/transparent",
    "walk/key",
    "walk/frames",
    "review",
    "runtime",
    "backups",
)


def now_utc() -> str:
    """返回适合写入 JSON 的 UTC 时间。"""

    return datetime.now(UTC).isoformat(timespec="seconds")


def file_sha256(path: Path) -> str:
    """计算本地素材哈希，用于来源身份和确认门禁绑定。"""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def file_bundle_sha256(paths: list[Path]) -> str:
    """按文件名和内容哈希计算可重复的素材束哈希。"""

    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda item: item.as_posix()):
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_sha256(path).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def validate_pet_id(pet_id: str) -> str:
    """验证可移植的工作区标识符。"""

    value = pet_id.strip().lower()
    if not PET_ID_PATTERN.fullmatch(value):
        raise ValueError("pet-id 只能使用 2–48 位小写字母、数字、下划线或连字符")
    return value


def workspace_path(pet_id: str) -> Path:
    """返回指定桌宠的私有工作区路径。"""

    return PETS_ROOT / validate_pet_id(pet_id)


def load_config(workspace: Path) -> dict[str, Any]:
    """读取并向后兼容地验证工作区配置。"""

    path = workspace / "pet-config.json"
    if not path.is_file():
        raise FileNotFoundError(f"缺少工作区配置：{path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"工作区配置必须是 JSON 对象：{path}")
    required = {
        "pet_id",
        "canvas_size",
        "character_file",
        "actions_directory",
        "walk_directory",
        "runtime_directory",
        "review_directory",
    }
    missing = sorted(required - value.keys())
    if missing:
        raise ValueError(f"工作区配置缺少字段：{', '.join(missing)}")
    if value.get("pet_mode", "full-body") not in PET_MODES:
        raise ValueError(f"未知 pet_mode：{value.get('pet_mode')}")
    canvas = value.get("canvas_size")
    if (
        not isinstance(canvas, list)
        or len(canvas) != 2
        or any(not isinstance(item, int) or item < 64 for item in canvas)
    ):
        raise ValueError("canvas_size 必须包含两个不小于 64 的整数")
    value.setdefault("schema_version", 1)
    value.setdefault("pet_mode", "full-body")
    value.setdefault("selfie_required", True)
    value.setdefault("animation_recipe", "config/animation-recipe.v1.json")
    legacy_mass = str(value.get("visual_mass_normalization", "")).strip()
    value.setdefault(
        "visual_mass",
        {
            "mode": (
                "walk_median_safe"
                if legacy_mass in {"", "walk_median"}
                else legacy_mass
            ),
            "static_tolerance_ratio": 0.12,
            "transition_tolerance_ratio": 0.22,
            "minimum_target_ratio": 0.6,
            "exemptions": {
                "sleep": "躺卧姿态按配方目标质量检查",
                "sit": "坐下过程按声明式 mass_factor 检查",
            },
        },
    )
    value.setdefault(
        "walk_qa",
        {
            "minimum_shape_change_ratio": 0.012,
            "maximum_shared_scale_delta": 0.0,
            "minimum_body_rise_pixels": 2,
            "maximum_loop_seam_ratio": 2.0,
        },
    )
    value.setdefault(
        "touch_feedback",
        {
            "policy": "weighted_no_repeat",
            "branch_weights": {"shy": 0.55, "happy": 0.45},
            "throttle_ms": 1400,
            "repeat_click_behavior": "ignore_until_sequence_finishes",
        },
    )
    companion = value.setdefault("companion_behaviors", {})
    if not isinstance(companion, dict):
        raise ValueError("companion_behaviors 必须是 JSON 对象")
    break_reminders = value.setdefault("break_reminders", {})
    if not isinstance(break_reminders, dict):
        raise ValueError("break_reminders 必须是 JSON 对象")
    value["break_reminders"] = canonical_break_reminder_manifest(
        break_reminders
    )
    extensions = value.setdefault("extension_animations", {})
    if not isinstance(extensions, dict):
        raise ValueError("extension_animations 必须是 JSON 对象")
    directional = value.setdefault("directional_mouse_follow", {})
    if not isinstance(directional, dict):
        raise ValueError("directional_mouse_follow 必须是 JSON 对象")
    action_gate = value.setdefault(
        "action_source_gate",
        {
            "required": False,
            "minimum_candidates": 2,
            "maximum_candidates": 3,
            "checks": list(ACTION_REVIEW_CHECKS),
        },
    )
    if not isinstance(action_gate, dict):
        raise ValueError("action_source_gate 必须是 JSON 对象")
    action_gate.setdefault("required", False)
    action_gate.setdefault("minimum_candidates", 2)
    action_gate.setdefault("maximum_candidates", 3)
    action_gate.setdefault("checks", list(ACTION_REVIEW_CHECKS))
    minimum = int(action_gate["minimum_candidates"])
    maximum = int(action_gate["maximum_candidates"])
    if minimum < 2 or maximum < minimum or maximum > 3:
        raise ValueError("action_source_gate 候选数必须限定为 2–3 张")
    if set(action_gate["checks"]) != set(ACTION_REVIEW_CHECKS):
        raise ValueError("action_source_gate 质检项与当前契约不一致")
    return value


def save_selfie(source: Path, destination: Path) -> None:
    """把一张本地原图或原视频帧按原始像素保存为自拍 PNG。"""

    try:
        with Image.open(source) as image:
            converted = ImageOps.exif_transpose(image).convert("RGBA")
            converted.save(destination, "PNG", optimize=True)
    except (OSError, ValueError) as exc:
        raise ValueError(f"无法读取自拍来源图片：{source}：{exc}") from exc


def initialize_workspace(
    pet_id: str,
    *,
    display_name: str,
    source: Path | None,
    selfie_frame: Path | None,
    recommended_display_height: int,
    pet_mode: str = "full-body",
    rendering_mode: str = "sprite",
) -> Path:
    """创建新工作区，保存来源文件并写入配置。"""

    if pet_mode not in PET_MODES:
        raise ValueError(f"不支持的宠物模式：{pet_mode}")
    if rendering_mode not in RENDERING_MODES:
        raise ValueError(f"不支持的渲染路线：{rendering_mode}")
    workspace = workspace_path(pet_id)
    if workspace.exists():
        raise FileExistsError(f"工作区已经存在，拒绝覆盖：{workspace}")
    resolved_source: Path | None = None
    source_suffix = ""
    if source is not None:
        resolved_source = source.resolve()
        if not resolved_source.is_file():
            raise FileNotFoundError(f"找不到来源文件：{resolved_source}")
        source_suffix = resolved_source.suffix.lower()
        if source_suffix not in IMAGE_SUFFIXES | VIDEO_SUFFIXES:
            raise ValueError(f"暂不支持的来源格式：{source_suffix or '无扩展名'}")
    resolved_selfie: Path | None = None
    if selfie_frame is not None:
        resolved_selfie = selfie_frame.resolve()
        if not resolved_selfie.is_file():
            raise FileNotFoundError(f"找不到视频代表帧：{resolved_selfie}")

    workspace.mkdir(parents=True)
    for relative in WORKSPACE_DIRECTORIES:
        (workspace / relative).mkdir(parents=True, exist_ok=True)

    config = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    config.update(
        {
            "pet_id": validate_pet_id(pet_id),
            "display_name": display_name.strip() or pet_id,
            "recommended_display_height": min(
                600,
                max(120, int(recommended_display_height)),
            ),
            "pet_mode": pet_mode,
            "rendering_mode": rendering_mode,
            "created_at": now_utc(),
        }
    )

    source_copy: Path | None = None
    if resolved_source is not None:
        source_copy = workspace / "source" / f"original{source_suffix}"
        shutil.copy2(resolved_source, source_copy)
        config["source_type"] = (
            "image" if source_suffix in IMAGE_SUFFIXES else "video"
        )
        config["original_file"] = source_copy.relative_to(workspace).as_posix()

    selfie_path = workspace / "source" / "selfie.png"
    if resolved_selfie is not None:
        save_selfie(resolved_selfie, selfie_path)
    elif source_copy is not None and source_copy.suffix.lower() in IMAGE_SUFFIXES:
        save_selfie(source_copy, selfie_path)

    (workspace / "pet-config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    references: list[dict[str, str]] = []
    if source_copy is not None:
        references.append(
            {
                "path": source_copy.relative_to(workspace).as_posix(),
                "sha256": file_sha256(source_copy),
                "relationship": "same_subject",
            }
        )
    if selfie_path.is_file():
        references.append(
            {
                "path": selfie_path.relative_to(workspace).as_posix(),
                "sha256": file_sha256(selfie_path),
                "relationship": "same_subject_derived_view",
            }
        )
    workflow = {
        "version": 2,
        "pet_id": validate_pet_id(pet_id),
        "created_at": now_utc(),
        "source": {
            "subject_id": validate_pet_id(pet_id),
            "same_subject_policy": (
                "crop, frame removal, background removal and alternate angles "
                "remain the same subject"
            ),
            "references": references,
        },
        "character": {
            "status": "not_submitted",
            "candidate": None,
            "identity_features": [],
        },
        "walk": {"status": "not_generated", "preview": None},
    }
    (workspace / "workflow.json").write_text(
        json.dumps(workflow, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return workspace


def create_workspace_walk_review(workspace: Path) -> Path:
    """用工作区八帧走路生成第二个人工确认门禁预览。"""

    config = load_config(workspace)
    walk_root = workspace / str(config["walk_directory"])
    review_root = workspace / str(config["review_directory"])
    review_root.mkdir(parents=True, exist_ok=True)
    relatives: list[str] = []
    sizes: set[tuple[int, int]] = set()
    for index in range(1, 9):
        frame = walk_root / f"walk_{index:02d}.png"
        if not frame.is_file():
            raise FileNotFoundError(f"缺少走路帧：{frame}")
        result = inspect_image(frame, require_alpha=True)
        if result.get("failure"):
            raise ValueError(f"走路帧 {index} {result['failure']}")
        sizes.add(tuple(result["size"]))
        relatives.append(
            Path("..", str(config["walk_directory"]), frame.name).as_posix()
        )
    if len(sizes) != 1:
        raise ValueError(f"八帧走路画布尺寸不一致：{sorted(sizes)}")

    manifest_path = review_root / "walk-review-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {"animations": {"walk": relatives}},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    try:
        from .onepic_workflow import configure_pet, create_walk_review
    except ImportError:
        from onepic_workflow import configure_pet, create_walk_review

    configure_pet(str(config["pet_id"]))
    state = create_walk_review(manifest_path)
    global_preview = PROJECT_ROOT / str(state["walk"]["preview"])
    workspace_preview = review_root / "walk-user-review.gif"
    shutil.copy2(global_preview, workspace_preview)
    return workspace_preview


def inspect_image(path: Path, *, require_alpha: bool) -> dict[str, Any]:
    """返回图片尺寸和透明通道信息。"""

    with Image.open(path) as image:
        image.load()
        bands = image.getbands()
        has_alpha = "A" in bands or "transparency" in image.info
        result = {
            "path": path.as_posix(),
            "size": list(image.size),
            "mode": image.mode,
            "has_alpha": has_alpha,
        }
        if require_alpha and not has_alpha:
            result["failure"] = "缺少透明通道"
        return result


def _checked_workspace_file(workspace: Path, value: Path) -> Path:
    """解析工作区内文件，拒绝跨目录引用。"""

    path = value if value.is_absolute() else workspace / value
    resolved = path.resolve()
    workspace_root = workspace.resolve()
    if resolved == workspace_root or workspace_root not in resolved.parents:
        raise ValueError(f"动作候选路径越过当前工作区：{resolved}")
    if not resolved.is_file():
        raise FileNotFoundError(f"找不到动作候选：{resolved}")
    return resolved


def record_action_source_review(
    workspace: Path,
    *,
    action: str,
    candidates: list[Path],
    selected: Path,
    checks: dict[str, bool],
    confirmed: bool,
) -> dict[str, Any]:
    """将通过视觉质检的单动作候选原子写入正式素材。"""

    if not confirmed:
        raise ValueError("必须传入 --yes，且只能在逐张完成视觉质检后执行")
    if action not in ACTION_NAMES:
        raise ValueError(f"未知基础动作：{action}")
    require_character_approved(workspace / "workflow.json")
    config = load_config(workspace)
    gate = config["action_source_gate"]
    minimum = int(gate["minimum_candidates"])
    maximum = int(gate["maximum_candidates"])
    resolved_candidates = list(
        dict.fromkeys(_checked_workspace_file(workspace, path) for path in candidates)
    )
    if not minimum <= len(resolved_candidates) <= maximum:
        raise ValueError(
            f"动作 {action} 必须提供 {minimum}–{maximum} 个不同候选，"
            f"当前为 {len(resolved_candidates)} 个"
        )
    candidate_root = (workspace / "actions" / "candidates" / action).resolve()
    for path in resolved_candidates:
        if candidate_root not in path.parents:
            raise ValueError(
                f"动作 {action} 候选必须位于 {candidate_root}：{path}"
            )
        result = inspect_image(path, require_alpha=True)
        if result.get("failure"):
            raise ValueError(f"动作候选 {path.name} {result['failure']}")
    resolved_selected = _checked_workspace_file(workspace, selected)
    if resolved_selected not in resolved_candidates:
        raise ValueError("选中帧必须来自本次 2–3 个候选")
    normalized_checks = {
        name: checks.get(name) is True for name in ACTION_REVIEW_CHECKS
    }
    failed_checks = [name for name, passed in normalized_checks.items() if not passed]
    if failed_checks:
        raise ValueError(
            "动作源帧质检未通过，拒绝入库：" + ", ".join(failed_checks)
        )

    action_root = workspace / str(config["actions_directory"])
    destination = action_root / f"{action}.png"
    build_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    staging = workspace / "staging" / f"action-source-{action}-{build_id}"
    staging.mkdir(parents=True)
    staged = staging / destination.name
    shutil.copy2(resolved_selected, staged)
    backup: str | None = None
    if destination.is_file():
        backup_path = (
            workspace / "backups" / f"action-source-{action}-{build_id}" / destination.name
        )
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(destination, backup_path)
        backup = backup_path.relative_to(workspace).as_posix()
    destination.parent.mkdir(parents=True, exist_ok=True)
    staged.replace(destination)
    staging.rmdir()

    character = workspace / str(config["character_file"])
    review_root = workspace / str(config["review_directory"])
    review_root.mkdir(parents=True, exist_ok=True)
    manifest_path = review_root / "action-source-gate.json"
    manifest: dict[str, Any] = {"version": 1, "actions": {}}
    if manifest_path.is_file():
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            manifest = loaded
    entries = manifest.setdefault("actions", {})
    entry = {
        "status": "passed",
        "action": action,
        "reviewed_at": now_utc(),
        "review_kind": "frame_level_visual_anatomy_gate",
        "character_sha256": file_sha256(character),
        "candidate_count": len(resolved_candidates),
        "candidates": [
            {
                "path": path.relative_to(workspace).as_posix(),
                "sha256": file_sha256(path),
            }
            for path in resolved_candidates
        ],
        "selected": resolved_selected.relative_to(workspace).as_posix(),
        "selected_sha256": file_sha256(resolved_selected),
        "output": destination.relative_to(workspace).as_posix(),
        "output_sha256": file_sha256(destination),
        "checks": normalized_checks,
        "backup": backup,
    }
    entries[action] = entry
    manifest["updated_at"] = now_utc()
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return entry


def validate_action_source_gate(workspace: Path) -> list[str]:
    """验证每张正式动作都绑定了合格候选和解剖质检。"""

    config = load_config(workspace)
    gate = config["action_source_gate"]
    if gate.get("required") is not True:
        return []
    failures: list[str] = []
    manifest_path = workspace / str(config["review_directory"]) / "action-source-gate.json"
    if not manifest_path.is_file():
        return ["缺少动作源帧质检记录 action-source-gate.json"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"动作源帧质检记录无法解析：{exc}"]
    entries = manifest.get("actions", {}) if isinstance(manifest, dict) else {}
    if not isinstance(entries, dict):
        return ["动作源帧质检记录缺少 actions 对象"]
    character = workspace / str(config["character_file"])
    character_hash = file_sha256(character) if character.is_file() else None
    minimum = int(gate["minimum_candidates"])
    maximum = int(gate["maximum_candidates"])
    action_root = workspace / str(config["actions_directory"])
    for action in ACTION_NAMES:
        entry = entries.get(action)
        if not isinstance(entry, dict) or entry.get("status") != "passed":
            failures.append(f"动作 {action} 尚未通过源帧质检")
            continue
        count = entry.get("candidate_count")
        if not isinstance(count, int) or not minimum <= count <= maximum:
            failures.append(f"动作 {action} 候选数不是 {minimum}–{maximum}")
        checks = entry.get("checks", {})
        if not isinstance(checks, dict) or any(
            checks.get(name) is not True for name in ACTION_REVIEW_CHECKS
        ):
            failures.append(f"动作 {action} 肢体/单动作视觉质检不完整")
        if entry.get("character_sha256") != character_hash:
            failures.append(f"动作 {action} 质检未绑定当前标准角色")
        output = action_root / f"{action}.png"
        actual_hash = file_sha256(output) if output.is_file() else None
        if actual_hash != entry.get("output_sha256"):
            failures.append(f"动作 {action} 已在质检后被替换")
    return failures


def workspace_status(workspace: Path) -> dict[str, Any]:
    """汇总制作工作区的文件和门禁状态。"""

    config = load_config(workspace)
    character = workspace / str(config["character_file"])
    selfie = workspace / str(config["selfie_file"])
    action_root = workspace / str(config["actions_directory"])
    walk_root = workspace / str(config["walk_directory"])
    actions = {
        name: (action_root / f"{name}.png").is_file()
        for name in ACTION_NAMES
    }
    walk = {
        f"walk_{index:02d}.png": (
            walk_root / f"walk_{index:02d}.png"
        ).is_file()
        for index in range(1, 9)
    }
    workflow_path = workspace / "workflow.json"
    workflow: dict[str, Any] = {}
    if workflow_path.is_file():
        workflow = json.loads(workflow_path.read_text(encoding="utf-8"))
    action_gate_path = workspace / str(config["review_directory"]) / "action-source-gate.json"
    action_gate_count = 0
    if action_gate_path.is_file():
        action_gate = json.loads(action_gate_path.read_text(encoding="utf-8"))
        if isinstance(action_gate.get("actions"), dict):
            action_gate_count = sum(
                entry.get("status") == "passed"
                for entry in action_gate["actions"].values()
                if isinstance(entry, dict)
            )
    return {
        "pet_id": config["pet_id"],
        "workspace": str(workspace),
        "source_type": config.get("source_type", "unknown"),
        "selfie_required": bool(config.get("selfie_required", True)),
        "selfie_ready": selfie.is_file(),
        "character_ready": character.is_file(),
        "actions": actions,
        "walk": walk,
        "runtime_ready": (workspace / str(config["runtime_directory"]) / "manifest.json").is_file(),
        "character_gate": workflow.get("character", {}).get("status", "not_submitted"),
        "walk_gate": workflow.get("walk", {}).get("status", "not_generated"),
        "action_source_gate_required": config["action_source_gate"].get("required") is True,
        "action_source_gate_passed": action_gate_count,
    }


def validate_workspace(workspace: Path) -> dict[str, Any]:
    """严格检查构建所需的角色、动作和走路素材。"""

    config = load_config(workspace)
    status = workspace_status(workspace)
    failures: list[str] = []
    images: list[dict[str, Any]] = []
    selfie = workspace / str(config["selfie_file"])
    character = workspace / str(config["character_file"])
    action_root = workspace / str(config["actions_directory"])
    walk_root = workspace / str(config["walk_directory"])

    required_images = [("标准角色", character, True)]
    if bool(config.get("selfie_required", True)) or selfie.is_file():
        required_images.insert(0, ("自拍成片", selfie, False))
    for label, path, require_alpha in required_images:
        if not path.is_file():
            failures.append(f"缺少{label}：{path}")
            continue
        result = inspect_image(path, require_alpha=require_alpha)
        images.append(result)
        if result.get("failure"):
            failures.append(f"{label}{result['failure']}：{path}")

    for name in ACTION_NAMES:
        path = action_root / f"{name}.png"
        if not path.is_file():
            failures.append(f"缺少动作 {name}：{path}")
            continue
        result = inspect_image(path, require_alpha=True)
        images.append(result)
        if result.get("failure"):
            failures.append(f"动作 {name} {result['failure']}")

    walk_sizes: set[tuple[int, int]] = set()
    for index in range(1, 9):
        path = walk_root / f"walk_{index:02d}.png"
        if not path.is_file():
            failures.append(f"缺少走路帧：{path}")
            continue
        result = inspect_image(path, require_alpha=True)
        images.append(result)
        walk_sizes.add(tuple(result["size"]))
        if result.get("failure"):
            failures.append(f"走路帧 {index} {result['failure']}")
    if len(walk_sizes) > 1:
        failures.append(f"八帧走路画布尺寸不一致：{sorted(walk_sizes)}")

    failures.extend(validate_action_source_gate(workspace))

    return {
        "status": "passed" if not failures else "failed",
        "failures": failures,
        "summary": status,
        "images": images,
    }


def create_touch_transition_sources(workspace: Path) -> dict[str, Any]:
    """只复用已确认素材，确定性生成两张短促摸头过渡源图。"""

    require_character_approved(workspace / "workflow.json")
    config = load_config(workspace)
    action_root = workspace / str(config["actions_directory"])
    candidate = workspace / str(config["character_file"])
    surprised = action_root / "surprised.png"
    reaction = action_root / "happy.png"
    for label, path in (
        ("标准角色", candidate),
        ("惊讶动作", surprised),
        ("开心动作", reaction),
    ):
        if not path.is_file():
            raise FileNotFoundError(f"缺少{label}：{path}")

    try:
        from .build_pet_workspace import normalize_pose
    except ImportError:
        from build_pet_workspace import normalize_pose

    canvas_size = tuple(int(item) for item in config["canvas_size"])
    standing_height = int(config["standing_height"])
    with Image.open(candidate) as source:
        idle_frame = normalize_pose(
            source.convert("RGBA"),
            standing_height,
            canvas_size=canvas_size,
        )
    with Image.open(surprised) as source:
        surprised_frame = normalize_pose(
            source.convert("RGBA"),
            standing_height,
            canvas_size=canvas_size,
        )
    with Image.open(reaction) as source:
        reaction_frame = normalize_pose(
            source.convert("RGBA"),
            standing_height,
            canvas_size=canvas_size,
        )

    reaction_matches_idle = (
        ImageChops.difference(reaction_frame, idle_frame).getbbox() is None
    )
    if reaction_matches_idle:
        method = "deterministic_hold_when_reaction_matches_idle"
        outputs = {
            "touch_soften.png": reaction_frame.copy(),
            "touch_return.png": idle_frame.copy(),
        }
    else:
        method = "deterministic_crossfade_of_approved_frames"
        outputs = {
            "touch_soften.png": Image.blend(
                surprised_frame,
                reaction_frame,
                0.58,
            ),
            "touch_return.png": Image.blend(
                reaction_frame,
                idle_frame,
                0.62,
            ),
        }
    build_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    staging = workspace / "staging" / f"touch-transitions-{build_id}"
    staging.mkdir(parents=True)
    backups: dict[str, str] = {}
    try:
        for name, image in outputs.items():
            image.save(staging / name, "PNG", optimize=True)
        backup_root = workspace / "backups" / f"touch-transitions-{build_id}"
        for name in outputs:
            destination = action_root / name
            if destination.is_file():
                backup_root.mkdir(parents=True, exist_ok=True)
                backup = backup_root / name
                shutil.copy2(destination, backup)
                backups[name] = backup.relative_to(workspace).as_posix()
            (staging / name).replace(destination)
    except Exception:
        failed = workspace / "failed-builds" / f"touch-transitions-{build_id}"
        failed.parent.mkdir(parents=True, exist_ok=True)
        if staging.exists():
            staging.rename(failed)
        raise
    if staging.exists():
        staging.rmdir()
    return {
        "status": "created",
        "method": method,
        "files": {
            name: {
                "path": (action_root / name).relative_to(workspace).as_posix(),
                "sha256": file_sha256(action_root / name),
            }
            for name in outputs
        },
        "backups": backups,
    }


def validate_workflow_bindings(workspace: Path) -> list[str]:
    """验证每宠物审批确实绑定当前候选、走路、互动与扩展素材。"""

    config = load_config(workspace)
    state = load_gate_state(workspace / "workflow.json")
    failures: list[str] = []
    candidate = workspace / str(config["character_file"])
    if character_is_approved(state):
        actual = file_sha256(candidate) if candidate.is_file() else None
        if actual != state["character"].get("candidate_sha256"):
            failures.append("标准角色确认哈希与 candidate/approved.png 不一致")
    else:
        failures.append("标准角色确认门禁未通过")
    if walk_is_approved(state):
        walk_root = workspace / str(config["walk_directory"])
        paths = [walk_root / f"walk_{index:02d}.png" for index in range(1, 9)]
        if not all(path.is_file() for path in paths):
            failures.append("走路确认已存在但八帧素材不完整")
        else:
            actual = file_bundle_sha256(paths)
            if actual != state["walk"].get("asset_sha256"):
                failures.append("走路确认哈希与当前八帧素材束不一致")
    elif interaction_is_approved(state):
        preview_value = state["interaction"].get("preview")
        preview = PROJECT_ROOT / str(preview_value) if preview_value else None
        if preview is None or not preview.is_file():
            failures.append("替代互动确认预览不存在")
        elif file_sha256(preview) != state["interaction"].get("preview_sha256"):
            failures.append("替代互动确认哈希与预览不一致")
    else:
        failures.append("走路或替代互动确认门禁未通过")

    care = normalize_care_config(config.get("care_simulation", {}))
    if care.get("enabled") is True:
        feature = state.get("feature_status", {}).get("vpet_care_v1", {})
        actual_hash = care_config_sha256(care)
        if (
            not isinstance(feature, dict)
            or feature.get("status") != "activated"
            or feature.get("user_confirmed") is not True
            or feature.get("activation_allowed") is not True
            or feature.get("approved_config_sha256") != actual_hash
            or feature.get("config_sha256") != actual_hash
        ):
            failures.append("VPet 养成配置未确认或确认哈希与当前配置不一致")

    configured_extensions = {
        str(name): value
        for name, value in config.get("extension_animations", {}).items()
        if isinstance(value, dict) and value.get("enabled", False)
    }
    directional = config.get("directional_mouse_follow", {})
    gaze_enabled = bool(
        isinstance(directional, dict) and directional.get("enabled", False)
    )
    if configured_extensions or gaze_enabled:
        approvals = state.get("extension_approvals", {})
        approved_packs = [
            value
            for value in approvals.values()
            if isinstance(value, dict)
            and value.get("status") == "approved"
            and value.get("activation_allowed") is True
            and value.get("user_confirmed") is True
        ]
        if not approved_packs:
            failures.append("扩展动作确认门禁未通过")
            return failures

        workspace_root = workspace.resolve()

        def checked_paths(
            values: list[object],
            *,
            label: str,
        ) -> list[Path] | None:
            paths: list[Path] = []
            for value in values:
                path = (workspace / str(value)).resolve()
                if (
                    path != workspace_root
                    and workspace_root not in path.parents
                ):
                    failures.append(f"{label}素材路径越过宠物工作区")
                    return None
                if not path.is_file():
                    failures.append(f"{label}素材不完整：{path.name}")
                    return None
                paths.append(path)
            return paths

        def has_matching_approval(name: str, actual: str) -> bool:
            """允许不同批次分别批准动作，但每项都必须匹配当前帧束。"""

            for pack in approved_packs:
                items = pack.get("items", {})
                if not isinstance(items, dict):
                    continue
                item = items.get(name, {})
                if not isinstance(item, dict):
                    continue
                approved = item.get("approved_asset_sha256")
                if (
                    actual == approved
                    and item.get("asset_sha256") == approved
                ):
                    return True
            return False

        for name, extension in configured_extensions.items():
            raw_frames = extension.get("frames", [])
            paths = (
                checked_paths(raw_frames, label=f"扩展动作 {name}")
                if isinstance(raw_frames, list)
                else None
            )
            if paths is None:
                continue
            actual = file_bundle_sha256(paths)
            if not has_matching_approval(name, actual):
                failures.append(f"扩展动作 {name} 确认哈希与当前帧束不一致")

        if gaze_enabled:
            raw_frames = directional.get("frames", {})
            ordered_values = (
                [raw_frames[name] for name in sorted(raw_frames)]
                if isinstance(raw_frames, dict)
                else []
            )
            paths = checked_paths(ordered_values, label="八向视线")
            if paths is not None:
                actual = file_bundle_sha256(paths)
                if not has_matching_approval("gaze", actual):
                    failures.append("八向视线确认哈希与当前帧束不一致")
    return failures


def migrate_existing_workspace(workspace: Path) -> Path:
    """依据已通过 QA 和人工预览的历史项目生成素材绑定工作流。

    只有同时存在候选、八帧走路、38 帧运行清单、passed QA 和人工走路 GIF
    时才迁移，避免把未验收草稿误标为用户确认。
    """

    config = load_config(workspace)
    destination = workspace / "workflow.json"
    if destination.exists():
        raise FileExistsError(f"工作流已存在，拒绝覆盖：{destination}")
    candidate = workspace / str(config["character_file"])
    walk_root = workspace / str(config["walk_directory"])
    walks = [walk_root / f"walk_{index:02d}.png" for index in range(1, 9)]
    runtime_manifest = workspace / str(config["runtime_directory"]) / "manifest.json"
    review_root = workspace / str(config["review_directory"])
    qa_path = review_root / "assets-qa.json"
    walk_preview = review_root / "walk-user-review.gif"
    required = [candidate, runtime_manifest, qa_path, walk_preview, *walks]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError("迁移证据不完整：\n" + "\n".join(missing))
    qa = json.loads(qa_path.read_text(encoding="utf-8-sig"))
    manifest = json.loads(runtime_manifest.read_text(encoding="utf-8-sig"))
    frame_count = sum(
        len(paths) for paths in manifest.get("animations", {}).values()
    )
    if qa.get("status") != "passed" or frame_count != 38:
        raise ValueError("历史 runtime 必须有 passed QA 且基础运行帧恰好 38")
    candidate_hash = file_sha256(candidate)
    walk_hash = file_bundle_sha256(walks)
    preview_hash = file_sha256(walk_preview)
    state = {
        "version": 2,
        "pet_id": config["pet_id"],
        "migrated_at": now_utc(),
        "migration_evidence": [
            runtime_manifest.relative_to(workspace).as_posix(),
            qa_path.relative_to(workspace).as_posix(),
            walk_preview.relative_to(workspace).as_posix(),
        ],
        "source": {
            "subject_id": config["pet_id"],
            "references": [],
        },
        "character": {
            "status": "approved",
            "candidate": candidate.relative_to(PROJECT_ROOT).as_posix(),
            "candidate_sha256": candidate_hash,
            "approved_candidate_sha256": candidate_hash,
            "user_confirmed": True,
            "confirmation_method": "legacy_runtime_and_review_evidence",
        },
        "walk": {
            "status": "approved",
            "preview": walk_preview.relative_to(PROJECT_ROOT).as_posix(),
            "preview_sha256": preview_hash,
            "asset_sha256": walk_hash,
            "approved_asset_sha256": walk_hash,
            "asset_binding_kind": "walk_frame_bundle",
            "user_confirmed": True,
            "confirmation_method": "legacy_runtime_and_review_evidence",
        },
    }
    destination.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return destination


def parse_args() -> argparse.Namespace:
    """解析命令行参数。"""

    parser = argparse.ArgumentParser(description="创建和检查独立桌宠制作工作区")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="创建下一只桌宠工作区")
    init.add_argument("pet_id")
    init.add_argument("--display-name", default="")
    init.add_argument("--source", type=Path)
    init.add_argument("--selfie-frame", type=Path)
    init.add_argument("--recommended-display-height", type=int, default=220)
    init.add_argument(
        "--mode",
        choices=sorted(PET_MODES),
        default="full-body",
    )
    init.add_argument(
        "--rendering-mode",
        choices=sorted(RENDERING_MODES),
        default="sprite",
        help="默认 sprite；只有用户明确要求 Live2D 时使用 hybrid-live2d",
    )

    action_review = commands.add_parser(
        "action-review",
        help="将 2–3 个单动作候选中逐张质检后的合格帧入库",
    )
    action_review.add_argument("pet_id")
    action_review.add_argument("--action", choices=ACTION_NAMES, required=True)
    action_review.add_argument("--candidate", type=Path, action="append", required=True)
    action_review.add_argument("--selected", type=Path, required=True)
    action_review.add_argument("--limb-integrity-ok", action="store_true")
    action_review.add_argument("--single-action-ok", action="store_true")
    action_review.add_argument("--identity-ok", action="store_true")
    action_review.add_argument("--no-fused-props", action="store_true")
    action_review.add_argument("--clean-silhouette", action="store_true")
    action_review.add_argument("--yes", action="store_true")

    for name in (
        "status",
        "validate",
        "walk-review",
        "touch-transitions",
        "migrate-existing",
    ):
        command = commands.add_parser(name, help=f"{name} 工作区")
        command.add_argument("pet_id")
    commands.add_parser("list", help="列出本地桌宠工作区")
    return parser.parse_args()


def main() -> int:
    """执行工作区命令。"""

    args = parse_args()
    if args.command == "init":
        workspace = initialize_workspace(
            args.pet_id,
            display_name=args.display_name,
            source=args.source,
            selfie_frame=args.selfie_frame,
            recommended_display_height=args.recommended_display_height,
            pet_mode=args.mode,
            rendering_mode=args.rendering_mode,
        )
        print(f"已创建私有桌宠工作区：{workspace}")
        if not (workspace / "source" / "selfie.png").is_file():
            print("视频来源还需要从原视频抽取一张代表帧作为 source/selfie.png。")
        print("下一步：只生成 candidate/approved.png 的候选版本并让用户确认。")
        return 0
    if args.command == "list":
        PETS_ROOT.mkdir(parents=True, exist_ok=True)
        for path in sorted(PETS_ROOT.iterdir()):
            if path.is_dir() and (path / "pet-config.json").is_file():
                print(path.name)
        return 0

    workspace = workspace_path(args.pet_id)
    if args.command == "status":
        report = workspace_status(workspace)
    elif args.command == "validate":
        report = validate_workspace(workspace)
    elif args.command == "action-review":
        report = record_action_source_review(
            workspace,
            action=args.action,
            candidates=args.candidate,
            selected=args.selected,
            checks={
                "limb_integrity": args.limb_integrity_ok,
                "single_action": args.single_action_ok,
                "identity_consistency": args.identity_ok,
                "no_fused_props": args.no_fused_props,
                "clean_silhouette": args.clean_silhouette,
            },
            confirmed=args.yes,
        )
    elif args.command == "migrate-existing":
        path = migrate_existing_workspace(workspace)
        print(f"已迁移历史工作区审批：{path}")
        return 0
    elif args.command == "touch-transitions":
        report = create_touch_transition_sources(workspace)
    else:
        preview = create_workspace_walk_review(workspace)
        print(f"走路确认预览：{preview}")
        print("请暂停并让用户查看；只有明确确认后才能运行 approve-walk --yes。")
        return 0
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("status", "passed") != "failed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
