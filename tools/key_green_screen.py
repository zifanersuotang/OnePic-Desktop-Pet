"""将纯绿背景角色图转换为透明 PNG，并修复半透明轮廓的绿色溢色。"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image


def key_image(source: Path, destination: Path) -> None:
    """按绿色超额量生成平滑 alpha，并用附近主体颜色回填透明边缘 RGB。"""
    image = Image.open(source).convert("RGB")
    width, height = image.size
    keyed = Image.new("RGBA", image.size)
    source_pixels = image.load()
    keyed_pixels = keyed.load()

    for y in range(height):
        for x in range(width):
            red, green, blue = source_pixels[x, y]
            excess = green - max(red, blue)
            if excess <= 12:
                alpha = 255
            elif excess >= 84:
                alpha = 0
            else:
                alpha = round(255 * (84 - excess) / 72)
            if alpha:
                green = min(green, max(red, blue) + 10)
                keyed_pixels[x, y] = (red, green, blue, alpha)
            else:
                keyed_pixels[x, y] = (0, 0, 0, 0)

    opaque = [
        (x, y)
        for y in range(height)
        for x in range(width)
        if keyed_pixels[x, y][3] >= 240
    ]
    if opaque:
        # Only translucent edge pixels need RGB repair; search locally to avoid
        # bleeding distant colors across separate limbs.
        for y in range(height):
            for x in range(width):
                red, green, blue, alpha = keyed_pixels[x, y]
                if not 0 < alpha < 240:
                    continue
                best = None
                best_distance = 10 * 10 + 1
                for oy in range(max(0, y - 10), min(height, y + 11)):
                    for ox in range(max(0, x - 10), min(width, x + 11)):
                        candidate = keyed_pixels[ox, oy]
                        if candidate[3] < 240:
                            continue
                        distance = (ox - x) ** 2 + (oy - y) ** 2
                        if distance < best_distance:
                            best = candidate
                            best_distance = distance
                if best is not None:
                    keyed_pixels[x, y] = (best[0], best[1], best[2], alpha)

    destination.parent.mkdir(parents=True, exist_ok=True)
    keyed.save(destination, "PNG", optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    key_image(args.source, args.destination)


if __name__ == "__main__":
    main()
