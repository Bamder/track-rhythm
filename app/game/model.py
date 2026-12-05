from __future__ import annotations

import math

from app.game.domain.chart import Chart
from app.game.domain.constants import MAX_CATCHUP_TICKS
from app.game.domain.judge import Judge, JudgeEvent
from app.game.domain.score import Score


class GameModel:
    """Authoritative state for one play session (MVP Model)."""

    def __init__(self, chart: Chart) -> None:
        self.chart = chart
        self.score = Score()
        self.judge = Judge(chart, on_event=self._on_judge_event)

        self.logic_tick = math.floor(chart.ms_to_tick(0.0)) - 1
        self.last_audio_ms = 0.0
        self.finished = False
        self.paused = False
        self.resynced = False

        self._pending_events: list[JudgeEvent] = []
        self.last_event: JudgeEvent | None = None

    def _on_judge_event(self, event: JudgeEvent) -> None:
        self.score.on_judge(event.kind, event.grade)
        self._pending_events.append(event)
        self.last_event = event

    def start(self, audio_ms: float = 0.0) -> None:
        self.logic_tick = math.floor(self.chart.ms_to_tick(audio_ms)) - 1
        self.last_audio_ms = audio_ms
        self.finished = False
        self.paused = False
        self.resynced = False
        self._pending_events.clear()
        self.last_event = None

    def restart(self, audio_ms: float = 0.0) -> None:
        self.chart.reset_notes()
        self.score = Score()
        self.judge = Judge(self.chart, on_event=self._on_judge_event)
        self.start(audio_ms)

    def pause(self) -> None:
        self.paused = True

    def resume(self, audio_ms: float) -> None:
        self.paused = False
        self.last_audio_ms = audio_ms
        self.logic_tick = math.floor(self.chart.ms_to_tick(audio_ms)) - 1

    def advance_to_audio_ms(self, audio_ms: float) -> None:
        self.last_audio_ms = audio_ms
        if self.paused or self.finished:
            return

        target_tick = math.floor(self.chart.ms_to_tick(audio_ms))
        if target_tick <= self.logic_tick:
            if audio_ms >= self.chart.duration_ms:
                self.finished = True
            return

        if target_tick - self.logic_tick > MAX_CATCHUP_TICKS:
            self.resynced = True
            self.logic_tick = target_tick - 1

        while self.logic_tick < target_tick:
            self.logic_tick += 1
            self.judge.update(self.logic_tick)

        if audio_ms >= self.chart.duration_ms:
            self.finished = True

    def tap(self, lane: str, audio_ms: float) -> None:
        self.judge.tap(lane, audio_ms)

    def set_held(self, lane: str, active: bool) -> None:
        self.judge.set_held(lane, active)

    def pending_count(self) -> int:
        return self.judge.pending_count()

    def take_events(self) -> list[JudgeEvent]:
        events = self._pending_events
        self._pending_events = []
        return events
