"""Vertical hand motion -> tap / hold events.

This is input semantics, not model output: it lives next to the gesture input
adapter so ``dl_model`` stays a pure model/data/training package.

Gesture model
-------------
* A downward flick starts a gesture: it emits a ``tap`` immediately, plus an
  optimistic ``hold`` activation (the same thing a keydown does in the keyboard
  mode).  The tap is what starts a Hold head or hits a Tap note.
* The hold stays active while the hand is kept below the gesture's starting
  height and is not making a fast upward movement.  A fast upward flick ends
  the hold immediately, even if the hand is still below the start height, so
  repeated taps do not have to return to the exact original position.  A quick
  flick's rebound therefore releases the hold and the gesture stays a tap.
* Lifting the hand slowly back to the start height also releases the hold.
  There is no need to keep waving the hand around for the whole Hold note,
  which is what made taps and holds blur together before.

Only the vertical position defines the hold; sideways movement does not keep a
hold alive.  That separation is deliberate: taps are quick vertical flicks,
holds are "move down and stay down".
"""

from __future__ import annotations

import math

from dataclasses import dataclass

from app.game.input.gesture.tracking import SIDES, smoothing_alpha


@dataclass
class MotionConfig:
    # Downward velocity (screen heights per second) that starts a gesture.
    down_enter: float = 0.30
    # Minimum time between two gesture starts on the same hand.
    tap_refractory_ms: float = 200.0
    # How long the hand must stay back at the start height before release.
    release_ms: float = 80.0
    # Hand must return to within this distance of the start height to release.
    # Small values require a fuller return (a small lift will not cut a hold);
    # large values release sooner (taps end faster, holds drop sooner).
    hold_release_travel: float = 0.02
    # Vertical velocity above which the hand still counts as descending, so a
    # hand parked right on the release line does not release.
    release_velocity: float = 0.05
    # Upward velocity (screen heights/second, positive magnitude) that ends a
    # hold immediately, even if the hand is still below the start height.  The
    # rebound of a tap releases the hold this way, so repeated taps do not have
    # to bring the hand back to the exact original height.
    up_release: float = 0.30
    # Blend factor at ``velocity_smoothing_ref_ms``; derived from dt so a faster
    # capture rate averages more frames instead of amplifying detector jitter.
    velocity_smoothing: float = 0.5
    velocity_smoothing_ref_ms: float = 1000.0 / 30.0
    max_gap_ms: float = 250.0


@dataclass
class _MotionState:
    last_x: float | None = None
    last_y: float | None = None
    last_time: float | None = None
    velocity: float = 0.0
    velocity_x: float = 0.0
    armed: bool = True
    gesture_y: float | None = None
    held: bool = False
    release_start: float | None = None
    last_tap: float = -1e9


class MotionDetector:
    """Turn vertical hand motion into tap / hold events."""

    def __init__(self, config: MotionConfig | None = None):
        self.config = config or MotionConfig()
        self.state = {side: _MotionState() for side in SIDES}

    def reset(self) -> None:
        for side in SIDES:
            self.state[side] = _MotionState()

    def update(
        self, side: str, y: float, time_ms: float, x: float | None = None
    ) -> list[tuple[str, bool]]:
        state = self.state[side]
        config = self.config

        if state.last_y is None or state.last_time is None:
            state.last_x = x
            state.last_y = y
            state.last_time = time_ms
            return []

        dt = (time_ms - state.last_time) / 1000.0
        if dt <= 0 or dt * 1000 > config.max_gap_ms:
            state.last_x = x
            state.last_y = y
            state.last_time = time_ms
            state.velocity = 0.0
            state.velocity_x = 0.0
            return []

        raw = (y - state.last_y) / dt
        raw_x = 0.0
        if x is not None and state.last_x is not None:
            raw_x = (x - state.last_x) / dt
        state.last_x = x
        state.last_y = y
        state.last_time = time_ms
        alpha = smoothing_alpha(
            config.velocity_smoothing,
            dt * 1000.0,
            config.velocity_smoothing_ref_ms,
        )
        state.velocity = alpha * raw + (1 - alpha) * state.velocity
        state.velocity_x = alpha * raw_x + (1 - alpha) * state.velocity_x
        velocity = state.velocity
        events: list[tuple[str, bool]] = []

        if (
            state.armed
            and not state.held
            and velocity >= config.down_enter
            and time_ms - state.last_tap >= config.tap_refractory_ms
        ):
            # Start the gesture with both events, exactly like a keydown: the
            # tap can hit a Tap note or start a Hold head, and the hold keeps
            # that head alive while the hand stays down.
            events.append(("tap", False))
            events.append(("hold", True))
            state.armed = False
            state.held = True
            state.gesture_y = y
            state.release_start = None
            state.last_tap = time_ms
            return events

        if state.held and state.gesture_y is not None:
            if velocity <= -config.up_release:
                # A deliberate upward flick ends the hold even if the hand is
                # still below the start height. This is what lets quick taps
                # chain without returning to the exact original position.
                events.append(("hold", False))
                state.held = False
                state.armed = True
                state.gesture_y = None
                state.release_start = None
            else:
                returned = y <= state.gesture_y + config.hold_release_travel
                descending = velocity > config.release_velocity
                if returned and not descending:
                    if state.release_start is None:
                        state.release_start = time_ms
                    elif time_ms - state.release_start >= config.release_ms:
                        events.append(("hold", False))
                        state.held = False
                        state.armed = True
                        state.gesture_y = None
                        state.release_start = None
                else:
                    state.release_start = None

        return events

    def missing(self, side: str, time_ms: float) -> list[tuple[str, bool]]:
        state = self.state[side]
        events: list[tuple[str, bool]] = []
        if state.held and (
            state.last_time is None or time_ms - state.last_time >= self.config.release_ms
        ):
            events.append(("hold", False))
            state.held = False
        if not state.held:
            state.armed = True
            state.gesture_y = None
        state.release_start = None
        state.last_x = None
        state.last_y = None
        state.last_time = None
        state.velocity = 0.0
        state.velocity_x = 0.0
        return events
