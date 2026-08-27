"""生成旧精灵桌宠与混合 Live2D 桌宠的同步视觉对照 GIF。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFont, ImageSequence
from PySide6.QtCore import QCoreApplication, QTimer, Qt
from PySide6.QtWidgets import QApplication

from onepic_desktop_pet.live2d_view import Live2DIdleView


CANVAS_SIZE = (900, 650)
PANEL_SIZE = (400, 450)
CHECKER_COLORS = ((238, 240, 244, 255), (218, 222, 229, 255))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-pet", type=Path, required=True)
    parser.add_argument("--hybrid-pet", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--capture-dir", type=Path, required=True)
    parser.add_argument("--idle-frames", type=int, default=36)
    parser.add_argument("--interval-ms", type=int, default=167)
    parser.add_argument("--timeout-ms", type=int, default=20_000)
    return parser.parse_args()


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
    )
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def checkerboard(size: tuple[int, int], block: int = 18) -> Image.Image:
    image = Image.new("RGBA", size, CHECKER_COLORS[0])
    draw = ImageDraw.Draw(image)
    for y in range(0, size[1], block):
        for x in range(0, size[0], block):
            if (x // block + y // block) % 2:
                draw.rectangle(
                    (x, y, min(x + block, size[0]), min(y + block, size[1])),
                    fill=CHECKER_COLORS[1],
                )
    return image


def fit_sequence(
    images: list[Image.Image], size: tuple[int, int]
) -> list[Image.Image]:
    sources = [image.convert("RGBA") for image in images]
    boxes = [
        bbox
        for source in sources
        if (bbox := source.getchannel("A").getbbox()) is not None
    ]
    if not boxes:
        return [Image.new("RGBA", size, (0, 0, 0, 0)) for _ in sources]

    union = (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )
    source_width, source_height = sources[0].size
    padding = 12
    union = (
        max(0, union[0] - padding),
        max(0, union[1] - padding),
        min(source_width, union[2] + padding),
        min(source_height, union[3] + padding),
    )
    crop_width = max(1, union[2] - union[0])
    crop_height = max(1, union[3] - union[1])
    content_width = max(1, size[0] - 32)
    content_height = max(1, size[1] - 28)
    scale = min(content_width / crop_width, content_height / crop_height)
    rendered_size = (
        max(1, round(crop_width * scale)),
        max(1, round(crop_height * scale)),
    )

    fitted: list[Image.Image] = []
    for source in sources:
        rendered = source.crop(union).resize(
            rendered_size, Image.Resampling.LANCZOS
        )
        target = Image.new("RGBA", size, (0, 0, 0, 0))
        x = (size[0] - rendered.width) // 2
        y = size[1] - rendered.height
        target.alpha_composite(rendered, (x, y))
        fitted.append(target)
    return fitted


def flatten_for_diff(image: Image.Image) -> Image.Image:
    background = Image.new("RGBA", image.size, (232, 234, 238, 255))
    background.alpha_composite(image.convert("RGBA"))
    return background.convert("RGB")


def motion_map(current: Image.Image, baseline: Image.Image) -> Image.Image:
    difference = ImageChops.difference(
        flatten_for_diff(current), flatten_for_diff(baseline)
    )
    difference = ImageEnhance.Contrast(difference).enhance(2.5)
    difference = ImageEnhance.Brightness(difference).enhance(6.0)
    difference.thumbnail((400, 90), Image.Resampling.LANCZOS)
    return difference


def open_gif_frames(path: Path) -> list[Image.Image]:
    with Image.open(path) as source:
        return [frame.convert("RGBA").copy() for frame in ImageSequence.Iterator(source)]


def compose_pair(
    left: Image.Image,
    right: Image.Image,
    left_baseline: Image.Image,
    right_baseline: Image.Image,
    phase: str,
    note: str,
) -> Image.Image:
    canvas = Image.new("RGBA", CANVAS_SIZE, (247, 248, 251, 255))
    draw = ImageDraw.Draw(canvas)
    title_font = load_font(25)
    label_font = load_font(20)
    note_font = load_font(17)

    draw.text(
        (30, 12),
        f"咕咕嘎嘎 vs 咕嘎｜{phase}（同视觉高度）",
        fill=(25, 28, 35),
        font=title_font,
    )
    draw.text((35, 48), "咕咕嘎嘎｜原帧动画", fill=(43, 78, 132), font=label_font)
    draw.text((465, 48), "咕嘎｜混合 Live2D", fill=(139, 61, 75), font=label_font)

    left_panel = checkerboard(PANEL_SIZE)
    right_panel = checkerboard(PANEL_SIZE)
    left_panel.alpha_composite(left)
    right_panel.alpha_composite(right)
    canvas.alpha_composite(left_panel, (30, 78))
    canvas.alpha_composite(right_panel, (460, 78))

    draw.text((30, 538), "运动差异增强 ×6", fill=(70, 73, 82), font=note_font)
    canvas.alpha_composite(motion_map(left, left_baseline).convert("RGBA"), (30, 565))
    canvas.alpha_composite(motion_map(right, right_baseline).convert("RGBA"), (460, 565))
    draw.text((250, 538), note, fill=(103, 77, 39), font=note_font)
    return canvas.convert("P", palette=Image.Palette.ADAPTIVE, colors=192)


def collect_runtime_frames(directory: Path) -> list[Image.Image]:
    paths = sorted(directory.glob("*.png"))
    if not paths:
        raise FileNotFoundError(f"没有找到运行帧：{directory}")
    images: list[Image.Image] = []
    for path in paths:
        with Image.open(path) as source:
            images.append(source.convert("RGBA"))
    return fit_sequence(images, PANEL_SIZE)


def build_comparison(args: argparse.Namespace, live_paths: list[Path]) -> dict[str, object]:
    old_idle = collect_runtime_frames(args.old_pet / "runtime" / "idle")
    live_sources: list[Image.Image] = []
    for path in live_paths:
        with Image.open(path) as source:
            live_sources.append(source.convert("RGBA"))
    live_idle = fit_sequence(live_sources, PANEL_SIZE)
    old_walk = collect_runtime_frames(args.old_pet / "runtime" / "walk")
    new_walk = collect_runtime_frames(args.hybrid_pet / "runtime" / "walk")
    old_touch = fit_sequence(
        open_gif_frames(args.old_pet / "review" / "touch-feedback-preview.gif"),
        PANEL_SIZE,
    )
    new_touch = fit_sequence(
        open_gif_frames(
            args.hybrid_pet / "review" / "touch-feedback-preview.gif"
        ),
        PANEL_SIZE,
    )

    frames: list[Image.Image] = []
    durations: list[int] = []
    left_baseline = old_idle[0]
    right_baseline = live_idle[0]

    for index, right in enumerate(live_idle):
        left = old_idle[index % len(old_idle)]
        frames.append(
            compose_pair(
                left,
                right,
                left_baseline,
                right_baseline,
                "待机",
                "右侧只做轻微位移、缩放与旋转",
            )
        )
        durations.append(args.interval_ms)

    walk_count = max(len(old_walk), len(new_walk)) * 2
    for index in range(walk_count):
        left = old_walk[index % len(old_walk)]
        right = new_walk[index % len(new_walk)]
        frames.append(
            compose_pair(
                left,
                right,
                old_walk[0],
                new_walk[0],
                "走路",
                "两边运行帧相同",
            )
        )
        durations.append(150)

    touch_count = max(len(old_touch), len(new_touch))
    for index in range(touch_count):
        left = old_touch[index % len(old_touch)]
        right = new_touch[index % len(new_touch)]
        frames.append(
            compose_pair(
                left,
                right,
                old_touch[0],
                new_touch[0],
                "摸头反馈",
                "两边反馈帧相同",
            )
        )
        durations.append(180)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        args.output,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        disposal=2,
        optimize=False,
    )
    return {
        "output": str(args.output.resolve()),
        "frames": len(frames),
        "idle_capture_frames": len(live_idle),
        "walk_frames_identical": [
            path.read_bytes()
            for path in sorted((args.old_pet / "runtime" / "walk").glob("*.png"))
        ]
        == [
            path.read_bytes()
            for path in sorted((args.hybrid_pet / "runtime" / "walk").glob("*.png"))
        ],
        "touch_preview_identical": (
            args.old_pet / "review" / "touch-feedback-preview.gif"
        ).read_bytes()
        == (
            args.hybrid_pet / "review" / "touch-feedback-preview.gif"
        ).read_bytes(),
    }


def main() -> int:
    args = parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args.capture_dir.mkdir(parents=True, exist_ok=True)
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication(sys.argv)
    pet_config = json.loads(
        (args.hybrid_pet / "pet-config.json").read_text(
            encoding="utf-8-sig"
        )
    )
    hybrid_config = pet_config.get("hybrid_runtime", {})
    view_config: dict[str, object] = {
        "model": args.model,
        "idle_animation": hybrid_config.get("idle_animation"),
    }
    layer_manifest = str(
        hybrid_config.get("layer_manifest_file", "")
    ).strip()
    if layer_manifest:
        source_directory = str(
            hybrid_config.get("source_directory", "live2d-runtime")
        ).strip()
        view_config["layer_manifest"] = (
            Path(source_directory) / layer_manifest
        ).as_posix()
    view = Live2DIdleView(
        args.hybrid_pet / "runtime-manifest.json",
        view_config,
    )
    view.resize(400, 450)
    view.show()

    state: dict[str, object] = {"done": False, "paths": []}

    def finish(success: bool) -> None:
        if state["done"]:
            return
        state["done"] = True
        state["success"] = success
        app.quit()

    def capture(index: int) -> None:
        path = args.capture_dir / f"live2d-idle-{index + 1:03d}.png"
        saved = view.grab().save(str(path), "PNG")
        if not saved:
            finish(False)
            return
        state["paths"].append(path)
        if index + 1 >= args.idle_frames:
            finish(True)
            return
        QTimer.singleShot(args.interval_ms, lambda: capture(index + 1))

    def on_ready(ready: bool) -> None:
        if not ready:
            finish(False)
            return
        QTimer.singleShot(700, lambda: capture(0))

    view.ready_changed.connect(on_ready)
    QTimer.singleShot(args.timeout_ms, lambda: finish(False))
    app.exec()
    view.close()
    view.deleteLater()
    app.processEvents()

    if not state.get("success"):
        print(
            json.dumps(
                {"ready": False, "diagnostics": view.diagnostics},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    result = build_comparison(args, state["paths"])
    result["ready"] = True
    result["diagnostics"] = view.diagnostics
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
