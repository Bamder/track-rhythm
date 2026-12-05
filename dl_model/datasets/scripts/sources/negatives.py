"""Prepare public LFW/COCO background negatives."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

from pathlib import Path
from typing import Any

from ..common import link_or_copy, replace_origin, sample_items, split_random
from ..paths import MANIFEST_DIR, RAW_ROOT, TRAIN_ROOT

LFW_SOURCE = RAW_ROOT / "backgrounds" / "lfw_images"
COCO_SOURCE = RAW_ROOT / "backgrounds" / "coco_portraits"
DESTINATION = TRAIN_ROOT / "negatives" / "public"


def _run(module: str) -> None:
    subprocess.run([sys.executable, "-m", module], check=True)


def _images(root: Path) -> list[Path]:
    if not root.is_dir():
        raise FileNotFoundError(f"missing background images: {root}")
    return sorted(path for path in root.glob("*.jpg") if path.is_file())


def prepare_negatives(
    force: bool = False,
    skip_export: bool = False,
    lfw_count: int = 1_000,
    coco_count: int = 324,
    val_fraction: float = 0.1,
    seed: int = 0,
    destination: Path = DESTINATION,
    lfw_source: Path = LFW_SOURCE,
    coco_source: Path = COCO_SOURCE,
    manifest_dir: Path = MANIFEST_DIR,
) -> dict[str, Any]:
    if destination.exists() and any(destination.iterdir()) and not force:
        raise FileExistsError(
            f"{destination} already exists; pass --force to replace it"
        )

    if not skip_export:
        if not lfw_source.is_dir() and (RAW_ROOT / "backgrounds" / "lfw.parquet").is_file():
            _run("dl_model.datasets.scripts.sources.exporters.lfw_backgrounds")
        if not coco_source.is_dir() and (RAW_ROOT / "backgrounds" / "coco").is_dir():
            _run("dl_model.datasets.scripts.sources.exporters.coco_portraits")

    lfw = sample_items(_images(lfw_source), lfw_count, seed=seed)
    coco = sample_items(_images(coco_source), coco_count, seed=seed + 1)
    if lfw_count > 0 and not lfw:
        raise FileNotFoundError(f"no LFW images found under {lfw_source}")
    if coco_count > 0 and not coco:
        raise FileNotFoundError(f"no COCO images found under {coco_source}")
    lfw_train, lfw_val = split_random(lfw, val_fraction=val_fraction, seed=seed)
    coco_train, coco_val = split_random(coco, val_fraction=val_fraction, seed=seed)

    if destination.exists():
        if not force:
            raise FileExistsError(
                f"{destination} already exists; pass --force to replace it"
            )
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)

    def materialize(rows: list[Path], prefix: str, width: int) -> dict[Path, str]:
        mapping: dict[Path, str] = {}
        for index, source in enumerate(rows):
            name = f"{prefix}_{index:0{width}d}.jpg"
            link_or_copy(source, destination / name)
            mapping[source] = f"negatives/public/{name}"
        return mapping

    lfw_map = materialize(lfw, "lfw", 4)
    coco_map = materialize(coco, "coco", 3)

    def item(source: Path, mapping: dict[Path, str], origin: str) -> dict[str, Any]:
        return {
            "file": mapping[source],
            "hands": [],
            "source": "negative",
            "origin": origin,
        }

    train = [item(path, lfw_map, "lfw") for path in lfw_train]
    train += [item(path, coco_map, "coco") for path in coco_train]
    val = [item(path, lfw_map, "lfw") for path in lfw_val]
    val += [item(path, coco_map, "coco") for path in coco_val]

    # "negatives" is only a cleanup key; rows keep origin lfw/coco.
    replace_origin(
        manifest_dir,
        "negatives",
        train,
        val,
        sources=("negative",),
    )
    return {
        "lfw": len(lfw),
        "coco": len(coco),
        "train": len(train),
        "val": len(val),
    }


def cmd_prepare_negatives(args) -> int:
    try:
        counts = prepare_negatives(
            force=args.force,
            skip_export=args.skip_export,
            lfw_count=args.lfw,
            coco_count=args.coco,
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
