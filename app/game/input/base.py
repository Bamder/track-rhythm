from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Literal, TypedDict

Lane = Literal["up", "down"]
EventKind = Literal["tap", "hold"]


class HandVisual(TypedDict):
    """One tracked hand as serialized for the camera overlay."""

    side: str
    box: list[float]
    active: bool


class VisualDiagnostics(TypedDict):
    """Optional per-frame tracking data sent alongside input events."""

    hands: list[HandVisual]
    trails: dict[str, list[tuple[float, float]]]


@dataclass(frozen=True)
class InputEvent:
    kind: EventKind
    lane: Lane
    active: bool = False
    audio_ms: float = 0.0
    source: str = ""


@dataclass(frozen=True)
class InputCapabilities:
    """What a front-end may need to know before starting an input direction."""

    label: str = ""
    camera: bool = False
    visual: bool = False


@dataclass(frozen=True)
class InputResult:
    """Transport-agnostic result of feeding one message to an input source."""

    events: tuple[InputEvent, ...] = ()
    visual: VisualDiagnostics | None = None


class InputSource(ABC):
    """Unified, isomorphic contract for every input direction.

    Every direction has the same lifecycle:
    ``prepare() -> handle(message) -> InputResult -> reset()``.
    Keyboard and gesture sources differ only in how they turn a message into
    events and optional visual diagnostics.
    """

    name: str
    capabilities = InputCapabilities()

    def prepare(self) -> None:
        """Optional warm-up; must be safe to call for every source."""

    @abstractmethod
    def handle(self, message: dict[str, Any]) -> InputResult:
        ...

    @abstractmethod
    def reset(self) -> None:
        ...

    def release_all(self) -> list[InputEvent]:
        return []
