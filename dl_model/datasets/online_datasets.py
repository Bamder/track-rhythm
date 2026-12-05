"""Thin entry point for the dataset operation scripts.

The implementation lives under ``dl_model/datasets/scripts/``:

- ``commands/``: download / prepare / build / preview CLI layers
- ``sources/``: per-source prepare adapters (HaGRID, IPN, AMI, LFW/COCO)
- ``sources/exporters/``: reusable raw-data exporters moved from the old
  DevTools pipeline

This module stays import-compatible with the rest of the project; in
particular, ``dl_model.model.scripts.train`` imports ``DATA_YAML`` from here.
"""

from __future__ import annotations

from .scripts.cli import main
from .scripts.common import ensure_dataset
from .scripts.paths import DATA_YAML

__all__ = ["DATA_YAML", "ensure_dataset", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
