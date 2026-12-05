"""Export labelled preview images for the README/report."""

from __future__ import annotations

import sys

from pathlib import Path

from ..common import ensure_dataset
from ..paths import DATASET_ROOT, PREVIEW_DIR


def export_preview(
    count: int = 8,
    split: str = "val",
    dataset_root: Path = DATASET_ROOT,
    output: Path = PREVIEW_DIR,
) -> Path:
    if count <= 0:
        raise ValueError("--count must be greater than 0")

    from PIL import Image, ImageDraw

    dataset_root = Path(dataset_root)
    ensure_dataset(dataset_root / "data.yaml")
    images = sorted((dataset_root / "images" / split).glob("*"))[:count]
    if not images:
        raise FileNotFoundError(f"no images found under {dataset_root / 'images' / split}")

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for old in output.glob(f"{split}_*.png"):
        old.unlink()

    for index, image_path in enumerate(images):
        image = Image.open(image_path).convert("RGB")
        draw = ImageDraw.Draw(image)
        label_path = dataset_root / "labels" / split / f"{image_path.stem}.txt"
        if label_path.is_file():
            width, height = image.size
            for line in label_path.read_text(encoding="utf-8-sig").splitlines():
                if not line.strip():
                    continue
                _, cx, cy, bw, bh = (float(value) for value in line.split())
                draw.rectangle(
                    [
                        (cx - bw / 2) * width, (cy - bh / 2) * height,
                        (cx + bw / 2) * width, (cy + bh / 2) * height,
                    ],
                    outline=(239, 106, 91),
                    width=4,
                )
        image.save(output / f"{split}_{index:02d}.png")
    return output


def cmd_preview(args) -> int:
    try:
        path = export_preview(
            count=args.count,
            split=args.split,
            dataset_root=args.dataset_root,
            output=args.output,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print("preview", path)
    return 0
