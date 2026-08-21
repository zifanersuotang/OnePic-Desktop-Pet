"""
本模块把已授权的高清 Live2D 透明捕获与早期已生成序列整理为 OnePic 正式扩展素材。

职责边界：
- 仅生成六个指定扩展序列，合计 33 张 560x500 透明 PNG；
- 对三个已有序列执行逐字节复制，对三个新序列从高清捕获单次 Lanczos 缩放；
- 逐序列生成 GIF、原尺寸联系表和包含哈希、透明边界、猪猪挂件溯源的报告；
- 先在隔离临时目录完成验证，目标序列只要已非空就整体拒绝，不覆盖历史。

本工具不修改 pet-config.json、workflow.json、walk/frames 或
actions/transparent；产物状态固定为 generated_pending_visual_review，不写入任何审批。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageDraw, ImageFont


CANVAS_SIZE = (560, 500)
STATUS = "generated_pending_visual_review"
SUMMARY_NAME = "extension-pack-33-report.json"
REQUIRED_ACCESSORY_ROLES = (
    "pig_ear_left",
    "pig_ear_right",
    "pig_nose",
)


@dataclass(frozen=True)
class Motion:
    """描述从高清关键姿态到目标画布的克制缩放和位移。"""

    scale_x: float = 1.0
    scale_y: float = 1.0
    offset_x: int = 0
    offset_y: int = 0


@dataclass(frozen=True)
class SequencePlan:
    """描述一个正式扩展序列的来源、节奏与输出帧。"""

    sequence: str
    source_kind: str
    presets: tuple[str, ...]
    motions: tuple[Motion, ...]
    duration_ms: int
    columns: int

    @property
    def frame_count(self) -> int:
        """返回序列物理帧数。"""

        return len(self.presets)


def sequence_plans() -> tuple[SequencePlan, ...]:
    """返回固定 33 帧正式扩展配方，不含侧走或跳跃语义。"""

    plans = (
        SequencePlan(
            "signature_hug_bear_v1",
            "generated_v1_copy",
            ("hug_bear",) * 4,
            (Motion(),) * 4,
            190,
            2,
        ),
        SequencePlan(
            "focus_writing_v1",
            "generated_v1_copy",
            ("writing",) * 6,
            (Motion(),) * 6,
            260,
            3,
        ),
        SequencePlan(
            "waiting_response_v1",
            "generated_v1_copy",
            ("waiting",) * 4,
            (Motion(),) * 4,
            320,
            2,
        ),
        SequencePlan(
            "customer_expressions_v1",
            "live2d_capture_normalized",
            ("neutral", "happy", "shy", "surprised", "annoyed", "curious"),
            (
                Motion(1.000, 1.000, 0, 0),
                Motion(1.002, 1.004, 0, -1),
                Motion(0.998, 0.996, -1, 2),
                Motion(1.003, 1.006, 0, -2),
                Motion(1.001, 0.999, -2, 1),
                Motion(0.999, 1.002, 2, 0),
            ),
            700,
            3,
        ),
        SequencePlan(
            "piggy_reaction_cycle_v1",
            "live2d_capture_normalized",
            ("neutral", "curious", "surprised", "shy", "happy"),
            (
                Motion(0.996, 0.994, 0, 3),
                Motion(1.000, 0.998, 1, 1),
                Motion(1.005, 1.006, 0, -2),
                Motion(1.002, 1.000, -1, 0),
                Motion(1.000, 1.003, 0, -1),
            ),
            480,
            3,
        ),
        SequencePlan(
            "maid_pose_showcase_v1",
            "live2d_capture_normalized",
            (
                "neutral",
                "wave",
                "selfie",
                "hug_bear",
                "writing",
                "waiting",
                "drag",
                "happy",
            ),
            (
                Motion(0.994, 0.992, -2, 3),
                Motion(1.000, 1.000, 0, 0),
                Motion(1.002, 1.002, 1, -1),
                Motion(1.000, 1.004, -1, -1),
                Motion(1.001, 0.998, 1, 1),
                Motion(0.998, 0.996, -1, 2),
                Motion(1.003, 1.002, 1, -1),
                Motion(0.997, 1.000, 2, 0),
            ),
            620,
            4,
        ),
    )
    counts = {plan.sequence: plan.frame_count for plan in plans}
    expected = {
        "signature_hug_bear_v1": 4,
        "focus_writing_v1": 6,
        "waiting_response_v1": 4,
        "customer_expressions_v1": 6,
        "piggy_reaction_cycle_v1": 5,
        "maid_pose_showcase_v1": 8,
    }
    if counts != expected or sum(counts.values()) != 33:
        raise AssertionError(f"内部扩展序列计数错误：{counts}")
    return plans


def now_utc() -> str:
    """返回秒级 UTC 时间。"""

    return datetime.now(UTC).isoformat(timespec="seconds")


def file_sha256(path: Path) -> str:
    """流式计算文件 SHA-256。"""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def pixel_sha256(image: Image.Image) -> str:
    """计算包含画布尺寸和 RGBA 像素的确定性哈希。"""

    rgba = image.convert("RGBA")
    digest = hashlib.sha256()
    digest.update(f"{rgba.width}x{rgba.height}:RGBA\n".encode("ascii"))
    digest.update(rgba.tobytes())
    return digest.hexdigest()


def file_bundle_sha256(paths: Iterable[Path]) -> str:
    """使用 OnePic 工作区的正式扩展批次哈希算法。"""

    digest = hashlib.sha256()
    for path in sorted((Path(item) for item in paths), key=lambda item: item.as_posix()):
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_sha256(path).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def ordered_frame_sha256(paths: Iterable[Path]) -> str:
    """计算显式携带帧序的补充哈希。"""

    digest = hashlib.sha256()
    for index, path in enumerate(paths, start=1):
        digest.update(f"{index:02d}:{path.name}:".encode("utf-8"))
        digest.update(file_sha256(path).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def _write_json(path: Path, value: dict[str, Any]) -> None:
    """以 UTF-8 写入稳定、可审计的 JSON。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _alpha_bbox(image: Image.Image) -> tuple[int, int, int, int]:
    """返回非透明轮廓；完全透明图像会被拒绝。"""

    bbox = image.convert("RGBA").getchannel("A").getbbox()
    if bbox is None:
        raise ValueError("图像完全透明")
    return bbox


