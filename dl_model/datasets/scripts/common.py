"""Shared helpers for manifest IO, sampling, and file materialization."""

from __future__ import annotations

import json
import os
import random
import shutil

from pathlib import Path
from typing import Any

from .paths import DATA_YAML


def ensure_dataset(path: Path | None = None) -> Path:
    """Return the YOLO data.yaml, failing early if the dataset was not built."""
    target = Path(path) if path is not None else DATA_YAML
    if not target.is_file():
        raise FileNotFoundError(
            f"hand dataset not found: {target}\n"
            "build it with: python -m dl_model.datasets.online_datasets build --force"
        )
    return target


def yolo_line(box) -> str | None:
    x, y, width, height = box
    x1 = min(max(x, 0.0), 1.0)
    y1 = min(max(y, 0.0), 1.0)
    x2 = min(max(x + width, 0.0), 1.0)
    y2 = min(max(y + height, 0.0), 1.0)
    width = x2 - x1
    height = y2 - y1
    if width <= 0.002 or height <= 0.002:
        return None
    return f"0 {(x1 + x2) / 2:.6f} {(y1 + y2) / 2:.6f} {width:.6f} {height:.6f}"


def write_label(path: Path, boxes) -> None:
    lines = [line for box in boxes if (line := yolo_line(box))]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def link_or_copy(source: Path, target: Path) -> None:
    """Hard-link when possible, otherwise copy (common case: same volume)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.resolve() == source.resolve():
        return
    if target.exists():
        target.unlink()
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


def read_manifest(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def write_manifest(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text(text + ("\n" if text else ""), encoding="utf-8", newline="\n")


def split_random(
    items: list[Any],
    val_fraction: float = 0.1,
    seed: int = 0,
) -> tuple[list[Any], list[Any]]:
    values = list(items)
    random.Random(seed).shuffle(values)
    cut = max(1, int(len(values) * val_fraction)) if values else 0
    return values[cut:], values[:cut]


def split_by_video(
    items: list[dict[str, Any]],
    val_fraction: float = 0.1,
    seed: int = 0,
    key: str = "video",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    videos = sorted({item[key] for item in items})
    random.Random(seed).shuffle(videos)
    cut = max(1, int(len(videos) * val_fraction)) if videos else 0
    val_videos = set(videos[:cut])
    train = [item for item in items if item[key] not in val_videos]
    val = [item for item in items if item[key] in val_videos]
    return train, val


def sample_items(
    items: list[Any],
    count: int,
    seed: int = 0,
) -> list[Any]:
    values = list(items)
    if count >= len(values):
        return values
    random.Random(seed).shuffle(values)
    return values[:count]


def replace_origin(
    manifest_dir: Path,
    origin: str,
    train_rows: list[dict[str, Any]],
    val_rows: list[dict[str, Any]],
    sources: tuple[str, ...] = (),
) -> None:
    """Replace all manifest rows belonging to one source/origin."""
    for split, new_rows in (("train", train_rows), ("val", val_rows)):
        path = manifest_dir / f"{split}.jsonl"
        kept = [
            row for row in read_manifest(path)
            if row.get("origin") != origin
            and row.get("source") not in sources
        ]
        write_manifest(path, kept + new_rows)
