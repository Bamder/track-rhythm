from app.game.input.gesture.motion import MotionConfig, MotionDetector


def make_detector(**overrides):
    config = dict(
        down_enter=0.5,
        tap_refractory_ms=200,
        release_ms=80,
        hold_release_travel=0.02,
        release_velocity=0.05,
        up_release=0.5,
        velocity_smoothing=1.0,
        max_gap_ms=250,
    )
    config.update(overrides)
    return MotionDetector(MotionConfig(**config))


def test_quick_flick_taps_then_releases_the_hold():
    detector = make_detector()

    assert detector.update("left", 0.40, 0) == []
    assert detector.update("left", 0.45, 50) == [
        ("tap", False),
        ("hold", True),
    ]
    # Slow return: the release timer starts, but the fast upward flick ends it.
    assert detector.update("left", 0.43, 100) == []
    assert ("hold", False) in detector.update("left", 0.40, 150)


def test_hand_kept_low_holds_until_lifted():
    detector = make_detector()

    detector.update("left", 0.40, 0)
    assert ("hold", True) in detector.update("left", 0.45, 50)

    # The hand stays clearly below the start height: the hold must survive.
    assert detector.update("left", 0.55, 100) == []
    assert detector.update("left", 0.55, 200) == []
    assert detector.update("left", 0.54, 300) == []
    assert detector.update("left", 0.53, 400) == []

    # A fast upward lift releases it immediately.
    assert ("hold", False) in detector.update("left", 0.45, 500)


def test_sideways_motion_does_not_keep_a_hold_alive():
    detector = make_detector()

    detector.update("left", 0.40, 0, x=0.5)
    assert ("hold", True) in detector.update("left", 0.45, 50, x=0.5)

    # Back at the start height, then only sideways movement: no hold.
    detector.update("left", 0.45, 100, x=0.5)
    assert detector.update("left", 0.45, 150, x=0.9) == []
    assert ("hold", False) in detector.update("left", 0.45, 200, x=1.0)


def test_missing_hand_releases_hold():
    detector = make_detector()

    detector.update("right", 0.40, 0)
    assert ("hold", True) in detector.update("right", 0.45, 50)
    assert detector.update("right", 0.45, 100) == []
    assert ("hold", False) in detector.missing("right", 180)


def test_repeated_taps_rearm():
    detector = make_detector()

    detector.update("left", 0.40, 0)
    assert ("tap", False) in detector.update("left", 0.45, 50)
    assert ("hold", False) in detector.update("left", 0.40, 100)

    # A new downward flick after the refractory period must tap again.
    detector.update("left", 0.35, 220)
    assert ("tap", False) in detector.update("left", 0.45, 260)


def test_up_flick_below_start_height_releases_and_rearms():
    detector = make_detector()

    detector.update("left", 0.50, 0)
    assert ("hold", True) in detector.update("left", 0.55, 50)
    assert detector.update("left", 0.60, 100) == []

    # Fast upward flick while still below the original 0.55 start height.
    assert ("hold", False) in detector.update("left", 0.565, 130)

    # The hand never returns to 0.50; a new downward flick still taps.
    detector.update("left", 0.56, 180)
    assert ("tap", False) in detector.update("left", 0.61, 250)


def test_slow_upward_drift_below_start_keeps_the_hold():
    detector = make_detector()

    detector.update("left", 0.50, 0)
    assert ("hold", True) in detector.update("left", 0.55, 50)
    assert detector.update("left", 0.60, 100) == []

    # Slow drift upward, still below the start height: stay held.
    assert detector.update("left", 0.59, 150) == []
    assert detector.update("left", 0.585, 200) == []
    assert ("hold", False) in detector.update("left", 0.55, 230)


def test_velocity_smoothing_matches_across_frame_rates():
    def velocity_after_100ms(fps):
        detector = MotionDetector(MotionConfig(
            down_enter=10.0,
            velocity_smoothing=0.5,
        ))
        step_ms = 1000.0 / fps
        y = 0.5
        time_ms = 0.0
        detector.update("left", y, time_ms)
        for _ in range(round(100 / step_ms)):
            time_ms += step_ms
            y += 3.0 * step_ms / 1000.0
            detector.update("left", y, time_ms)
        return detector.state["left"].velocity

    at_30 = velocity_after_100ms(30)
    at_60 = velocity_after_100ms(60)
    assert abs(at_60 - at_30) < 1e-3
