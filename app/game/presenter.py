from __future__ import annotations

from typing import Any, Iterable

from app.game.domain.chart import Chart
from app.game.input.base import InputEvent, InputSource
from app.game.model import GameModel
from app.game.view import GameView


class GamePresenter:
    """Input → model → view orchestration (MVP Presenter).

    The presenter exposes game actions. Transport-specific message dispatch
    lives in :class:`app.game.session.GameSession`, so this class can also be
    driven by a local GUI, a CLI, or tests without speaking WebSocket.
    """

    def __init__(self, chart: Chart, source: InputSource, chart_path: str | None = None) -> None:
        self.chart = chart
        self.source = source
        self.chart_path = chart_path
        self.model = GameModel(chart)
        self.view = GameView()

    def init_payload(self) -> dict[str, Any]:
        return self.view.init(
            self.source.name,
            self.chart,
            self.chart_path,
            self._input_info(),
        )

    def start(self, audio_ms: float = 0.0) -> dict[str, Any]:
        self.model.start(audio_ms)
        return self.view.render(self.model)

    def restart(self, audio_ms: float = 0.0) -> dict[str, Any]:
        self.source.reset()
        self.model.restart(audio_ms)
        return self.view.render(self.model)

    def sync(self, audio_ms: float = 0.0) -> dict[str, Any]:
        self.model.advance_to_audio_ms(audio_ms)
        return self.view.render(self.model)

    def pause(self) -> dict[str, Any]:
        self.model.pause()
        return self.view.render(self.model)

    def resume(self, audio_ms: float = 0.0) -> dict[str, Any]:
        self.model.resume(audio_ms)
        return self.view.render(self.model)

    def process_input(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Feed any source message through the same event/visual pipeline."""
        result = self.source.handle(message)
        snapshot = None
        if result.events:
            self._apply(result.events)
            snapshot = self.view.render(self.model)

        if result.visual is not None:
            return self.view.vision(
                result.visual,
                snapshot,
                self._input_payloads(result.events),
            )
        return snapshot

    def _apply(self, events: Iterable[InputEvent]) -> None:
        for event in events:
            self.model.advance_to_audio_ms(event.audio_ms)
            if event.kind == "tap":
                self.model.tap(event.lane, event.audio_ms)
            elif event.kind == "hold":
                self.model.set_held(event.lane, event.active)

    @staticmethod
    def _input_payloads(events: Iterable[InputEvent]) -> list[dict[str, Any]]:
        return [
            {"kind": event.kind, "lane": event.lane, "active": event.active}
            for event in events
        ]

    def _input_info(self) -> dict[str, Any]:
        capabilities = self.source.capabilities
        return {
            "name": self.source.name,
            "label": capabilities.label or self.source.name,
            "camera": capabilities.camera,
            "visual": capabilities.visual,
        }
