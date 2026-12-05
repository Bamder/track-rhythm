from __future__ import annotations

from typing import Any

from app.game.input.base import (
    InputCapabilities,
    InputEvent,
    InputResult,
    InputSource,
    Lane,
)

KEY_TO_LANE: dict[str, Lane] = {
    "KeyF": "up",
    "KeyJ": "down",
}


class KeyboardSource(InputSource):
    name = "keyboard"
    capabilities = InputCapabilities(label="Keyboard", camera=False, visual=False)

    def __init__(self) -> None:
        self.held: dict[Lane, bool] = {"up": False, "down": False}

    def handle(self, message: dict[str, Any]) -> InputResult:
        if message.get("type") != "key":
            return InputResult()

        lane = KEY_TO_LANE.get(str(message.get("code", "")))
        if lane is None:
            return InputResult()

        down = bool(message.get("down"))
        audio_ms = float(message.get("audioMs", 0.0))

        if down:
            if self.held[lane]:
                return InputResult()
            self.held[lane] = True
            return InputResult(events=(
                InputEvent("tap", lane, audio_ms=audio_ms, source=self.name),
                InputEvent("hold", lane, active=True, audio_ms=audio_ms, source=self.name),
            ))

        if not self.held[lane]:
            return InputResult()
        self.held[lane] = False
        return InputResult(events=(
            InputEvent("hold", lane, active=False, audio_ms=audio_ms, source=self.name),
        ))

    def reset(self) -> None:
        self.held = {"up": False, "down": False}

    def release_all(self) -> list[InputEvent]:
        events: list[InputEvent] = []
        for lane, held in self.held.items():
            if held:
                self.held[lane] = False
                events.append(InputEvent("hold", lane, active=False, source=self.name))
        return events
