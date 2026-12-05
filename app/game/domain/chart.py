from __future__ import annotations

import json
import math
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from app.game.domain.constants import (
    GREAT_TICKS,
    MIN_NOTE_SPACING_TICKS,
    TICK_HZ,
    TICK_MS,
)
from app.game.domain.music import (
    MusicError,
    MusicScore,
    build_music_score,
    load_music_score,
)

VALID_LANES = {"up", "down"}
VALID_TYPES = {"tap", "hold"}


class ChartError(ValueError):
    pass


@dataclass
class Anchor:
    bar: int
    tick: int
    audio_ms: float


@dataclass
class Note:
    id: int
    lane: str
    type: str
    tick: int
    end_tick: int | None
    time_ms: float
    end_ms: float | None
    state: str = "pending"
    grade: str | None = None
    head_grade: str | None = None
    tail_grade: str | None = None
    delta_ticks: int | None = None
    broken: bool = False
    release_ticks: int = 0
    started_tick: int | None = None
    done_tick: int | None = None
    group: int = 0

    def reset(self) -> None:
        self.state = "pending"
        self.grade = None
        self.head_grade = None
        self.tail_grade = None
        self.delta_ticks = None
        self.broken = False
        self.release_ticks = 0
        self.started_tick = None
        self.done_tick = None


@dataclass
class Group:
    index: int
    start_tick: int
    end_tick: int
    note_ids: list[int] = field(default_factory=list)


@dataclass
class Chart:
    title: str
    audio: str | None
    bpm: float
    beats_per_bar: int
    tick_hz: int
    ticks_per_beat: float
    ticks_per_bar: int
    bar_ms: float
    duration_ms: float
    total_ticks: int
    timing_mode: str
    anchors: list[Anchor]
    groups: list[Group]
    notes: list[Note]
    music: MusicScore | None = None
    music_file: str | None = None
    warnings: list[str] = field(default_factory=list)

    _anchor_ticks: list[int] = field(init=False, repr=False)
    _anchor_ms: list[float] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if len(self.anchors) < 2:
            raise ChartError("The timing map requires at least two anchors")
        self._anchor_ticks = [anchor.tick for anchor in self.anchors]
        self._anchor_ms = [anchor.audio_ms for anchor in self.anchors]

    def reset_notes(self) -> None:
        for note in self.notes:
            note.reset()

    def tick_to_ms(self, tick: float) -> float:
        index = _segment_index(self._anchor_ticks, tick)
        a = self.anchors[index]
        b = self.anchors[index + 1]
        ratio = (tick - a.tick) / (b.tick - a.tick)
        return a.audio_ms + ratio * (b.audio_ms - a.audio_ms)

    def ms_to_tick(self, audio_ms: float) -> float:
        index = _segment_index(self._anchor_ms, audio_ms)
        a = self.anchors[index]
        b = self.anchors[index + 1]
        ratio = (audio_ms - a.audio_ms) / (b.audio_ms - a.audio_ms)
        return a.tick + ratio * (b.tick - a.tick)

    def to_display(self) -> dict[str, Any]:
        display: dict[str, Any] = {
            "title": self.title,
            "audio": self.audio,
            "bpm": self.bpm,
            "beats_per_bar": self.beats_per_bar,
            "tick_hz": self.tick_hz,
            "tick_ms": TICK_MS,
            "duration_ms": self.duration_ms,
            "total_ticks": self.total_ticks,
            "timing_mode": self.timing_mode,
            "notes": [
                {
                    "id": note.id,
                    "lane": note.lane,
                    "type": note.type,
                    "start_ms": note.time_ms,
                    "end_ms": note.end_ms,
                    "start_tick": note.tick,
                    "end_tick": note.end_tick,
                }
                for note in self.notes
            ],
        }
        if self.music is not None:
            # Send the validated score inline instead of a file path.
            display["music"] = self.music.to_display()
        elif self.music_file is not None:
            # Charts built without a music loader keep the path.
            display["music_file"] = self.music_file
        return display


