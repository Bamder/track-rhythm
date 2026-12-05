"""Build the YOLO dataset from the train/val manifests."""

from __future__ import annotations

import json
import shutil
import sys

from pathlib import Path
from typing import Any

from ..common import link_or_copy, read_manifest, write_label
from ..paths import DATASET_ROOT, TRAIN_ROOT


def copy_manifests(data_root: Path, output: Path) -> dict[str, Any]:
    counts: dict[str, Any] = {
        "train": 0,
        "val": 0,
        "empty": 0,
        "sources": {},
    }
    counters = {
        "hg": {"train": 0, "val": 0},
        "ms": {"train": 0, "val": 0},
    }
    for split in ("train", "val"):
        manifest = data_root / "manifests" / f"{split}.jsonl"
        if not manifest.is_file():
            continue
        for line in manifest.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            source_name = item.get("source", "unknown")
            prefix = "hg" if source_name == "hagrid" else "ms"
            index = counters[prefix][split]
            counters[prefix][split] += 1

            source = data_root / item["file"]
            if not source.is_file():
                raise FileNotFoundError(
                    f"manifest file not found: {source} ({manifest.name})"
                )
            stem = f"{prefix}_{split}_{index:06d}"
            target = output / "images" / split / f"{stem}{source.suffix.lower()}"
            link_or_copy(source, target)
            boxes = [
                (hand["bbox"][0], hand["bbox"][1],
                 hand["bbox"][2] - hand["bbox"][0],
                 hand["bbox"][3] - hand["bbox"][1])
                for hand in item.get("hands", [])
            ]
            write_label(output / "labels" / split / f"{stem}.txt", boxes)
            counts[split] += 1
            counts["sources"][source_name] = counts["sources"].get(source_name, 0) + 1
            if not boxes:
                counts["empty"] += 1
    return counts


def validate_manifests(data_root: Path) -> None:
    for split in ("train", "val"):
        path = data_root / "manifests" / f"{split}.jsonl"
        for row in read_manifest(path):
            source = data_root / row["file"]
            if not source.is_file():
                raise FileNotFoundError(
                    f"manifest file not found: {source} ({path.name})"
                )


def build_dataset(
    data_root: Path = TRAIN_ROOT,
    output: Path = DATASET_ROOT,
    force: bool = False,
) -> dict[str, Any]:
    manifests = [data_root / "manifests" / f"{split}.jsonl" for split in ("train", "val")]
    if not any(path.is_file() for path in manifests):
        raise FileNotFoundError(
            f"nothing to build: no manifests found under {data_root / 'manifests'}"
        )
    validate_manifests(data_root)

    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        if not force:
            raise FileExistsError(
                f"{output} already exists; pass --force to rebuild it"
            )
        if output.is_dir():
            shutil.rmtree(output)
        else:
            output.unlink()

    for split in ("train", "val"):
        (output / "images" / split).mkdir(parents=True, exist_ok=True)
        (output / "labels" / split).mkdir(parents=True, exist_ok=True)

    counts: dict[str, Any] = {"manifest": copy_manifests(data_root, output)}

    (output / "data.yaml").write_text(
        "\n".join([
            f"path: {output.resolve().as_posix()}",
            "train: images/train",
            "val: images/val",
            "names:",
            "  0: hand",
            "",
        ]),
        encoding="utf-8",
    )
    counts["train_images"] = len(list((output / "images" / "train").glob("*")))
    counts["val_images"] = len(list((output / "images" / "val").glob("*")))
    return counts


def cmd_build(args) -> int:
    try:
        counts = build_dataset(
            data_root=args.data_root,
            output=args.output,
            force=args.force,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(counts, indent=2))
    print("saved", args.output)
    return 0
