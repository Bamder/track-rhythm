from __future__ import annotations

from pathlib import Path
from typing import Any

from app.game.chart_catalog import chart_name, load_chart_file, resolve_chart
from app.game.input.base import InputSource
from app.game.presenter import GamePresenter


class GameSession:
    """Own one play session and translate transport messages into presenter actions."""

    def __init__(self, chart_file: Path, source: InputSource) -> None:
        self.source = source
        self.chart_file = chart_file
        self.presenter = self._build_presenter()

    @classmethod
    def from_request(cls, requested: str | None, source: InputSource) -> "GameSession":
        return cls(resolve_chart(requested), source)

    def _build_presenter(self) -> GamePresenter:
        chart = load_chart_file(self.chart_file)
        return GamePresenter(chart, self.source, chart_name(self.chart_file))

    def init_payload(self) -> dict[str, Any]:
        return self.presenter.init_payload()

    def handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        message_type = message.get("type")

        if message_type == "load":
            return self._load(message.get("chart"))
        if message_type == "start":
            return self.presenter.start(float(message.get("audioMs", 0.0)))
        if message_type == "restart":
            return self.presenter.restart(float(message.get("audioMs", 0.0)))
        if message_type == "sync":
            return self.presenter.sync(float(message.get("audioMs", 0.0)))
        if message_type == "pause":
            return self.presenter.pause()
        if message_type == "resume":
            return self.presenter.resume(float(message.get("audioMs", 0.0)))

        return self.presenter.process_input(message)

    def _load(self, requested: str | None) -> dict[str, Any]:
        chart_file = resolve_chart(requested)
        self.source.reset()
        self.chart_file = chart_file
        self.presenter = self._build_presenter()
        return self.init_payload()
