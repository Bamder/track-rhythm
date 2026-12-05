"""Hand dataset package: data files + dataset scripts."""

from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent / "data" / "train"

__all__ = ["DEFAULT_ROOT"]
