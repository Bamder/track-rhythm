"""Dataset loading for the YOLO hand dataset.

Same role as the original loader: read a split into samples and iterate it in
batches. The body is swapped from the MNIST IDX format to the YOLO
``images/`` + ``labels/`` layout, without changing the module's place in the
pipeline.
"""

from __future__ import annotations

import math
import random

from collections.abc import Iterator
from pathlib import Path

import yaml

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def load_dataset(data_yaml: Path | str) -> dict:
    """Parse ``data.yaml`` and resolve its image lists."""
    path = Path(data_yaml)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))

    root = Path(data.get("path") or path.parent)
    if not root.is_absolute():
        root = (path.parent / root).resolve()

    names = data.get("names", {0: "hand"})
    return {
        "root": root,
        "names": {int(key): value for key, value in names.items()},
        "train": _resolve_images(root, data.get("train", "images/train")),
        "val": _resolve_images(root, data.get("val", "images/val")),
    }


def _resolve_images(root: Path, value: str) -> list[Path]:
    path = root / value
    if path.is_file():
        return [
            (root / line.strip()).resolve()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    return sorted(
        item.resolve()
        for item in path.rglob("*")
        if item.suffix.lower() in IMAGE_SUFFIXES
    )


def label_path(image_path: Path, root: Path) -> Path:
    """Map ``images/<split>/x.jpg`` to ``labels/<split>/x.txt``."""
    relative = image_path.resolve().relative_to(root)
    parts = list(relative.parts)
    index = parts.index("images") if "images" in parts else len(parts) - 1
    parts[index] = "labels"
    return (root / Path(*parts)).with_suffix(".txt")


def load_split(data_yaml: Path | str, split: str = "train") -> list[tuple[Path, Path]]:
    data = load_dataset(data_yaml)
    return [(image, label_path(image, data["root"])) for image in data[split]]


class BatchGenerator:
    """Yield batches of ``(image, label)`` pairs."""

    def __init__(
        self,
        samples: list[tuple[Path, Path]],
        batch_size: int,
        shuffle: bool = True,
        seed: int | None = None,
    ):
        self.samples = samples
        self.batch_size = batch_size
        self.shuffle = shuffle
        self.rand_generator = random.Random(seed)
        self.num_usable = len(samples)

    def __len__(self) -> int:
        return math.ceil(self.num_usable / self.batch_size)

    def __iter__(self) -> Iterator[list[tuple[Path, Path]]]:
        order = list(range(self.num_usable))
        if self.shuffle:
            self.rand_generator.shuffle(order)
        for start in range(0, self.num_usable, self.batch_size):
            yield [self.samples[index] for index in order[start:start + self.batch_size]]
