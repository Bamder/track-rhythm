from __future__ import annotations

import base64
import io
import os

from pathlib import Path
from typing import Any

from PIL import Image

from app.config import (
    GESTURE_CONFIDENCE,
    GESTURE_DOWN_ENTER,
    GESTURE_IMGSZ,
    GESTURE_RELEASE_TRAVEL,
    GESTURE_TAP_REFRACTORY_MS,
    GESTURE_UP_RELEASE,
)
from app.game.input.base import (
    InputCapabilities,
    InputEvent,
    InputResult,
    InputSource,
    Lane,
    VisualDiagnostics,
)

TRAIL_LENGTH = 48
SIDES = ("left", "right")
MODEL_PATH = Path(__file__).resolve().parents[4] / "dl_model" / "checkpoints" / "yolo_hand.pt"


class GestureSource(InputSource):
    """Camera hand input with tracking and down-motion tap/hold detection.

    Expected message keys:
      image      base64 JPEG/data URL from the browser camera
      frame      optional already-decoded PIL image / numpy array
      audio_ms   audio clock in milliseconds (used for tap timing)
      time_ms    optional frame timestamp; falls back to audio_ms

    Left/right hands map to the up/down lanes by default.  A downward motion
    onset emits a tap and activates the hold (like a keydown); keeping the hand
    below the height where the motion started sustains the hold.  A fast upward
    flick releases it even if the hand is still below that height, and a slow
    return to the start height also releases.  Repeated taps therefore do not
    need to reach the exact original position.

    ``handle()`` returns an ``InputResult``: the same event contract as the
    keyboard, plus optional tracked boxes and recent centers for the front-end
    camera overlay. Trails only use boxes that survived the tracker.

    The detector comes from ``dl_model.model.structure``; tracking and motion
    live in this package because they are input semantics, not model code.
    """

    name = "gesture"
    capabilities = InputCapabilities(label="Gesture", camera=True, visual=True)

    def __init__(self, side_to_lane: dict[str, Lane] | None = None):
        self.side_to_lane = side_to_lane or {"left": "up", "right": "down"}
        self.detector: Any = None
        self.tracker: Any = None
        self.motion: Any = None
        self.held: dict[Lane, bool] = {"up": False, "down": False}
        self.frame_index = 0
        self.trails: dict[str, list[tuple[float, float]]] = {side: [] for side in SIDES}
        self.last_vision: VisualDiagnostics | None = None
        self.last_frame_ms: float | None = None

    def prepare(self) -> None:
        """Load the detector and warm up before the first camera frame."""
        self._ensure()
        self.detector.warmup()
        print(
            f"[gesture] detector ready: imgsz={getattr(self.detector, 'imgsz', '?')} "
            f"device={getattr(self.detector, 'device', '?')}",
            flush=True,
        )

    def _ensure(self) -> None:
        if self.detector is None:
            from dl_model.model.structure.hand_detector import HandDetector

            if not MODEL_PATH.is_file():
                raise RuntimeError(f"hand detector checkpoint missing: {MODEL_PATH}")
            self.detector = HandDetector(
                MODEL_PATH,
                imgsz=self._detector_imgsz(),
                confidence=GESTURE_CONFIDENCE,
            )
        if self.tracker is None:
            from app.game.input.gesture.tracking import HandTracker

            self.tracker = HandTracker()
        if self.motion is None:
            from app.game.input.gesture.motion import MotionConfig, MotionDetector

            self.motion = MotionDetector(MotionConfig(
                down_enter=GESTURE_DOWN_ENTER,
                hold_release_travel=GESTURE_RELEASE_TRAVEL,
                tap_refractory_ms=GESTURE_TAP_REFRACTORY_MS,
                up_release=GESTURE_UP_RELEASE,
            ))

    @staticmethod
    def _detector_imgsz() -> int:
        """Pick a latency-friendly default unless the environment overrides it."""
        if GESTURE_IMGSZ > 0:
            return GESTURE_IMGSZ
        import torch

        return 640 if torch.cuda.is_available() else 448

    @staticmethod
    def _decode_frame(value):
        if isinstance(value, (bytes, bytearray)):
            return Image.open(io.BytesIO(bytes(value))).convert("RGB")
        if not isinstance(value, str):
            return value
        if value.startswith("data:"):
            value = value.split(",", 1)[1]
        return Image.open(io.BytesIO(base64.b64decode(value))).convert("RGB")

    def handle(self, message: dict[str, Any]) -> InputResult:
        raw_frame = message.get("frame")
        if raw_frame is None:
            raw_frame = message.get("image")
        if raw_frame is None:
            return InputResult()

        time_ms = message.get("time_ms")
        if time_ms is None:
            time_ms = message.get("audio_ms")
        if time_ms is None:
            time_ms = self.frame_index * (1000.0 / 60.0)
        time_ms = float(time_ms)
        dt_ms = None if self.last_frame_ms is None else time_ms - self.last_frame_ms

        try:
            frame = self._decode_frame(raw_frame)
            self._ensure()
            raw = self.detector.detect(frame)
            tracked = self.tracker.update(
                {hand.side: hand.box for hand in raw}, dt_ms=dt_ms
            )
        except Exception as error:
            print(f"[gesture] frame error: {error!r}", flush=True)
            return InputResult(visual=self.last_vision)

        event_ms = message.get("audio_ms")
        event_ms = time_ms if event_ms is None else float(event_ms)
        if self.last_frame_ms is not None and time_ms - self.last_frame_ms > 500:
            self.trails = {side: [] for side in SIDES}
        self.last_frame_ms = time_ms
        self.frame_index += 1

        by_side = {hand.side: hand for hand in tracked}
        for side in SIDES:
            hand = by_side.get(side)
            if hand is None:
                self.trails[side].clear()
                continue
            center_x = (hand.box[0] + hand.box[2]) / 2
            center_y = (hand.box[1] + hand.box[3]) / 2
            trail = self.trails[side]
            trail.append((round(center_x, 4), round(center_y, 4)))
            del trail[:-TRAIL_LENGTH]

        vision: VisualDiagnostics = {
            "hands": [
                {
                    "side": hand.side,
                    "box": [round(float(value), 4) for value in hand.box],
                    "active": bool(hand.active),
                }
                for hand in tracked
            ],
            "trails": {side: list(self.trails[side]) for side in SIDES},
        }
        self.last_vision = vision

        events: list[InputEvent] = []
        for side, lane in self.side_to_lane.items():
            hand = by_side.get(side)
            if hand is None:
                motion_events = self.motion.missing(side, time_ms)
            else:
                x = (hand.box[0] + hand.box[2]) / 2
                y = (hand.box[1] + hand.box[3]) / 2
                motion_events = self.motion.update(side, y, time_ms, x)

            for kind, active in motion_events:
                if kind == "tap":
                    events.append(
                        InputEvent("tap", lane, audio_ms=event_ms, source=self.name)
                    )
                else:
                    self.held[lane] = active
                    events.append(
                        InputEvent("hold", lane, active=active, audio_ms=event_ms, source=self.name)
                    )

        if os.environ.get("GESTURE_DEBUG") == "1":
            print(
                f"[gesture] t={time_ms:.0f} "
                f"vL={self.motion.state['left'].velocity:.2f} "
                f"vR={self.motion.state['right'].velocity:.2f} "
                f"events={[(event.kind, event.lane, event.active) for event in events]}",
                flush=True,
            )

        return InputResult(events=tuple(events), visual=self.last_vision)

    def reset(self) -> None:
        for part in (self.detector, self.tracker, self.motion):
            if part is not None:
                part.reset()
        self.held = {"up": False, "down": False}
        self.frame_index = 0
        self.trails = {side: [] for side in SIDES}
        self.last_vision = None
        self.last_frame_ms = None

    def release_all(self) -> list[InputEvent]:
        events = [
            InputEvent("hold", lane, active=False, source=self.name)
            for lane, active in self.held.items()
            if active
        ]
        self.held = {"up": False, "down": False}
        if self.motion is not None:
            self.motion.reset()
        return events
