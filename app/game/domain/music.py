from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VALID_TIMBRES = {"bass", "pluck", "bell", "pad", "piano"}
NOTE_PATTERN = re.compile(r"^[A-G][#b]?-?\d+$")


class MusicError(ValueError):
    pass


@dataclass
class MusicPart:
    timbre: str
    gain: float
    notes: list[list[Any]]

    def to_display(self) -> dict[str, Any]:
        return {
            "timbre": self.timbre,
            "gain": self.gain,
            "notes": self.notes,
        }


@dataclass
class MusicScore:
    bpm: float
    parts: list[MusicPart]

    def to_display(self) -> dict[str, Any]:
        return {
            "bpm": self.bpm,
            "parts": [part.to_display() for part in self.parts],
        }


def load_music_score(path: Path) -> MusicScore:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise MusicError(f"Failed to read music: {path}") from exc
    except json.JSONDecodeError as exc:
        raise MusicError(f"Music is not valid JSON: {exc}") from exc
    return build_music_score(raw)


def build_music_score(raw: Any) -> MusicScore:
    if not isinstance(raw, dict):
        raise MusicError("Music must be an object")

    bpm = _finite_number(raw.get("bpm", 0), "Music BPM")
    if bpm <= 0:
        raise MusicError("Music BPM must be greater than 0")

    parts_raw = raw.get("parts")
    if not isinstance(parts_raw, list) or not parts_raw:
        raise MusicError("Music parts must be a non-empty array")

    parts: list[MusicPart] = []
    for part_index, raw_part in enumerate(parts_raw):
        parts.append(_build_part(raw_part, part_index))

    return MusicScore(bpm=bpm, parts=parts)


def _build_part(raw: Any, part_index: int) -> MusicPart:
    if not isinstance(raw, dict):
        raise MusicError(f"Music part #{part_index} must be an object")

    timbre = str(raw.get("timbre", ""))
    if timbre not in VALID_TIMBRES:
        raise MusicError(
            f"Music part #{part_index} has an invalid timbre: {timbre!r}; "
            f"expected one of {sorted(VALID_TIMBRES)}"
        )

    gain = _finite_number(raw.get("gain", 0.2), f"Music part #{part_index} gain")
    if gain < 0:
        raise MusicError(f"Music part #{part_index} gain must not be negative")

    notes_raw = raw.get("notes")
    if not isinstance(notes_raw, list) or not notes_raw:
        raise MusicError(f"Music part #{part_index} notes must be a non-empty array")

    notes: list[list[Any]] = []
    for event_index, event in enumerate(notes_raw):
        if not isinstance(event, list) or len(event) != 3:
            raise MusicError(
                f"Music part #{part_index} note #{event_index} must be "
                "[startBeat, durationBeats, noteName]"
            )

        beat = _finite_number(event[0], f"Music part #{part_index} note #{event_index} beat")
        duration = _finite_number(
            event[1],
            f"Music part #{part_index} note #{event_index} duration",
        )
        note = event[2]

        if beat < 0:
            raise MusicError(f"Music part #{part_index} note #{event_index} beat must be >= 0")
        if duration <= 0:
            raise MusicError(f"Music part #{part_index} note #{event_index} duration must be > 0")
        if not isinstance(note, str) or not NOTE_PATTERN.fullmatch(note):
            raise MusicError(
                f"Music part #{part_index} note #{event_index} has an invalid note name: {note!r}"
            )

        notes.append([beat, duration, note])

    return MusicPart(timbre=timbre, gain=gain, notes=notes)


def _finite_number(value: Any, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise MusicError(f"{label} must be a number") from exc
    if not math.isfinite(number):
        raise MusicError(f"{label} must be finite")
    return number
