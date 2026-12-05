"""Prepare AMI close-up hard negatives."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

from pathlib import Path
from typing import Any

from ..common import link_or_copy, replace_origin, split_by_video
from ..paths import DATA_ROOT, MANIFEST_DIR, TRAIN_ROOT

SOURCE = DATA_ROOT / "enhance" / "negatives_livestream"
DESTINATION = TRAIN_ROOT / "negatives" / "livestream" / "images"


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"missing exporter output: {path}")
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]


def prepare_ami(
    force: bool = False,
    skip_export: bool = False,
    val_fraction: float = 0.1,
    seed: int = 0,
    destination: Path = DESTINATION,
    source: Path = SOURCE,
    data_root: Path = DATA_ROOT,
    manifest_dir: Path = MANIFEST_DIR,
) -> dict[str, Any]:
    if destination.exists() and any(destination.iterdir()) and not force:
        raise FileExistsError(
            f"{destination} already exists; pass --force to replace it"
        )

    if not skip_export:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "dl_model.datasets.scripts.sources.exporters.ami_fetch",
            ],
            check=True,
        )

    records = _read_jsonl(source / "labels.jsonl")
    train_records, val_records = split_by_video(
        records, val_fraction=val_fraction, seed=seed
    )

    if destination.exists():
        if not force:
            raise FileExistsError(
                f"{destination} already exists; pass --force to replace it"
            )
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)

    mapping: dict[str, str] = {}
    for index, row in enumerate(records):
        if row["file"] in mapping:
            continue
        old = data_root / row["file"]
        if not old.is_file():
            raise FileNotFoundError(f"missing AMI frame: {old}")
        name = f"{index:05d}.jpg"
        link_or_copy(old, destination / name)
        mapping[row["file"]] = f"negatives/livestream/images/{name}"

    def item(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "file": mapping[row["file"]],
            "hands": [],
            "source": "livestream",
            "origin": "ami",
            "video": row.get("video"),
            "frame": row.get("frame"),
        }

    train = [item(row) for row in train_records]
    val = [item(row) for row in val_records]
    replace_origin(
        manifest_dir,
        "ami",
        train,
        val,
        sources=("livestream",),
    )
    return {
        "frames": len(mapping),
        "train": len(train),
        "val": len(val),
    }


def cmd_prepare_ami(args) -> int:
    try:
        counts = prepare_ami(
            force=args.force,
            skip_export=args.skip_export,
            val_fraction=args.val_fraction,
            seed=args.seed,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(counts, indent=2))
    print("images", DESTINATION)
    print("manifest", MANIFEST_DIR)
    return 0
