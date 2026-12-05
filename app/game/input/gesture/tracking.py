"""Temporal hand tracking for the gesture input adapter.

Detections come from the model in ``dl_model``; smoothing, gap bridging and the
"hold before active" rule belong to the input layer, not to the model package.
"""

from __future__ import annotations

import math

from dataclasses import dataclass, field

from dl_model.model.structure.hand_detector import RawHand

SIDES = ("left", "right")


@dataclass
class TrackerConfig:
    activation: int = 2
    # Frame counts, tuned for ~60 fps capture: bridge ~80 ms of detector dropouts.
    max_missing: int = 5
    # Blend factor at ``smoothing_ref_ms``; derived from dt so a faster capture
    # rate smooths more per frame while keeping the same wall-clock response.
    smoothing: float = 0.9
    smoothing_ref_ms: float = 1000.0 / 30.0
    hold_frames: int = 6


def smoothing_alpha(smoothing: float, dt_ms: float | None, ref_ms: float) -> float:
    """Return a per-frame blend factor that is independent of frame rate.

    ``smoothing`` is the factor that would be used at ``ref_ms``.  Values >= 1
    mean "use the raw sample" and pass through.
    """
    if dt_ms is None or dt_ms <= 0 or not (0.0 < smoothing < 1.0) or ref_ms <= 0:
        return smoothing
    tau = -ref_ms / math.log(1.0 - smoothing)
    return 1.0 - math.exp(-dt_ms / tau)


@dataclass
class TrackedHand:
    side: str
    box: tuple[float, float, float, float]
    active: bool
    frames_present: int


@dataclass
class FrameResult:
    raw: list[RawHand] = field(default_factory=list)
    tracked: list[TrackedHand] = field(default_factory=list)
    active: dict[str, bool] = field(default_factory=lambda: {"left": False, "right": False})


@dataclass
class _SideState:
    box: tuple[float, float, float, float] | None = None
    pending: int = 0
    missing: int = 0
    active: bool = False
    present_frames: int = 0


class HandTracker:
    """Smooth boxes and bridge short gaps; require a hold before reporting active."""

    def __init__(self, config: TrackerConfig | None = None):
        self.config = config or TrackerConfig()
        self.state = {side: _SideState() for side in SIDES}

    def reset(self) -> None:
        for side in SIDES:
            self.state[side] = _SideState()

    def update(
        self,
        detections: dict[str, tuple[float, float, float, float]],
        dt_ms: float | None = None,
    ) -> list[TrackedHand]:
        output: list[TrackedHand] = []
        smoothing = smoothing_alpha(
            self.config.smoothing, dt_ms, self.config.smoothing_ref_ms
        )

        for side in SIDES:
            state = self.state[side]
            detection = detections.get(side)

            if detection is None:
                if not state.active:
                    state.pending = 0
                    continue
                state.missing += 1
                if state.missing > self.config.max_missing:
                    self.state[side] = _SideState()
                    continue
                assert state.box is not None
                output.append(TrackedHand(
                    side, state.box, state.active and state.present_frames >= self.config.hold_frames,
                    state.present_frames,
                ))
                continue

            if not state.active:
                state.pending += 1
                if state.pending < self.config.activation:
                    continue
                state.active = True
                state.box = detection
                state.missing = 0
                state.present_frames = 1
            else:
                assert state.box is not None
                x1, y1, x2, y2 = state.box
                state.box = (
                    smoothing * detection[0] + (1 - smoothing) * x1,
                    smoothing * detection[1] + (1 - smoothing) * y1,
                    smoothing * detection[2] + (1 - smoothing) * x2,
                    smoothing * detection[3] + (1 - smoothing) * y2,
                )
                state.missing = 0
                state.present_frames += 1

            assert state.box is not None
            output.append(TrackedHand(
                side, state.box, state.present_frames >= self.config.hold_frames,
                state.present_frames,
            ))

        return output


def iou(first, second):
    x1 = max(first[0], second[0])
    y1 = max(first[1], second[1])
    x2 = min(first[2], second[2])
    y2 = min(first[3], second[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    intersection = (x2 - x1) * (y2 - y1)
    area = (first[2] - first[0]) * (first[3] - first[1])
    area += (second[2] - second[0]) * (second[3] - second[1])
    return intersection / max(area - intersection, 1e-6)
