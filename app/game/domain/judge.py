from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from app.game.domain.chart import Chart, Note
from app.game.domain.constants import (
    CHECK_OFFSET_TICKS,
    FINALIZE_DELAY_TICKS,
    GREAT_TICKS,
    HOLD_GRACE_TICKS,
    TICK_MS,
)


@dataclass
class JudgeEvent:
    kind: str
    note: Note
    grade: str
    delta_ticks: int | None = None
    audio_ms: float | None = None


class Judge:
    """Turn input events into note judgments."""

    def __init__(
        self,
        chart: Chart,
        on_event: Callable[[JudgeEvent], None] | None = None,
        check_offset_ticks: float = CHECK_OFFSET_TICKS,
    ) -> None:
        self.chart = chart
        self.on_event = on_event or (lambda event: None)
        self.check_offset_ticks = check_offset_ticks

        self.notes = chart.notes
        self.by_lane: dict[str, list[Note]] = {"up": [], "down": []}
        for note in self.notes:
            self.by_lane[note.lane].append(note)
        for lane in self.by_lane:
            self.by_lane[lane].sort(key=lambda note: note.tick)

        self.lane_held = {"up": False, "down": False}
        self.last_event: dict | None = None

    def set_held(self, lane: str, active: bool) -> None:
        if lane in self.lane_held:
            self.lane_held[lane] = bool(active)

    def set_check_offset(self, ticks: float) -> None:
        self.check_offset_ticks = float(ticks)

    def expected_ms(self, note: Note) -> float:
        return self.chart.tick_to_ms(note.tick) + self.check_offset_ticks * TICK_MS

    def finalize_tick(self, note: Note) -> int:
        return (
            note.tick
            + int(self.check_offset_ticks)
            + GREAT_TICKS
            + FINALIZE_DELAY_TICKS
        )

    def tap(self, lane: str, audio_ms: float) -> Note | None:
        best: Note | None = None
        best_delta = 0
        best_abs = 10**9

        for note in self.by_lane.get(lane, []):
            if note.state != "pending":
                continue

            delta_ms = audio_ms - self.expected_ms(note)
            delta_ticks = _round_half_up(delta_ms / TICK_MS)
            absolute = abs(delta_ticks)

            if absolute > GREAT_TICKS:
                continue

            if absolute < best_abs or (
                absolute == best_abs and best is not None and note.tick < best.tick
            ):
                best = note
                best_abs = absolute
                best_delta = delta_ticks

        event_tick = _round_half_up(self.chart.ms_to_tick(audio_ms))

        if best is None:
            self.last_event = {
                "matched": False,
                "lane": lane,
                "eventTick": event_tick,
                "deltaTicks": None,
                "grade": None,
                "noteId": None,
            }
            return None

        grade = "EP" if best_delta == 0 else "Perfect" if best_abs == 1 else "Great"

        if best.type == "hold":
            best.state = "holding"
            best.head_grade = grade
            best.delta_ticks = best_delta
            best.started_tick = event_tick
            best.release_ticks = 0
            best.broken = False
            best.done_tick = None
            kind = "head"
        else:
            best.state = "done"
            best.grade = grade
            best.delta_ticks = best_delta
            best.done_tick = event_tick
            kind = "tap"

        self.last_event = {
            "matched": True,
            "lane": lane,
            "eventTick": event_tick,
            "deltaTicks": best_delta,
            "grade": grade,
            "noteId": best.id,
        }
        self.on_event(JudgeEvent(kind, best, grade, best_delta, audio_ms))
        return best

    def update(self, tick: int) -> None:
        for note in self.notes:
            if note.state == "pending":
                # Holding through a Hold head starts it automatically, so a
                # Hold can follow a rapid tap run without a re-press.
                if note.type == "hold" and self.lane_held.get(note.lane, False):
                    delta = tick - note.tick
                    if 0 <= delta <= GREAT_TICKS:
                        grade = "EP" if delta == 0 else "Perfect" if delta == 1 else "Great"
                        note.state = "holding"
                        note.head_grade = grade
                        note.delta_ticks = delta
                        note.started_tick = tick
                        note.release_ticks = 0
                        note.broken = False
                        note.done_tick = None
                        self.last_event = {
                            "matched": True,
                            "lane": note.lane,
                            "eventTick": tick,
                            "deltaTicks": delta,
                            "grade": grade,
                            "noteId": note.id,
                        }
                        self.on_event(JudgeEvent(
                            "head",
                            note,
                            grade,
                            delta,
                            self.chart.tick_to_ms(tick),
                        ))
                        continue

                if tick >= self.finalize_tick(note):
                    note.state = "done"
                    note.grade = "Miss"
                    note.done_tick = tick
                    self.on_event(JudgeEvent("miss", note, "Miss"))
                continue

            if note.state != "holding":
                continue

            if self.lane_held.get(note.lane, False):
                note.release_ticks = 0
            else:
                note.release_ticks += 1

            end_tick = note.end_tick
            if end_tick is None:
                continue

            if (
                note.release_ticks > HOLD_GRACE_TICKS
                and tick < end_tick - GREAT_TICKS
            ):
                note.state = "done"
                note.broken = True
                note.tail_grade = "Broken"
                note.done_tick = tick
                self.on_event(JudgeEvent("tail", note, "Broken"))
                continue

            if tick >= end_tick:
                note.state = "done"
                note.tail_grade = "Complete"
                note.done_tick = tick
                self.on_event(JudgeEvent("tail", note, "Complete"))

    def pending_count(self) -> int:
        return sum(1 for note in self.notes if note.state != "done")


def _round_half_up(value: float) -> int:
    return int(math.floor(value + 0.5))