def _relative_to_workspace(path: Path, workspace: Path) -> str:
    """返回使用正斜杠的私有工作区相对路径。"""

    return path.resolve().relative_to(workspace.resolve()).as_posix()


def _safe_root(workspace: Path, selected: Path, label: str) -> Path:
    """解析输出根并强制它位于当前宠物私有工作区内。"""

    workspace_root = workspace.resolve()
    target = selected.resolve() if selected.is_absolute() else (workspace_root / selected).resolve()
    if target == workspace_root or not target.is_relative_to(workspace_root):
        raise ValueError(f"{label}必须位于 workspace 内且不能等于 workspace 根")
    return target


def _assert_empty_destination(path: Path) -> None:
    """如目标已是非空目录或文件，则在任何生成前拒绝。"""

    if not path.exists():
        return
    if not path.is_dir():
        raise FileExistsError(f"目标已是文件，拒绝覆盖：{path}")
    if any(path.iterdir()):
        raise FileExistsError(f"目标序列已非空，拒绝覆盖：{path}")


def _load_json(path: Path) -> dict[str, Any]:
    """读取并确认 JSON 顶层是对象。"""

    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON 顶层不是对象：{path}")
    return value


def _capture_provenance(
    capture_report: dict[str, Any],
    capture_dir: Path,
) -> dict[str, dict[str, Any]]:
    """验证高清捕获哈希和猪猪挂件三层溯源。"""

    captures = capture_report.get("captures")
    if not isinstance(captures, list):
        raise ValueError("高清捕获报告缺少 captures 数组")
    result: dict[str, dict[str, Any]] = {}
    required = set(REQUIRED_ACCESSORY_ROLES)
    for entry in captures:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        name = entry["name"]
        source = capture_dir / f"{name}.png"
        if not source.is_file():
            continue
        reported_hash = entry.get("sha256")
        actual_hash = file_sha256(source)
        if reported_hash != actual_hash:
            raise ValueError(f"捕获文件哈希与报告不一致：{source}")
        runtime = entry.get("runtime_status")
        if not isinstance(runtime, dict) or runtime.get("accessoryReady") is not True:
            raise ValueError(f"捕获未记录猪猪挂件就绪：{source}")
        roles = runtime.get("accessoryRoles")
        if not isinstance(roles, list) or not required.issubset(set(roles)):
            raise ValueError(f"捕获缺少猪猪挂件必需角色：{source}")
        result[name] = {
            "source": source,
            "sha256": actual_hash,
            "pixel_size": entry.get("pixel_size"),
            "alpha_bbox": entry.get("alpha_bbox"),
            "accessory_ready": True,
            "accessory_roles": list(REQUIRED_ACCESSORY_ROLES),
        }
    return result


