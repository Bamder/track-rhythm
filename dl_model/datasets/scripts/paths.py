"""Shared paths for the dataset operation scripts."""

from __future__ import annotations

from pathlib import Path

SCRIPTS_ROOT = Path(__file__).resolve().parent
DATASETS_ROOT = SCRIPTS_ROOT.parent
ROOT = DATASETS_ROOT.parents[1]

HAND_BOXES_ROOT = DATASETS_ROOT / "hand_boxes_clear"
DATA_ROOT = HAND_BOXES_ROOT / "data"
TRAIN_ROOT = DATA_ROOT / "train"
MANIFEST_DIR = TRAIN_ROOT / "manifests"
HAGRID_IMAGES = TRAIN_ROOT / "hagrid" / "images"
DATASET_ROOT = TRAIN_ROOT / "yolo_hand"
DATA_YAML = DATASET_ROOT / "data.yaml"
PREVIEW_DIR = HAND_BOXES_ROOT / "previews" / "dataset"
RAW_ROOT = DATA_ROOT / "raw"

# Backwards-compatible alias used by older scripts.
RAW = RAW_ROOT
