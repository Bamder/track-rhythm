from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.game.domain.chart import ChartError, build_chart
from app.game.domain.music import MusicError, build_music_score, load_music_score

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"

TRACKS_DIR = ROOT / "tracks"
CHART_DIR = TRACKS_DIR / "charts"
MUSIC_DIR = TRACKS_DIR / "music"
AUDIO_DIR = ROOT / "app" / "static" / "audio"

MAX_AUDIO_BYTES = 128 * 1024 * 1024
MAX_MUSIC_BYTES = 2 * 1024 * 1024
AUDIO_EXTENSIONS = {".ogg", ".mp3", ".wav", ".m4a", ".flac", ".webm"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

api = APIRouter(prefix="/api")
audio = APIRouter()


def _load_music(name: str):
    return load_music_score(TRACKS_DIR / name)


def _clean_chart_name(name: str) -> str:
    value = (name or "").strip()
    if value.lower().endswith(".json"):
        value = value[:-5]
    if not value or not SAFE_NAME.fullmatch(value):
        raise HTTPException(
            status_code=400,
            detail="Chart names may contain only letters, numbers, dots, dashes, and underscores.",
        )
    return value


def _chart_path(name: str) -> Path:
    return CHART_DIR / f"{_clean_chart_name(name)}.json"


def _chart_metadata(path: Path) -> dict[str, Any]:
    entry: dict[str, Any] = {"name": path.stem, "file": path.name}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        chart = build_chart(raw, music_loader=_load_music)
    except (OSError, json.JSONDecodeError, ChartError) as exc:
        entry["title"] = path.stem
        entry["error"] = str(exc)
        return entry

    entry.update(
        {
            "title": chart.title,
            "bpm": chart.bpm,
            "beats_per_bar": chart.beats_per_bar,
            "notes": len(chart.notes),
            "duration_ms": chart.duration_ms,
        }
    )
    return entry


@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@api.get("/charts")
def list_charts() -> dict[str, list[dict[str, Any]]]:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    return {"charts": [_chart_metadata(path) for path in sorted(CHART_DIR.glob("*.json"))]}


@api.get("/charts/{name}")
def get_chart(name: str):
    path = _chart_path(name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Chart not found: {path.name}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"Chart is not valid JSON: {exc}") from exc


@api.put("/charts/{name}")
def save_chart(name: str, chart: dict[str, Any] = Body(...)) -> dict[str, str]:
    try:
        build_chart(chart, music_loader=_load_music)
    except ChartError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    target = _chart_path(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        payload = json.dumps(chart, ensure_ascii=False, indent=2) + "\n"
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        temporary.replace(target)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save chart: {exc}") from exc

    return {"saved": target.name, "path": f"charts/{target.name}"}


@api.get("/music")
def list_music() -> dict[str, list[dict[str, str]]]:
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    entries = [
        {"name": path.name, "path": f"music/{path.name}"}
        for path in sorted(MUSIC_DIR.glob("*.json"))
    ]
    return {"music": entries}


@api.get("/music-score")
def get_music_score(path: str):
    clean = (path or "").strip().replace("\\", "/")
    if not clean or ".." in clean or clean.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid music path.")
    if not clean.lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Music score must be a JSON file.")

    root = TRACKS_DIR.resolve()
    target = (TRACKS_DIR / clean).resolve()
    if root not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail=f"Music score not found: {clean}")

    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid music score: {exc}") from exc

    try:
        return build_music_score(raw).to_display()
    except MusicError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@api.post("/music")
async def upload_music(request: Request, filename: str) -> dict[str, Any]:
    if not SAFE_NAME.fullmatch(filename):
        raise HTTPException(status_code=400, detail="Invalid music filename.")
    if Path(filename).suffix.lower() != ".json":
        raise HTTPException(status_code=400, detail="Music score must be a JSON file.")
    safe = filename

    body = await request.body()
    if not body:
        raise HTTPException(status_code=400, detail="Music score file is empty.")
    if len(body) > MAX_MUSIC_BYTES:
        raise HTTPException(status_code=413, detail="Music score file is too large.")

    try:
        raw = json.loads(body.decode("utf-8"))
        score = build_music_score(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, MusicError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid music score: {exc}") from exc

    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    target = MUSIC_DIR / safe
    try:
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(
            json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(target)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save music score: {exc}") from exc

    return {
        "name": safe,
        "path": f"music/{safe}",
        "size": len(body),
        "bpm": score.bpm,
        "parts": len(score.parts),
    }


@api.get("/audio")
def list_audio() -> dict[str, list[dict[str, Any]]]:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    for path in sorted(AUDIO_DIR.iterdir()):
        if path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS:
            entries.append(
                {
                    "name": path.name,
                    "path": f"audio/{path.name}",
                    "size": path.stat().st_size,
                }
            )
    return {"audio": entries}


@api.post("/audio")
async def upload_audio(request: Request, filename: str) -> dict[str, Any]:
    if not SAFE_NAME.fullmatch(filename):
        raise HTTPException(status_code=400, detail="Invalid audio filename.")
    if Path(filename).suffix.lower() not in AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio type. Use one of: {', '.join(sorted(AUDIO_EXTENSIONS))}.",
        )
    safe = filename

    body = await request.body()
    if not body:
        raise HTTPException(status_code=400, detail="Audio file is empty.")
    if len(body) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file is too large.")

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    target = AUDIO_DIR / safe
    try:
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_bytes(body)
        temporary.replace(target)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save audio: {exc}") from exc

    return {"name": safe, "path": f"audio/{safe}", "size": len(body)}


@audio.get("/audio/{name:path}")
def get_audio(name: str):
    root = AUDIO_DIR.resolve()
    target = (AUDIO_DIR / name).resolve()
    if root not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Audio file not found.")
    return FileResponse(target)


app = FastAPI(title="TrackRhythm ChartMaker")


@app.middleware("http")
async def no_cache_static(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(api)
app.include_router(audio)
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
