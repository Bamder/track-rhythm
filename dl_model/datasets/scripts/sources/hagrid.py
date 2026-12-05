"""Prepare the HaGRID sample into data/train/hagrid + manifests."""

from __future__ import annotations

import json
import random
import shutil

from pathlib import Path
from typing import Any

from ..common import link_or_copy, read_manifest, write_manifest
from ..paths import HAGRID_IMAGES, MANIFEST_DIR


def _hagrid_annotation_dir(root: Path) -> Path | None:
    for name in ("ann_train_val", "annotations", "hagrid_annotations"):
        candidate = root / name
        if candidate.is_dir():
            return candidate
    return None


def load_hagrid_frame(hagrid: Path) -> Any:
    """Load HaGRID annotations from parquet or the sample's JSON files."""
    import pandas as pd  # type: ignore[import-untyped]

    parquet = hagrid / "annotations_df.parquet"
    if parquet.is_file():
        try:
            return pd.read_parquet(parquet)
        except ImportError:
            # Fall through to JSON annotations when pyarrow is unavailable.
            pass

    annotation_dir = _hagrid_annotation_dir(hagrid)
    if annotation_dir is None:
        if parquet.is_file():
            raise RuntimeError(
                "reading annotations_df.parquet requires pyarrow; install it or "
                "use a HaGRID sample with ann_train_val/*.json"
            )
        raise FileNotFoundError(
            f"no HaGRID annotations found under {hagrid}\n"
            "expected annotations_df.parquet or ann_train_val/*.json"
        )

    records: dict[str, dict] = {}
    for path in sorted(annotation_dir.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"could not read HaGRID annotations: {path}") from exc
        if not isinstance(data, dict):
            continue
        for image_id, item in data.items():
            if isinstance(item, dict):
                records[str(image_id)] = item

    if not records:
        raise FileNotFoundError(f"no annotation records found in {annotation_dir}")

    frame = pd.DataFrame.from_dict(records, orient="index")
    frame.index.name = "image_id"
    return frame


def prepare_hagrid(
    hagrid: Path,
    train_limit: int = 10_000,
    val_limit: int = 1_000,
    seed: int = 0,
    force: bool = False,
    destination: Path = HAGRID_IMAGES,
    manifest_dir: Path = MANIFEST_DIR,
) -> dict[str, Any]:
    """Materialize the selected HaGRID sample into data/train/hagrid + manifests."""
    frame = load_hagrid_frame(hagrid)
    missing = {"bboxes", "user_id"} - set(frame.columns)
    if missing:
        raise ValueError(f"HaGRID annotations are missing columns: {sorted(missing)}")

    images = {path.stem: path for path in (hagrid / "hagrid_30k").rglob("*.jpg")}
    if not images:
        raise FileNotFoundError(f"no HaGRID images found under {hagrid / 'hagrid_30k'}")
    frame = frame[frame.index.isin(images.keys())]

    users = sorted(frame["user_id"].dropna().unique().tolist())
    random.Random(seed).shuffle(users)
    val_users = set(users[:max(1, len(users) // 10)])

    train_rows = frame[~frame["user_id"].isin(val_users)]
    val_rows = frame[frame["user_id"].isin(val_users)]

    if destination.exists() and (
        not destination.is_dir() or any(destination.iterdir())
    ):
        if not force:
            raise FileExistsError(
                f"{destination} already exists; pass --force to replace it"
            )
        if destination.is_dir():
            shutil.rmtree(destination)
        else:
            destination.unlink()
    destination.mkdir(parents=True, exist_ok=True)

    counts = {"train": 0, "val": 0, "empty": 0}
    new_rows: dict[str, list[dict[str, Any]]] = {"train": [], "val": []}
    for split, rows, cap in (
        ("train", train_rows, train_limit),
        ("val", val_rows, val_limit),
    ):
        for uuid, row in rows.head(cap).iterrows():
            image_id = str(uuid)
            target = destination / f"hg_{image_id}.jpg"
            link_or_copy(images[image_id], target)
            boxes = []
            for box in (list(row["bboxes"]) if row["bboxes"] is not None else []):
                x, y, width, height = box
                boxes.append(
                    {
                        "bbox": [
                            max(0.0, min(1.0, x)),
                            max(0.0, min(1.0, y)),
                            max(0.0, min(1.0, x + width)),
                            max(0.0, min(1.0, y + height)),
                        ]
                    }
                )
            new_rows[split].append(
                {
                    "file": f"hagrid/images/hg_{image_id}.jpg",
                    "hands": boxes,
                    "source": "hagrid",
                    "origin": "hagrid",
                }
            )
            counts[split] += 1
            if not boxes:
                counts["empty"] += 1

    for split in ("train", "val"):
        path = manifest_dir / f"{split}.jsonl"
        kept = [
            row for row in read_manifest(path)
            if row.get("origin") != "hagrid" and row.get("source") != "hagrid"
        ]
        write_manifest(path, kept + new_rows[split])
    return counts
