from __future__ import annotations

from pathlib import Path

from app.config import CHART_DIR, TRACKS_DIR
from app.game.domain.chart import Chart, ChartError, load_chart


def resolve_chart(requested: str | None) -> Path:
    """Resolve a client-supplied chart name inside the configured chart directory."""
    name = (requested or "canon-in-c.json").replace("\\", "/")
    if name.startswith("charts/"):
        name = name[len("charts/"):]

    candidate = (CHART_DIR / name).resolve()
    if CHART_DIR.resolve() not in candidate.parents:
        raise ChartError("Invalid chart path")
    if not candidate.is_file():
        raise ChartError(f"Chart not found: {name}")
    return candidate


def load_chart_file(chart_file: Path) -> Chart:
    return load_chart(chart_file, data_root=TRACKS_DIR)


def chart_name(path: Path) -> str:
    return f"charts/{path.name}"
