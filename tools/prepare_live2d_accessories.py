"""把客户授权的猪猪挂件裁成 OnePic Live2D 常驻叠加层并生成可审计清单。"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image


LAYER_SPECS = (
    {
        "role": "pig_ear_left",
        "source": "斑点猪猪耳朵左.png",
        "output": "pig-ear-left.png",
        "position_ratio": [0.369, 0.0615],
        "width_ratio": 0.126,
        "rotation_degrees": 0.0,
    },
    {
        "role": "pig_ear_right",
        "source": "斑点猪猪耳朵右.png",
        "output": "pig-ear-right.png",
        "position_ratio": [0.650, 0.0615],
        "width_ratio": 0.126,
        "rotation_degrees": 0.0,
    },
    {
        "role": "pig_nose",
        "source": "猪猪鼻子1.png",
        "output": "pig-nose.png",
        "position_ratio": [0.510, 0.1673],
        "width_ratio": 0.073,
        "rotation_degrees": 0.0,
    },
)


def sha256(path: Path) -> str:
    """返回文件 SHA-256。"""

    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    """读取命令行参数。"""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    """执行无损 alpha 裁切并写出叠加清单与哈希报告。"""

    args = parse_args()
    source_dir = args.source_dir.resolve()
    output_dir = args.output_dir.resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(f"挂件源目录不存在：{source_dir}")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"输出目录非空，拒绝覆盖：{output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest_layers: list[dict[str, object]] = []
    report_layers: list[dict[str, object]] = []
    for spec in LAYER_SPECS:
        source = source_dir / str(spec["source"])
        target = output_dir / str(spec["output"])
        if not source.is_file():
            raise FileNotFoundError(f"缺少挂件源图：{source}")
        with Image.open(source).convert("RGBA") as image:
            alpha_bbox = image.getchannel("A").getbbox()
            if alpha_bbox is None:
                raise ValueError(f"挂件没有非透明像素：{source}")
            cropped = image.crop(alpha_bbox)
            cropped.save(target, "PNG", optimize=True)
        manifest_layers.append(
            {
                "role": spec["role"],
                "file": target.name,
                "position_ratio": spec["position_ratio"],
                "width_ratio": spec["width_ratio"],
                "rotation_degrees": spec["rotation_degrees"],
            }
        )
        report_layers.append(
            {
                "role": spec["role"],
                "source": source.name,
                "source_sha256": sha256(source),
                "source_alpha_bbox": list(alpha_bbox),
                "output": target.name,
                "output_size": list(cropped.size),
                "output_sha256": sha256(target),
            }
        )

    manifest = {
        "schema_version": 1,
        "layers": manifest_layers,
    }
    manifest_path = output_dir / "accessories.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report = {
        "schema_version": 1,
        "policy": "authorized-private-customer-delivery",
        "identity_requirement": "pig-accessory-always-present",
        "manifest": manifest_path.name,
        "manifest_sha256": sha256(manifest_path),
        "layers": report_layers,
    }
    (output_dir / "accessory-preparation-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
