from app.game.input.gesture import GestureSource
from app.game.input.gesture.tracking import HandTracker, TrackerConfig, smoothing_alpha


def test_hold_requires_consecutive_frames():
    tracker = HandTracker(TrackerConfig(activation=2, max_missing=3, smoothing=1.0, hold_frames=3))
    box = (0.1, 0.1, 0.3, 0.4)

    assert tracker.update({"left": box}) == []
    first = tracker.update({"left": box})
    assert len(first) == 1 and first[0].active is False
    second = tracker.update({"left": box})
    assert second[0].active is False
    third = tracker.update({"left": box})
    assert third[0].active is True


def test_smoothing_alpha_is_frame_rate_independent():
    assert smoothing_alpha(1.0, 16.0, 1000 / 30) == 1.0
    assert smoothing_alpha(0.5, None, 1000 / 30) == 0.5
    assert abs(smoothing_alpha(0.5, 1000 / 30, 1000 / 30) - 0.5) < 1e-9


def test_tracker_smoothing_matches_across_frame_rates():
    def x_after_100ms(fps):
        tracker = HandTracker(TrackerConfig(
            activation=1, max_missing=3, smoothing=0.5, hold_frames=1,
        ))
        step_ms = 1000.0 / fps
        time_ms = 0.0
        # Prime the track, then move the box to the right at 1 unit / second.
        tracker.update({"left": (0.0, 0.1, 0.2, 0.4)}, dt_ms=None)
        for _ in range(round(100 / step_ms)):
            time_ms += step_ms
            x = time_ms / 1000.0
            tracker.update({"left": (x, 0.1, x + 0.2, 0.4)}, dt_ms=step_ms)
        return tracker.state["left"].box[0]

    assert abs(x_after_100ms(60) - x_after_100ms(30)) < 0.01


def test_gap_is_bridged_then_released():
    tracker = HandTracker(TrackerConfig(activation=1, max_missing=2, smoothing=1.0, hold_frames=1))
    box = (0.6, 0.1, 0.8, 0.4)

    assert tracker.update({"right": box})[0].active is True
    assert tracker.update({})[0].active is True
    assert tracker.update({})[0].active is True
    assert tracker.update({}) == []


def test_gesture_source_without_frame_is_noop():
    source = GestureSource()
    result = source.handle({})
    assert result.events == ()
    assert result.visual is None
    assert source.release_all() == []
