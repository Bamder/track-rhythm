import base64
import io

from PIL import Image

from app.game.input.gesture import GestureSource
from app.game.input.gesture.motion import MotionConfig, MotionDetector
from app.game.input.gesture.tracking import HandTracker, TrackerConfig, TrackedHand
from dl_model.model.structure.hand_detector import RawHand


class FakeDetector:

    def __init__(self, hands=None):
        self.hands = hands or []

    def detect(self, image):
        return list(self.hands)

    def reset(self):
        pass


class FakeTracker:

    def __init__(self, tracked):
        self.tracked = tracked

    def update(self, detections, dt_ms=None):
        return list(self.tracked)

    def reset(self):
        pass


class FakeMotion:

    def __init__(self, tap=False):
        self.tap = tap

    def update(self, side, y, time_ms, x=None):
        return [("tap", False)] if self.tap else []

    def missing(self, side, time_ms):
        return []

    def reset(self):
        pass


def image_data():
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (120, 120, 120)).save(buffer, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def test_vision_tracks_only_surviving_boxes():
    source = GestureSource()
    source.detector = FakeDetector()
    source.tracker = FakeTracker([
        TrackedHand("left", (0.1, 0.2, 0.3, 0.4), True, 1),
    ])
    source.motion = FakeMotion()

    result = source.handle({"image": image_data(), "audio_ms": 100, "time_ms": 100})
    vision = result.visual
    assert vision is not None
    assert len(vision["hands"]) == 1
    assert vision["trails"]["left"] == [(0.2, 0.3)]

    result = source.handle({"image": image_data(), "audio_ms": 200, "time_ms": 200})
    assert result.visual["trails"]["left"] == [(0.2, 0.3), (0.2, 0.3)]

    source.tracker.tracked = []
    result = source.handle({"image": image_data(), "audio_ms": 300, "time_ms": 300})
    assert result.visual["trails"]["left"] == []


def test_tap_uses_audio_clock_not_frame_time():
    source = GestureSource()
    source.detector = FakeDetector()
    source.tracker = FakeTracker([
        TrackedHand("right", (0.6, 0.2, 0.8, 0.4), True, 1),
    ])
    source.motion = FakeMotion(tap=True)

    result = source.handle({"image": image_data(), "audio_ms": 1234, "time_ms": 9999})

    assert len(result.events) == 1
    assert result.events[0].kind == "tap"
    assert result.events[0].audio_ms == 1234


class SequenceDetector:
    def __init__(self, hands):
        self.hands = hands
        self.index = 0

    def detect(self, image):
        hand = self.hands[min(self.index, len(self.hands) - 1)]
        self.index += 1
        return [hand]

    def reset(self):
        pass


def test_quick_flick_emits_one_tap_then_releases_its_hold():
    centers = [0.40]
    for _ in range(8):
        centers.append(centers[-1] + 0.9 / 60)
    for _ in range(8):
        centers.append(centers[-1] - 0.9 / 60)
    centers += [0.40] * 12
    hands = [
        RawHand("left", (0.4, y - 0.1, 0.6, y + 0.1), 0.9, 0.9)
        for y in centers
    ]

    source = GestureSource()
    source.detector = SequenceDetector(hands)
    source.tracker = HandTracker(TrackerConfig(activation=1, hold_frames=1, smoothing=1.0))
    source.motion = MotionDetector(MotionConfig(
        down_enter=0.5,
        tap_refractory_ms=200,
        release_ms=80,
        hold_release_travel=0.02,
        release_velocity=0.05,
        velocity_smoothing=1.0,
    ))

    events = []
    for index in range(len(centers)):
        time_ms = index * (1000.0 / 60.0)
        result = source.handle({
            "image": image_data(),
            "time_ms": time_ms,
            "audio_ms": time_ms,
        })
        events.extend((event.kind, event.active, event.lane) for event in result.events)

    assert events == [
        ("tap", False, "up"),
        ("hold", True, "up"),
        ("hold", False, "up"),
    ]