def _load_rgba(path: Path) -> Image.Image:
    """读取一张透明 PNG 并转为 RGBA。"""

    try:
        with Image.open(path) as opened:
            return opened.convert("RGBA")
    except OSError as exc:
        raise ValueError(f"无法读取 PNG：{path}：{exc}") from exc


def _render_high_resolution_capture(source: Image.Image, motion: Motion) -> Image.Image:
    """从原捕获的 alpha 轮廓直接单次缩放到 560x500，保持脚底基线。"""

    rgba = source.convert("RGBA")
    subject = rgba.crop(_alpha_bbox(rgba))
    max_width = CANVAS_SIZE[0] - 24
    max_height = CANVAS_SIZE[1] - 18
    base_scale = min(max_width / subject.width, max_height / subject.height)
    target_size = (
        max(1, round(subject.width * base_scale * motion.scale_x)),
        max(1, round(subject.height * base_scale * motion.scale_y)),
    )
    if target_size[0] > CANVAS_SIZE[0] - 4 or target_size[1] > CANVAS_SIZE[1] - 4:
        raise ValueError(f"变换后角色尺寸过大：{target_size}")
    subject = subject.resize(target_size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    x = (CANVAS_SIZE[0] - subject.width) // 2 + motion.offset_x
    y = CANVAS_SIZE[1] - subject.height - 8 + motion.offset_y
    if x < 0 or y < 0 or x + subject.width > CANVAS_SIZE[0] or y + subject.height > CANVAS_SIZE[1]:
        raise ValueError("角色变换将导致裁切")
    canvas.alpha_composite(subject, (x, y))
    return canvas


def _frame_metrics(image: Image.Image) -> dict[str, Any]:
    """计算透明轮廓、四边留白和非透明像素数。"""

    rgba = image.convert("RGBA")
    bbox = _alpha_bbox(rgba)
    margins = {
        "left": bbox[0],
        "top": bbox[1],
        "right": rgba.width - bbox[2],
        "bottom": rgba.height - bbox[3],
    }
    alpha = rgba.getchannel("A")
    histogram = alpha.histogram()
    corner_alpha = [
        alpha.getpixel((0, 0)),
        alpha.getpixel((rgba.width - 1, 0)),
        alpha.getpixel((0, rgba.height - 1)),
        alpha.getpixel((rgba.width - 1, rgba.height - 1)),
    ]
    if rgba.size != CANVAS_SIZE:
        raise ValueError(f"帧画布不是 560x500：{rgba.size}")
    if min(margins.values()) < 2:
        raise ValueError(f"帧轮廓距画布边缘小于 2px：{margins}")
    if any(corner_alpha):
        raise ValueError(f"画布角落不透明：{corner_alpha}")
    return {
        "pixel_size": list(rgba.size),
        "alpha_bbox": list(bbox),
        "margins": margins,
        "nontransparent_pixels": sum(histogram[1:]),
        "transparent_corners": True,
        "no_canvas_clipping": True,
    }


def _checkerboard(size: tuple[int, int], cell: int = 16) -> Image.Image:
    """创建用于透明边界目视检查的浅色棋盘格。"""

    canvas = Image.new("RGBA", size, (246, 248, 252, 255))
    draw = ImageDraw.Draw(canvas)
    alternate = (226, 231, 239, 255)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            if (x // cell + y // cell) % 2:
                draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=alternate)
    return canvas


def _make_preview(frames: list[Image.Image], path: Path, duration_ms: int) -> None:
    """生成原尺寸棋盘格 GIF，用于检查节奏、清晰度和透明边缘。"""

    preview_frames: list[Image.Image] = []
    for frame in frames:
        background = _checkerboard(CANVAS_SIZE)
        background.alpha_composite(frame.convert("RGBA"))
        preview_frames.append(background.convert("RGB"))
    path.parent.mkdir(parents=True, exist_ok=True)
    preview_frames[0].save(
        path,
        save_all=True,
        append_images=preview_frames[1:],
        duration=duration_ms,
        loop=0,
        disposal=2,
        optimize=False,
    )


def _make_contact_sheet(
    frames: list[Image.Image],
    labels: list[str],
    path: Path,
    columns: int,
) -> None:
    """以每帧 560x500 的原尺寸生成高清联系表。"""

    if not frames or len(frames) != len(labels):
        raise ValueError("联系表帧与标签数量不一致")
    label_height = 30
    rows = math.ceil(len(frames) / columns)
    sheet_size = (columns * CANVAS_SIZE[0], rows * (CANVAS_SIZE[1] + label_height))
    sheet = Image.new("RGBA", sheet_size, (31, 35, 43, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for index, (frame, label) in enumerate(zip(frames, labels, strict=True)):
        column = index % columns
        row = index // columns
        x = column * CANVAS_SIZE[0]
        y = row * (CANVAS_SIZE[1] + label_height)
        cell = _checkerboard(CANVAS_SIZE)
        cell.alpha_composite(frame.convert("RGBA"))
        sheet.alpha_composite(cell, (x, y))
        draw.rectangle(
            (x, y + CANVAS_SIZE[1], x + CANVAS_SIZE[0] - 1, y + CANVAS_SIZE[1] + label_height - 1),
            fill=(31, 35, 43, 255),
        )
        draw.text(
            (x + 8, y + CANVAS_SIZE[1] + 8),
            label,
            fill=(255, 255, 255, 255),
            font=font,
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, "PNG", optimize=True)


def _source_reports(workspace: Path) -> tuple[Path, dict[str, Any], Path, dict[str, Any]]:
    """返回高清捕获与早期 73 帧包的溯源报告。"""

    capture_report_path = workspace / "authoring/capture-presets-v1-run2/capture-presets-report.json"
    generated_report_path = workspace / "generated/live2d-sprite-pack-73/sprite-pack-73-report.json"
    if not capture_report_path.is_file():
        raise FileNotFoundError(f"缺少高清捕获报告：{capture_report_path}")
    if not generated_report_path.is_file():
        raise FileNotFoundError(f"缺少早期 73 帧包报告：{generated_report_path}")
    return (
        capture_report_path,
        _load_json(capture_report_path),
        generated_report_path,
        _load_json(generated_report_path),
    )


def _generated_frame_index(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """建立早期帧报告的相对路径索引。"""

    entries = report.get("frames")
    if not isinstance(entries, list):
        raise ValueError("早期 73 帧包报告缺少 frames 数组")
    return {
        entry["path"]: entry
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("path"), str)
    }


def _frame_entry(
    *,
    index: int,
    destination: Path,
    output_actions_root: Path,
    workspace: Path,
    image: Image.Image,
    source: Path,
    preset: str,
    source_kind: str,
    accessory: dict[str, Any],
    motion: Motion,
) -> dict[str, Any]:
    """构建一条带清晰度、哈希和挂件证据的帧报告。"""

    metrics = _frame_metrics(image)
    return {
        "index": index,
        "path": (output_actions_root / destination.name).relative_to(workspace).as_posix(),
        "file_sha256": file_sha256(destination),
        "pixel_sha256": pixel_sha256(image),
        **metrics,
        "source_kind": source_kind,
        "source_preset": preset,
        "source_path": _relative_to_workspace(source, workspace),
        "source_sha256": file_sha256(source),
        "normalization": (
            "byte_for_byte_copy_from_generated_v1"
            if source_kind == "generated_v1_copy"
            else "alpha_crop_then_single_pass_lanczos_to_560x500_bottom_anchor"
        ),
        "motion": {
            "scale_x": motion.scale_x,
            "scale_y": motion.scale_y,
            "offset_x": motion.offset_x,
            "offset_y": motion.offset_y,
        },
        "piggy_accessory": {
            "source_capture_ready": accessory["accessory_ready"],
            "roles": accessory["accessory_roles"],
            "constant_overlay_required": True,
        },
    }


def _build_sequence(
    plan: SequencePlan,
    *,
    workspace: Path,
    capture_dir: Path,
    capture_index: dict[str, dict[str, Any]],
    generated_index: dict[str, dict[str, Any]],
    stage_actions: Path,
    stage_review: Path,
    output_actions_root: Path,
    output_review_root: Path,
) -> tuple[dict[str, Any], list[Path], list[str]]:
    """在隔离目录构建一个扩展序列及其审查材料。"""

    action_dir = stage_actions / plan.sequence
    review_dir = stage_review / plan.sequence
    action_dir.mkdir(parents=True)
    review_dir.mkdir(parents=True)
    frames: list[Image.Image] = []
    frame_paths: list[Path] = []
    frame_entries: list[dict[str, Any]] = []
    source_names: list[str] = []

    for index, (preset, motion) in enumerate(
        zip(plan.presets, plan.motions, strict=True),
        start=1,
    ):
        accessory = capture_index.get(preset)
        if accessory is None:
            raise ValueError(f"溯源报告中缺少捕获预设：{preset}")
        if plan.source_kind == "generated_v1_copy":
            relative = f"frames/extensions/{plan.sequence}/{index:02d}.png"
            source = workspace / "generated/live2d-sprite-pack-73" / relative
            if not source.is_file():
                raise FileNotFoundError(f"缺少早期扩展帧：{source}")
            prior_entry = generated_index.get(relative)
            if prior_entry is None:
                raise ValueError(f"早期报告缺少帧记录：{relative}")
            if prior_entry.get("file_sha256") != file_sha256(source):
                raise ValueError(f"早期帧哈希与报告不一致：{source}")
            if prior_entry.get("resolved_preset") != preset:
                raise ValueError(
                    f"早期帧预设不符：{relative} -> {prior_entry.get('resolved_preset')}"
                )
            image = _load_rgba(source)
            destination = action_dir / f"{index:02d}.png"
            shutil.copy2(source, destination)
        else:
            source = Path(accessory["source"])
            source_image = _load_rgba(source)
            if source_image.width < 1000 or source_image.height < 1000:
                raise ValueError(f"高清 Live2D 捕获尺寸不足：{source} -> {source_image.size}")
            image = _render_high_resolution_capture(source_image, motion)
            destination = action_dir / f"{index:02d}.png"
            image.save(destination, "PNG", optimize=True)

        saved = _load_rgba(destination)
        entry = _frame_entry(
            index=index,
            destination=destination,
            output_actions_root=output_actions_root / plan.sequence,
            workspace=workspace,
            image=saved,
            source=source,
            preset=preset,
            source_kind=plan.source_kind,
            accessory=accessory,
            motion=motion,
        )
        if plan.source_kind == "generated_v1_copy" and entry["file_sha256"] != file_sha256(source):
            raise RuntimeError(f"逐字节复制验证失败：{destination}")
        frames.append(saved)
        frame_paths.append(destination)
        frame_entries.append(entry)
        source_names.append(preset)

    if len({entry["file_sha256"] for entry in frame_entries}) != plan.frame_count:
        raise ValueError(f"序列存在重复物理帧：{plan.sequence}")
    if len({entry["pixel_sha256"] for entry in frame_entries}) != plan.frame_count:
        raise ValueError(f"序列存在重复像素帧：{plan.sequence}")

    preview = review_dir / "preview.gif"
    contact = review_dir / "contact-sheet.png"
    labels = [f"{index:02d} | {preset}" for index, preset in enumerate(plan.presets, start=1)]
    _make_preview(frames, preview, plan.duration_ms)
    _make_contact_sheet(frames, labels, contact, plan.columns)

    final_preview = output_review_root / plan.sequence / preview.name
    final_contact = output_review_root / plan.sequence / contact.name
    report = {
        "schema_version": 1,
        "generated_at": now_utc(),
        "sequence": plan.sequence,
        "status": STATUS,
        "frame_count": plan.frame_count,
        "canvas_size": list(CANVAS_SIZE),
        "duration_ms": plan.duration_ms,
        "source_kind": plan.source_kind,
        "source_presets_in_order": list(plan.presets),
        "quality_policy": {
            "live2d_capture_pipeline": "capture-presets-v1-run2",
            "resize_filter": "Pillow Image.Resampling.LANCZOS",
            "new_frame_resample_passes": 1,
            "byte_copy_for_generated_v1": plan.source_kind == "generated_v1_copy",
            "transparent_rgba": True,
            "minimum_canvas_margin_px": 2,
            "full_character_no_crop_required": True,
        },
        "piggy_accessory_contract": {
            "required": True,
            "source_capture_ready": True,
            "required_roles": list(REQUIRED_ACCESSORY_ROLES),
            "all_frames_trace_to_verified_accessory_capture": True,
        },
        "frames": frame_entries,
        "bundle_sha256": file_bundle_sha256(frame_paths),
        "bundle_sha256_algorithm": (
            "sort paths by as_posix; for each append UTF-8 basename, NUL, "
            "ASCII file SHA-256, LF; then SHA-256"
        ),
        "ordered_frame_sha256": ordered_frame_sha256(frame_paths),
        "preview": _relative_to_workspace(final_preview, workspace),
        "preview_sha256": file_sha256(preview),
        "preview_background": "checkerboard_for_transparency_review",
        "contact_sheet": _relative_to_workspace(final_contact, workspace),
        "contact_sheet_sha256": file_sha256(contact),
        "contact_sheet_frame_scale": "1:1 (560x500 per cell)",
        "validation": {
            "expected_frame_count": plan.frame_count,
            "actual_frame_count": len(frame_entries),
            "unique_file_sha256_count": len({entry["file_sha256"] for entry in frame_entries}),
            "unique_pixel_sha256_count": len({entry["pixel_sha256"] for entry in frame_entries}),
            "all_frames_560x500": True,
            "all_frames_transparent": True,
            "all_frames_no_canvas_clipping": True,
            "all_piggy_accessory_sources_verified": True,
        },
        "visual_review_required": True,
        "approval_written": False,
    }
    report_path = review_dir / "report.json"
    _write_json(report_path, report)
    return report, frame_paths, source_names


def _commit_directory(staged: Path, target: Path) -> None:
    """将已验证目录放入空目标，绝不覆盖非空内容。"""

    target.parent.mkdir(parents=True, exist_ok=True)
    _assert_empty_destination(target)
    if target.exists():
        target.rmdir()
    staged.rename(target)


def build_extension_pack(
    workspace: Path,
    *,
    actions_root: Path = Path("actions/extensions"),
    review_root: Path = Path("review/extensions"),
) -> dict[str, Any]:
    """生成、隔离验证并提交六个正式扩展序列。"""

    workspace_root = workspace.resolve()
    if not workspace_root.is_dir():
        raise FileNotFoundError(f"workspace 不存在：{workspace_root}")
    output_actions_root = _safe_root(workspace_root, actions_root, "actions-root")
    output_review_root = _safe_root(workspace_root, review_root, "review-root")
    if output_actions_root == output_review_root:
        raise ValueError("actions-root 与 review-root 不能相同")
    if output_actions_root.is_relative_to(output_review_root) or output_review_root.is_relative_to(output_actions_root):
        raise ValueError("actions-root 与 review-root 不能相互嵌套")

    plans = sequence_plans()
    summary_target = output_review_root / SUMMARY_NAME
    for plan in plans:
        _assert_empty_destination(output_actions_root / plan.sequence)
        _assert_empty_destination(output_review_root / plan.sequence)
    if summary_target.exists():
        raise FileExistsError(f"扩展包总报告已存在，拒绝覆盖：{summary_target}")

    capture_report_path, capture_report, generated_report_path, generated_report = _source_reports(
        workspace_root
    )
    capture_dir = workspace_root / "authoring/capture-presets-v1-run2"
    capture_index = _capture_provenance(capture_report, capture_dir)
    generated_index = _generated_frame_index(generated_report)

    with tempfile.TemporaryDirectory(prefix=".extension-33-", dir=workspace_root / "staging") as temporary:
        staging = Path(temporary)
        stage_actions = staging / "actions"
        stage_review = staging / "review"
        sequence_reports: dict[str, dict[str, Any]] = {}
        staged_frames: list[Path] = []
        all_file_hashes: set[str] = set()
        all_pixel_hashes: set[str] = set()
        for plan in plans:
            report, frame_paths, _ = _build_sequence(
                plan,
                workspace=workspace_root,
                capture_dir=capture_dir,
                capture_index=capture_index,
                generated_index=generated_index,
                stage_actions=stage_actions,
                stage_review=stage_review,
                output_actions_root=output_actions_root,
                output_review_root=output_review_root,
            )
            sequence_reports[plan.sequence] = report
            staged_frames.extend(frame_paths)
            all_file_hashes.update(entry["file_sha256"] for entry in report["frames"])
            all_pixel_hashes.update(entry["pixel_sha256"] for entry in report["frames"])

        if len(staged_frames) != 33:
            raise RuntimeError(f"正式扩展包帧数不是 33：{len(staged_frames)}")
        if len(all_file_hashes) != 33 or len(all_pixel_hashes) != 33:
            raise RuntimeError(
                f"33 帧全局物理唯一性失败：file={len(all_file_hashes)}, pixel={len(all_pixel_hashes)}"
            )

        summary = {
            "schema_version": 1,
            "generated_at": now_utc(),
            "status": STATUS,
            "workspace_id": workspace_root.name,
            "actions_root": _relative_to_workspace(output_actions_root, workspace_root),
            "review_root": _relative_to_workspace(output_review_root, workspace_root),
            "counts": {
                "sequence_count": len(plans),
                "frame_count": len(staged_frames),
                "by_sequence": {plan.sequence: plan.frame_count for plan in plans},
            },
            "source_reports": {
                "live2d_capture": {
                    "path": _relative_to_workspace(capture_report_path, workspace_root),
                    "sha256": file_sha256(capture_report_path),
                },
                "generated_v1": {
                    "path": _relative_to_workspace(generated_report_path, workspace_root),
                    "sha256": file_sha256(generated_report_path),
                },
            },
            "quality_contract": {
                "canvas_size": list(CANVAS_SIZE),
                "new_frames_from_high_resolution_live2d_capture": True,
                "new_frame_single_pass_lanczos": True,
                "full_character_no_crop": True,
                "transparent_rgba": True,
                "piggy_accessory_required_on_every_frame": True,
                "piggy_accessory_roles": list(REQUIRED_ACCESSORY_ROLES),
            },
            "sequence_reports": {
                plan.sequence: {
                    "path": _relative_to_workspace(
                        output_review_root / plan.sequence / "report.json",
                        workspace_root,
                    ),
                    "status": STATUS,
                    "frame_count": plan.frame_count,
                    "bundle_sha256": sequence_reports[plan.sequence]["bundle_sha256"],
                }
                for plan in plans
            },
            "all_frames_bundle_sha256": file_bundle_sha256(staged_frames),
            "bundle_sha256_algorithm": (
                "sort paths by as_posix; for each append UTF-8 basename, NUL, "
                "ASCII file SHA-256, LF; then SHA-256"
            ),
            "uniqueness": {
                "path_count": len(staged_frames),
                "unique_file_sha256_count": len(all_file_hashes),
                "unique_pixel_sha256_count": len(all_pixel_hashes),
                "all_33_physical_frames_unique": True,
            },
            "protected_scope": {
                "pet_config_modified": False,
                "workflow_modified": False,
                "walk_frames_modified": False,
                "base_actions_modified": False,
            },
            "visual_review_required": True,
            "approval_written": False,
        }
        staged_summary = staging / SUMMARY_NAME
        _write_json(staged_summary, summary)

        # 所有图像、报告和哈希已在隔离目录完成；再次预检以避免竞态覆盖。
        for plan in plans:
            _assert_empty_destination(output_actions_root / plan.sequence)
            _assert_empty_destination(output_review_root / plan.sequence)
        if summary_target.exists():
            raise FileExistsError(f"扩展包总报告已存在，拒绝覆盖：{summary_target}")

        for plan in plans:
            _commit_directory(stage_actions / plan.sequence, output_actions_root / plan.sequence)
            _commit_directory(stage_review / plan.sequence, output_review_root / plan.sequence)
        summary_target.parent.mkdir(parents=True, exist_ok=True)
        staged_summary.rename(summary_target)

    validate_extension_pack(
        workspace_root,
        actions_root=actions_root,
        review_root=review_root,
    )
    return summary


def validate_extension_pack(
    workspace: Path,
    *,
    actions_root: Path = Path("actions/extensions"),
    review_root: Path = Path("review/extensions"),
) -> dict[str, Any]:
    """只读验证已生成的 33 帧扩展包及六组审查材料。"""

    workspace_root = workspace.resolve()
    output_actions_root = _safe_root(workspace_root, actions_root, "actions-root")
    output_review_root = _safe_root(workspace_root, review_root, "review-root")
    summary_path = output_review_root / SUMMARY_NAME
    if not summary_path.is_file():
        raise FileNotFoundError(f"缺少扩展包总报告：{summary_path}")
    summary = _load_json(summary_path)
    if summary.get("status") != STATUS:
        raise ValueError(f"扩展包状态不是 {STATUS}")

    all_file_hashes: set[str] = set()
    all_pixel_hashes: set[str] = set()
    all_paths: list[Path] = []
    for plan in sequence_plans():
        action_dir = output_actions_root / plan.sequence
        review_dir = output_review_root / plan.sequence
        paths = sorted(action_dir.glob("*.png"))
        if [path.name for path in paths] != [f"{index:02d}.png" for index in range(1, plan.frame_count + 1)]:
            raise ValueError(f"帧命名或计数不符：{action_dir}")
        report_path = review_dir / "report.json"
        preview = review_dir / "preview.gif"
        contact = review_dir / "contact-sheet.png"
        if not report_path.is_file() or not preview.is_file() or not contact.is_file():
            raise FileNotFoundError(f"序列审查材料不完整：{review_dir}")
        report = _load_json(report_path)
        if report.get("status") != STATUS or report.get("frame_count") != plan.frame_count:
            raise ValueError(f"序列报告状态或帧数不符：{report_path}")
        if report.get("bundle_sha256") != file_bundle_sha256(paths):
            raise ValueError(f"序列 bundle_sha256 不符：{report_path}")
        if report.get("ordered_frame_sha256") != ordered_frame_sha256(paths):
            raise ValueError(f"序列 ordered_frame_sha256 不符：{report_path}")
        if report.get("preview_sha256") != file_sha256(preview):
            raise ValueError(f"GIF 哈希不符：{preview}")
        if report.get("contact_sheet_sha256") != file_sha256(contact):
            raise ValueError(f"联系表哈希不符：{contact}")
        entries = report.get("frames")
        if not isinstance(entries, list) or len(entries) != plan.frame_count:
            raise ValueError(f"序列帧报告数量不符：{report_path}")
        for path, entry in zip(paths, entries, strict=True):
            image = _load_rgba(path)
            _frame_metrics(image)
            if entry.get("file_sha256") != file_sha256(path):
                raise ValueError(f"帧文件哈希不符：{path}")
            if entry.get("pixel_sha256") != pixel_sha256(image):
                raise ValueError(f"帧像素哈希不符：{path}")
            piggy = entry.get("piggy_accessory")
            if not isinstance(piggy, dict) or piggy.get("source_capture_ready") is not True:
                raise ValueError(f"帧缺少猪猪挂件溯源：{path}")
            all_file_hashes.add(entry["file_sha256"])
            all_pixel_hashes.add(entry["pixel_sha256"])
        all_paths.extend(paths)

    if len(all_paths) != 33 or len(all_file_hashes) != 33 or len(all_pixel_hashes) != 33:
        raise ValueError(
            f"33 帧整体唯一性失败：paths={len(all_paths)}, "
            f"files={len(all_file_hashes)}, pixels={len(all_pixel_hashes)}"
        )
    if summary.get("all_frames_bundle_sha256") != file_bundle_sha256(all_paths):
        raise ValueError("扩展包总 bundle_sha256 不符")
    return {
        "status": STATUS,
        "sequence_count": 6,
        "frame_count": 33,
        "unique_file_sha256_count": 33,
        "unique_pixel_sha256_count": 33,
        "summary": str(summary_path),
    }


def parse_args() -> argparse.Namespace:
    """解析命令行参数。"""

    parser = argparse.ArgumentParser(
        description="整理并验证 kuma-maid-piggy-73-live2d 的 33 帧正式扩展序列",
    )
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument(
        "--actions-root",
        type=Path,
        default=Path("actions/extensions"),
        help="workspace 内的扩展帧根；默认 actions/extensions",
    )
    parser.add_argument(
        "--review-root",
        type=Path,
        default=Path("review/extensions"),
        help="workspace 内的审查材料根；默认 review/extensions",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="只读验证已有产物，不生成任何文件",
    )
    return parser.parse_args()


def main() -> int:
    """执行构建或只读验证并打印结果。"""

    args = parse_args()
    if args.validate_only:
        result = validate_extension_pack(
            args.workspace,
            actions_root=args.actions_root,
            review_root=args.review_root,
        )
    else:
        result = build_extension_pack(
            args.workspace,
            actions_root=args.actions_root,
            review_root=args.review_root,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