def load_chart(path: Path, data_root: Path | None = None) -> Chart:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ChartError(f"Failed to read chart: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ChartError(f"Chart is not valid JSON: {exc}") from exc

    # Built-in charts live in <tracks>/charts and reference <tracks>/music.
    root = data_root or path.parent.parent

    def music_loader(name: str) -> MusicScore:
        return load_music_score(root / name)

    return build_chart(raw, music_loader=music_loader)


def build_chart(
    raw: dict[str, Any],
    music_loader: Callable[[str], MusicScore] | None = None,
) -> Chart:
    if not isinstance(raw, dict):
        raise ChartError("Invalid chart format")

    timing = raw.get("timing") or {}
    bpm = float(timing.get("bpm", 120))
    beats_per_bar = int(timing.get("beats_per_bar", 4))
    tick_hz = float(timing.get("tick_hz", TICK_HZ))

    if bpm <= 0:
        raise ChartError("BPM must be greater than 0")
    if beats_per_bar <= 0:
        raise ChartError("beats_per_bar must be greater than 0")
    if abs(tick_hz - TICK_HZ) > 1e-9:
        raise ChartError(f"This version only supports {TICK_HZ}Hz judgment ticks; chart is configured for {tick_hz}Hz")

    ticks_per_beat = tick_hz * 60.0 / bpm
    ticks_per_bar = max(1, _round_half_up(ticks_per_beat * beats_per_bar))
    bar_ms = ticks_per_bar * TICK_MS
    warnings: list[str] = []

    music = raw.get("music")
    music_file = raw.get("music_file")

    # Older charts use ``music`` as a path; new charts use ``music_file``.
    if isinstance(music, str):
        if music_file is not None:
            raise ChartError("Specify either music or music_file, not both")
        music_file = music
        music = None

    if music is not None and not isinstance(music, dict):
        raise ChartError("music must be an object or a file path")
    if music is not None and music_file is not None:
        raise ChartError("Specify either music or music_file, not both")
    if music_file is not None:
        if not isinstance(music_file, str) or not music_file.strip():
            raise ChartError("music_file must be a non-empty string")
        if ".." in music_file or "://" in music_file or music_file[:1] in ("/", "\\"):
            raise ChartError("music_file must be a relative path inside the track data directory")

    # Inline scores are validated here; external ones come from music_loader.
    if music is not None:
        try:
            music = build_music_score(music)
        except MusicError as exc:
            raise ChartError(f"Invalid music: {exc}") from exc
    elif music_file is not None and music_loader is not None:
        try:
            music = music_loader(music_file)
        except MusicError as exc:
            raise ChartError(f"Invalid music file {music_file}: {exc}") from exc

    if music is not None and abs(music.bpm - bpm) > 1e-9:
        warnings.append(f"Music BPM {music.bpm:g} differs from chart BPM {bpm:g}")

    notes_raw = raw.get("notes") or []
    if not isinstance(notes_raw, list):
        raise ChartError("notes must be an array")

    duration_ms = float(raw.get("duration_ms") or 0)
    if duration_ms <= 0:
        last_beat = 0.0
        for raw_note in notes_raw:
            last_beat = max(
                last_beat,
                float(raw_note.get("end_beat", raw_note.get("beat", 0))),
            )
        duration_ms = math.ceil((last_beat * 60000.0 / bpm + 4000.0) / bar_ms) * bar_ms

    anchors = _build_anchors(
        timing,
        ticks_per_bar=ticks_per_bar,
        bar_ms=bar_ms,
        duration_ms=duration_ms,
        warnings=warnings,
    )

    notes = [
        _build_note(raw_note, index, bpm, anchors)
        for index, raw_note in enumerate(notes_raw)
    ]

    _validate_notes(notes)

    total_ticks = max(1, math.ceil(duration_ms / TICK_MS))
    for note in notes:
        total_ticks = max(total_ticks, (note.end_tick or note.tick) + 1)

    group_count = math.ceil(total_ticks / ticks_per_bar)
    groups = [
        Group(index=index, start_tick=index * ticks_per_bar, end_tick=(index + 1) * ticks_per_bar)
        for index in range(group_count)
    ]

    for note in notes:
        note.group = note.tick // ticks_per_bar
        if note.group >= len(groups):
            raise ChartError(f"Note #{note.id} falls outside a FrameGroup")
        groups[note.group].note_ids.append(note.id)

    return Chart(
        title=str(raw.get("title") or "Untitled"),
        audio=raw.get("audio"),
        bpm=bpm,
        beats_per_bar=beats_per_bar,
        tick_hz=int(TICK_HZ),
        ticks_per_beat=ticks_per_beat,
        ticks_per_bar=ticks_per_bar,
        bar_ms=bar_ms,
        duration_ms=duration_ms,
        total_ticks=total_ticks,
        timing_mode="anchored" if timing.get("mode") == "anchored" else "grid",
        anchors=anchors,
        groups=groups,
        notes=notes,
        music=music,
        music_file=music_file,
        warnings=warnings,
    )


def _build_anchors(
    timing: dict[str, Any],
    *,
    ticks_per_bar: int,
    bar_ms: float,
    duration_ms: float,
    warnings: list[str],
) -> list[Anchor]:
    if timing.get("mode") == "anchored":
        raw_anchors = timing.get("anchors")
        if not isinstance(raw_anchors, list) or len(raw_anchors) < 2:
            raise ChartError("Anchored mode requires at least two anchors")

        anchors = [
            Anchor(
                bar=int(anchor["bar"]),
                tick=int(anchor["bar"]) * ticks_per_bar,
                audio_ms=float(anchor["audio_ms"]),
            )
            for anchor in raw_anchors
        ]
        anchors.sort(key=lambda anchor: anchor.tick)

        if anchors[0].tick != 0:
            raise ChartError("Anchors must start at bar 0")

        for previous, current in zip(anchors, anchors[1:]):
            if current.tick <= previous.tick:
                raise ChartError("Anchor bars must be strictly increasing")
            if current.audio_ms <= previous.audio_ms:
                raise ChartError("Anchor audio_ms values must be strictly increasing")

            nominal_ms = (current.tick - previous.tick) * TICK_MS
            actual_ms = current.audio_ms - previous.audio_ms
            slope = actual_ms / nominal_ms
            if slope < 0.8 or slope > 1.25:
                warnings.append(
                    f"Anchors bar {previous.bar} -> {current.bar} have a large duration deviation "
                    f"({slope * 100:.1f}%)"
                )

        if anchors[-1].audio_ms < duration_ms:
            warnings.append("Anchors do not cover the end of the chart; extrapolating with the last segment slope")

        return anchors

    intro_ms = float(timing.get("intro_ms", 0))
    bars = max(1, math.ceil((duration_ms - intro_ms) / bar_ms))
    return [
        Anchor(bar=bar, tick=bar * ticks_per_bar, audio_ms=intro_ms + bar * bar_ms)
        for bar in range(bars + 1)
    ]


def _build_note(
    raw_note: dict[str, Any],
    index: int,
    bpm: float,
    anchors: list[Anchor],
) -> Note:
    note_id = int(raw_note.get("id", index + 1))
    lane = str(raw_note.get("lane", ""))
    note_type = str(raw_note.get("type", "tap"))

    if lane not in VALID_LANES:
        raise ChartError(f"Note #{note_id} has an invalid lane: {lane}")
    if note_type not in VALID_TYPES:
        raise ChartError(f"Note #{note_id} has an invalid type: {note_type}")

    beat = float(raw_note.get("beat", -1))
    if beat < 0:
        raise ChartError(f"Note #{note_id} has an invalid beat")

    tick = _round_half_up(beat * 60000.0 / bpm / TICK_MS)
    beat_ms = beat * 60000.0 / bpm

    end_tick: int | None = None
    if note_type == "hold":
        end_beat = float(raw_note.get("end_beat", -1))
        if end_beat <= beat:
            raise ChartError(f"Hold #{note_id} has an invalid end_beat")
        end_tick = _round_half_up(end_beat * 60000.0 / bpm / TICK_MS)
        if end_tick <= tick:
            raise ChartError(f"Hold #{note_id} end tick must be greater than its start tick")
        if end_tick - tick < 4:
            raise ChartError(f"Hold #{note_id} is too short; it needs at least 4 judgment ticks")

    return Note(
        id=note_id,
        lane=lane,
        type=note_type,
        tick=tick,
        end_tick=end_tick,
        time_ms=_tick_to_ms(anchors, tick),
        end_ms=_tick_to_ms(anchors, end_tick) if end_tick is not None else None,
    )


def _validate_notes(notes: list[Note]) -> None:
    by_lane: dict[str, list[Note]] = {"up": [], "down": []}
    for note in notes:
        by_lane[note.lane].append(note)

    for lane in ("up", "down"):
        sorted_notes = sorted(by_lane[lane], key=lambda note: note.tick)
        for previous, current in zip(sorted_notes, sorted_notes[1:]):
            gap = current.tick - previous.tick
            if gap < MIN_NOTE_SPACING_TICKS:
                raise ChartError(
                    f"Notes #{previous.id} and #{current.id} on the same lane are {gap} ticks apart, "
                    f"less than the minimum spacing of {MIN_NOTE_SPACING_TICKS} ticks"
                )

    holds = [note for note in notes if note.type == "hold"]

    for hold in holds:
        hold_end = hold.end_tick
        if hold_end is None:
            raise ChartError(f"Hold #{hold.id} is missing end_tick")
        for note in notes:
            if note is hold or note.type == "hold":
                continue
            if note.lane != hold.lane:
                continue
            if hold.tick <= note.tick <= hold_end + GREAT_TICKS:
                raise ChartError(
                    f"Hold #{hold.id} overlaps tap note #{note.id} on the same lane: "
                    "the held lane cannot be tapped"
                )

    for index, hold in enumerate(holds):
        hold_end = hold.end_tick
        if hold_end is None:
            raise ChartError(f"Hold #{hold.id} is missing end_tick")
        for other in holds[index + 1:]:
            if other.lane != hold.lane:
                continue
            other_end = other.end_tick
            if other_end is None:
                raise ChartError(f"Hold #{other.id} is missing end_tick")
            if hold.tick < other_end and other.tick < hold_end:
                raise ChartError(
                    f"Hold #{hold.id} overlaps Hold #{other.id} on lane {hold.lane}"
                )


def _tick_to_ms(anchors: list[Anchor], tick: float) -> float:
    index = _segment_index([anchor.tick for anchor in anchors], tick)
    a = anchors[index]
    b = anchors[index + 1]
    ratio = (tick - a.tick) / (b.tick - a.tick)
    return a.audio_ms + ratio * (b.audio_ms - a.audio_ms)


def _segment_index(values: list[float] | list[int], value: float) -> int:
    if len(values) < 2:
        return 0
    if value <= values[0]:
        return 0
    if value >= values[-1]:
        return len(values) - 2
    return bisect_right(values, value) - 1


def _round_half_up(value: float) -> int:
    return int(math.floor(value + 0.5))
