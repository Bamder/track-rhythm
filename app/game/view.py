from __future__ import annotations

from typing import Any, Iterable, Mapping

from app.game.domain.chart import Chart
from app.game.domain.judge import JudgeEvent
from app.game.input.base import VisualDiagnostics
from app.game.model import GameModel


class GameView:
    """Serialize GameModel into the JSON the browser draws."""

    def init(
        self,
        mode: str,
        chart: Chart,
        chart_path: str | None = None,
        input_info: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "type": "init",
            "mode": mode,
            "input": dict(input_info or {}),
            "chartPath": chart_path,
            "chart": chart.to_display(),
        }

    def render(self, model: GameModel) -> dict[str, Any]:
        return {
            "type": "snapshot",
            "audioMs": model.last_audio_ms,
            "tick": model.logic_tick,
            "finished": model.finished,
            "paused": model.paused,
            "resynced": model.resynced,
            "pending": model.pending_count(),
            **model.score.to_dict(),
            "notes": [
                {
                    "id": note.id,
                    "state": note.state,
                    "grade": note.grade,
                    "headGrade": note.head_grade,
                    "tailGrade": note.tail_grade,
                    "deltaTicks": note.delta_ticks,
                    "broken": note.broken,
                    "doneTick": note.done_tick,
                }
                for note in model.chart.notes
            ],
            "events": [self._event(event) for event in model.take_events()],
            "lastEvent": self._event(model.last_event) if model.last_event else None,
        }

    def vision(
        self,
        vision: VisualDiagnostics | None,
        snapshot: dict[str, Any] | None = None,
        inputs: Iterable[Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return {
            "type": "vision",
            "vision": vision,
            "snapshot": snapshot,
            "inputs": [dict(item) for item in inputs or []],
        }

    @staticmethod
    def _event(event: JudgeEvent) -> dict[str, Any]:
        return {
            "kind": event.kind,
            "lane": event.note.lane,
            "noteId": event.note.id,
            "grade": event.grade,
            "deltaTicks": event.delta_ticks,
            "audioMs": event.audio_ms,
        }
