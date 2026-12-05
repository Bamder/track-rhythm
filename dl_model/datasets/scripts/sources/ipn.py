"""Prepare IPN Hand positives and negatives.

The heavy lifting stays in the reusable exporters:
``ipn_download -> ipn_offsets -> ipn_export``.  This adapter only runs them
when requested and materializes the exported frames into ``data/train/ipn``
plus train/val manifest rows.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

from pathlib import Path
from typing import Any

from ..common import link_or_copy, read_manifest, replace_origin, split_by_video
from ..paths import DATA_ROOT, MANIFEST_DIR, RAW_ROOT, TRAIN_ROOT

SOURCE = DATA_ROOT / "enhance" / "ipn_hand"
DESTINATION = TRAIN_ROOT / "ipn"


def _run(module: str) -> None:
    subprocess.run([sys.executable, "-m", module], check=True)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"missing exporter output: {path}")
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]


def prepare_ipn(
    force: bool = False,
    download: bool = False,
    skip_export: bool = False,
    repeat: int = 5,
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
        if download:
            _run("dl_model.datasets.scripts.sources.exporters.ipn_download")

        from .exporters.ami_fetch import ensure_models
        ensure_models()

        offsets = RAW_ROOT / "ipn_hand" / "offsets.json"
        if not offsets.is_file():
            _run("dl_model.datasets.scripts.sources.exporters.ipn_offsets")
        _run("dl_model.datasets.scripts.sources.exporters.ipn_export")

    positives = _read_jsonl(source / "labels.jsonl")
    negatives = _read_jsonl(source / "negatives.jsonl")

    pos_train, pos_val = split_by_video(positives, val_fraction=val_fraction, seed=seed)
    neg_train, neg_val = split_by_video(negatives, val_fraction=val_fraction, seed=seed)

    if destination.exists():
        if not force:
            raise FileExistsError(
                f"{destination} already exists; pass --force to replace it"
            )
        shutil.rmtree(destination)
    (destination / "images").mkdir(parents=True, exist_ok=True)
    (destination / "negatives").mkdir(parents=True, exist_ok=True)

    def materialize(rows: list[dict[str, Any]], kind: str) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for index, row in enumerate(rows):
            if row["file"] in mapping:
                continue
            old = data_root / row["file"]
            if not old.is_file():
                raise FileNotFoundError(f"missing IPN frame: {old}")
            name = f"{index:05d}.jpg"
            target = destination / kind / name
            link_or_copy(old, target)
            mapping[row["file"]] = f"ipn/{kind}/{name}"
        return mapping

    image_map = materialize(positives, "images")
    negative_map = materialize(negatives, "negatives")

    def item(row: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
        return {
            "file": mapping[row["file"]],
            "hands": row.get("hands", []),
            "source": row.get("source", "ipn"),
            "origin": "ipn",
            "video": row.get("video"),
            "frame": row.get("frame"),
        }

    train = [item(row, image_map) for row in pos_train for _ in range(max(1, repeat))]
    train += [item(row, negative_map) for row in neg_train]
    val = [item(row, image_map) for row in pos_val]
    val += [item(row, negative_map) for row in neg_val]

    replace_origin(
        manifest_dir,
        "ipn",
        train,
        val,
        sources=("ipn", "ipn_negative"),
    )
    return {
        "positive_frames": len(image_map),
        "negative_frames": len(negative_map),
        "train": len(train),
        "val": len(val),
        "repeat": repeat,
    }


def cmd_prepare_ipn(args) -> int:
    try:
        counts = prepare_ipn(
            force=args.force,
            download=args.download,
            skip_export=args.skip_export,
            repeat=args.repeat,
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
