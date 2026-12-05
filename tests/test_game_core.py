from __future__ import annotations

import unittest
from pathlib import Path

from app.game.domain.chart import ChartError, build_chart, load_chart
from app.game.domain.constants import TICK_MS
from app.game.domain.judge import Judge
from app.game.domain.music import MusicError, build_music_score, load_music_score
from app.game.domain.score import Score
from app.game.input.base import InputResult, InputSource
from app.game.input.gesture import GestureSource
from app.game.input.keyboard import KeyboardSource
from app.game.input.registry import available_modes, create_input_source
from app.game.model import GameModel
from app.game.presenter import GamePresenter
from app.game.session import GameSession
from app.game.view import GameView

ROOT = Path(__file__).resolve().parents[1]
TRACKS = ROOT / "tracks"


def chart_with(notes: list[dict], duration_ms: int = 12000):
    return build_chart({
        "duration_ms": duration_ms,
        "timing": {
            "mode": "grid",
            "bpm": 120,
            "beats_per_bar": 4,
            "tick_hz": 20,
            "intro_ms": 0,
        },
        "notes": notes,
    })


class JudgeTests(unittest.TestCase):
    def test_ep_and_single_consumption(self):
        chart = chart_with([{"id": 1, "beat": 4, "lane": "down", "type": "tap"}])
        events = []
        judge = Judge(chart, on_event=events.append)

        self.assertIs(judge.tap("down", chart.tick_to_ms(40)), chart.notes[0])
        self.assertEqual(chart.notes[0].grade, "EP")
        self.assertIsNone(judge.tap("down", chart.tick_to_ms(40)))
        self.assertEqual(len(events), 1)

    def test_simultaneous_double_press(self):
        chart = chart_with([
            {"id": 1, "beat": 4, "lane": "up", "type": "tap"},
            {"id": 2, "beat": 4, "lane": "down", "type": "tap"},
        ])
        judge = Judge(chart)
        tick_ms = chart.tick_to_ms(40)

        self.assertIsNotNone(judge.tap("up", tick_ms))
        self.assertIsNotNone(judge.tap("down", tick_ms))
        self.assertEqual([note.grade for note in chart.notes], ["EP", "EP"])

    def test_perfect_great_and_outside(self):
        for offset, expected in [
            (1, "Perfect"),
            (2, "Great"),
        ]:
            chart = chart_with([{"id": 1, "beat": 4, "lane": "up", "type": "tap"}])
            judge = Judge(chart)
            judge.tap("up", chart.tick_to_ms(40) + offset * TICK_MS)
            self.assertEqual(chart.notes[0].grade, expected)

        chart = chart_with([{"id": 1, "beat": 4, "lane": "up", "type": "tap"}])
        judge = Judge(chart)
        judge.tap("up", chart.tick_to_ms(40) + 3 * TICK_MS)
        self.assertEqual(chart.notes[0].state, "pending")

    def test_miss_finalize(self):
        chart = chart_with([{"id": 1, "beat": 4, "lane": "down", "type": "tap"}])
        events = []
        judge = Judge(chart, on_event=events.append)

        judge.update(43)
        self.assertEqual(chart.notes[0].state, "pending")
        judge.update(44)
        self.assertEqual(chart.notes[0].state, "done")
        self.assertEqual(chart.notes[0].grade, "Miss")
        self.assertEqual(events[-1].kind, "miss")

    def test_hold_complete(self):
        chart = chart_with([
            {"id": 1, "beat": 6, "lane": "down", "type": "hold", "end_beat": 8},
        ])
        note = chart.notes[0]
        events = []
        judge = Judge(chart, on_event=events.append)

        judge.tap("down", chart.tick_to_ms(note.tick))
        self.assertEqual(note.state, "holding")
        self.assertEqual(note.head_grade, "EP")

        judge.set_held("down", True)
        end_tick = note.end_tick
        assert end_tick is not None
        for tick in range(note.tick, end_tick + 1):
            judge.update(tick)

        self.assertEqual(note.state, "done")
        self.assertEqual(note.tail_grade, "Complete")
        self.assertEqual(events[-1].grade, "Complete")

    def test_hold_with_other_lane_taps(self):
        chart = chart_with([
            {"id": 1, "beat": 6, "lane": "down", "type": "hold", "end_beat": 8},
            {"id": 2, "beat": 7, "lane": "up", "type": "tap"},
        ])
        hold = chart.notes[0]
        tap = chart.notes[1]
        judge = Judge(chart)

        judge.set_held("down", True)
        judge.tap("down", chart.tick_to_ms(hold.tick))
        judge.tap("up", chart.tick_to_ms(tap.tick))
        self.assertEqual(tap.state, "done")
        self.assertEqual(tap.grade, "EP")

        end_tick = hold.end_tick
        assert end_tick is not None
        for tick in range(hold.tick, end_tick + 1):
            judge.update(tick)
        self.assertEqual(hold.state, "done")
        self.assertEqual(hold.tail_grade, "Complete")

    def test_double_hold_complete(self):
        chart = chart_with([
            {"id": 1, "beat": 6, "lane": "down", "type": "hold", "end_beat": 8},
            {"id": 2, "beat": 6, "lane": "up", "type": "hold", "end_beat": 8},
        ])
        judge = Judge(chart)
        start_ms = chart.tick_to_ms(chart.notes[0].tick)

        judge.tap("down", start_ms)
        judge.tap("up", start_ms)
        judge.set_held("down", True)
        judge.set_held("up", True)

        end_tick = chart.notes[0].end_tick
        assert end_tick is not None
        for tick in range(chart.notes[0].tick, end_tick + 1):
            judge.update(tick)

        self.assertEqual([note.tail_grade for note in chart.notes], ["Complete", "Complete"])

    def test_hold_autostarts_when_lane_held(self):
        chart = chart_with([
            {"id": 1, "beat": 6, "lane": "down", "type": "hold", "end_beat": 8},
        ])
        note = chart.notes[0]
        events = []
        judge = Judge(chart, on_event=events.append)

        judge.set_held("down", True)
        for tick in range(note.tick - 2, note.tick):
            judge.update(tick)
        self.assertEqual(note.state, "pending")

        judge.update(note.tick)
        self.assertEqual(note.state, "holding")
        self.assertEqual(note.head_grade, "EP")
        self.assertEqual(events[-1].kind, "head")

        end_tick = note.end_tick
        assert end_tick is not None
        for tick in range(note.tick, end_tick + 1):
            judge.update(tick)
        self.assertEqual(note.state, "done")
        self.assertEqual(note.tail_grade, "Complete")

    def test_hold_broken(self):
        chart = chart_with([
            {"id": 1, "beat": 6, "lane": "down", "type": "hold", "end_beat": 8},
        ])
        note = chart.notes[0]
        judge = Judge(chart)

        judge.tap("down", chart.tick_to_ms(note.tick))
        judge.set_held("down", False)
        for tick in range(note.tick, note.tick + 7):
            judge.update(tick)

        self.assertEqual(note.state, "done")
        self.assertTrue(note.broken)
        self.assertEqual(note.tail_grade, "Broken")


class ChartTests(unittest.TestCase):
    def test_anchored_mapping(self):
        chart = build_chart({
            "duration_ms": 9000,
            "timing": {
                "mode": "anchored",
                "bpm": 120,
                "beats_per_bar": 4,
                "tick_hz": 20,
                "anchors": [
                    {"bar": 0, "audio_ms": 0},
                    {"bar": 1, "audio_ms": 2100},
                    {"bar": 2, "audio_ms": 4050},
                ],
            },
            "notes": [{"id": 1, "beat": 4, "lane": "down", "type": "tap"}],
        })

        self.assertEqual(chart.ticks_per_bar, 40)
        self.assertEqual(chart.tick_to_ms(40), 2100)
        self.assertAlmostEqual(chart.ms_to_tick(2100), 40)
        self.assertEqual(chart.notes[0].time_ms, 2100)

    def test_min_spacing(self):
        with self.assertRaises(ChartError):
            chart_with([
                {"id": 1, "beat": 4, "lane": "down", "type": "tap"},
                {"id": 2, "beat": 4.2, "lane": "down", "type": "tap"},
            ])

    def test_hold_overlap(self):
        with self.assertRaises(ChartError):
            chart_with([
                {"id": 1, "beat": 6, "lane": "down", "type": "hold", "end_beat": 8},
                {"id": 2, "beat": 7, "lane": "down", "type": "tap"},
            ])

    def test_cross_lane_tap_inside_hold_allowed(self):
        chart = chart_with([
            {"id": 1, "beat": 6, "lane": "down", "type": "hold", "end_beat": 8},
            {"id": 2, "beat": 7, "lane": "up", "type": "tap"},
        ])
        self.assertEqual(len(chart.notes), 2)
        self.assertEqual({note.lane for note in chart.notes}, {"up", "down"})

    def test_double_hold_allowed(self):
        chart = chart_with([
            {"id": 1, "beat": 4, "lane": "down", "type": "hold", "end_beat": 8},
            {"id": 2, "beat": 4, "lane": "up", "type": "hold", "end_beat": 8},
        ])
        self.assertEqual(len(chart.notes), 2)
        self.assertEqual({note.lane for note in chart.notes}, {"up", "down"})

    def test_same_lane_hold_overlap_rejected(self):
        with self.assertRaises(ChartError):
            chart_with([
                {"id": 1, "beat": 4, "lane": "down", "type": "hold", "end_beat": 8},
                {"id": 2, "beat": 6, "lane": "down", "type": "hold", "end_beat": 10},
            ])

    def test_canon_charts(self):
        for filename, title, note_count, hold_count in [
            ("canon-in-c.json", "Canon in C", 127, 2),
            ("canon-in-d.json", "Canon in D", 134, 3),
        ]:
            with self.subTest(filename=filename):
                chart = load_chart(TRACKS / "charts" / filename)
                self.assertEqual(chart.title, title)
                self.assertEqual(chart.bpm, 100)
                self.assertEqual(chart.duration_ms, 60000)
                self.assertEqual(len(chart.notes), note_count)
                self.assertEqual(sum(1 for note in chart.notes if note.type == "hold"), hold_count)
                self.assertEqual(chart.notes[-1].type, "hold")
                self.assertEqual(chart.notes[-1].tick, 1128)

                # The opening should contain a real two-lane double press.
                first_tick = chart.notes[0].tick
                opening = [note for note in chart.notes if note.tick == first_tick]
                self.assertEqual({note.lane for note in opening}, {"up", "down"})

                assert chart.music is not None
                self.assertIsNotNone(chart.music_file)
                self.assertTrue(chart.music.parts)
                display = chart.to_display()
                self.assertIn("music", display)
                self.assertNotIn("music_file", display)
                self.assertTrue(display["music"]["parts"])
                self.assertEqual(chart.warnings, [])

    def test_campanella_chart(self):
        chart = load_chart(TRACKS / "charts" / "la-campanella.json")
        self.assertEqual(chart.title, "La Campanella (G# minor)")
        self.assertEqual(chart.bpm, 120)
        self.assertEqual(chart.duration_ms, 92000)
        self.assertEqual(len(chart.notes), 246)
        self.assertEqual(chart.notes[0].tick, 40)  # 2 seconds, after the slow bell

        # Slower bell hits are doubles.
        for beat in (4, 5, 6, 7):
            tick = round(beat * 10)
            self.assertEqual(
                {note.lane for note in chart.notes if note.tick == tick},
                {"up", "down"},
            )

        # The whole fast/fastest bell section is one two-lane Hold.
        intro_holds = [
            note for note in chart.notes
            if note.type == "hold" and note.tick == 80
        ]
        self.assertEqual(
            {(note.lane, note.end_tick) for note in intro_holds},
            {("up", 155), ("down", 155)},
        )
        self.assertFalse([
            note for note in chart.notes
            if note.type == "tap" and 80 <= note.tick <= 155
        ])

        # The first theme note is a single tap right after the Hold.
        self.assertEqual(
            len({note.lane for note in chart.notes if note.tick == 160}),
            1,
        )

        self.assertEqual(sum(1 for note in chart.notes if note.type == "hold"), 5)
        self.assertEqual(chart.notes[-1].type, "hold")
        self.assertEqual(chart.notes[-1].tick, 1800)

        # The middle rest section has Holds and two aligned taps.
        rests = [note for note in chart.notes if note.type == "hold"]
        self.assertEqual(
            [(note.tick, note.end_tick) for note in rests],
            [(80, 155), (80, 155), (980, 1010), (1060, 1080), (1800, 1840)],
        )
        between = [note for note in chart.notes if 1010 < note.tick < 1060]
        self.assertTrue(between)
        self.assertTrue(all(note.type == "tap" for note in between))

        assert chart.music is not None
        self.assertIsNotNone(chart.music_file)
        self.assertEqual(len(chart.music.parts), 10)
        self.assertEqual(chart.music.parts[0].notes[0][2], "G#2")
        self.assertEqual(chart.music.parts[2].notes[0][2], "B5")
        self.assertIn("D#7", {event[2] for event in chart.music.parts[2].notes})
        display = chart.to_display()
        self.assertIn("music", display)
        self.assertNotIn("music_file", display)
        self.assertEqual(display["music"]["parts"][0]["notes"][0][2], "G#2")
        self.assertEqual(chart.warnings, [])

    def test_rush_eb_chart(self):
        chart = load_chart(TRACKS / "charts" / "rush-eb.json")
        self.assertEqual(chart.title, "RUSH E♭ (Tribute)")
        self.assertEqual(chart.bpm, 120)
        self.assertEqual(chart.duration_ms, 72000)
        self.assertEqual(len(chart.notes), 294)
        self.assertEqual(chart.notes[0].tick, 80)  # beat 8
        self.assertEqual(chart.notes[-1].tick, 1400)

        holds = [note for note in chart.notes if note.type == "hold"]
        self.assertEqual(
            [(note.tick, note.end_tick, note.lane) for note in holds],
            [
                (560, 590, "down"),
                (600, 620, "up"),
                (1400, 1440, "down"),
                (1400, 1440, "up"),
            ],
        )

        # The density escalates from single taps to double accents.
        self.assertEqual(
            {note.lane for note in chart.notes if note.tick == 80},
            {"up"},
        )
        self.assertEqual(
            {note.lane for note in chart.notes if note.tick == 320},
            {"up", "down"},
        )
        self.assertEqual(
            {note.lane for note in chart.notes if note.tick == 1120},
            {"up", "down"},
        )

        assert chart.music is not None
        self.assertEqual(len(chart.music.parts), 6)
        self.assertEqual(chart.music.parts[0].notes[0][2], "D#2")
        self.assertEqual(chart.music.parts[2].notes[0][2], "D#5")
        self.assertEqual(chart.warnings, [])

    def test_updraft_chart(self):
        chart = load_chart(TRACKS / "charts" / "updraft.json")
        self.assertEqual(chart.title, "Updraft")
        self.assertEqual(chart.bpm, 120)
        self.assertEqual(chart.duration_ms, 66000)
        self.assertEqual(len(chart.notes), 191)
        self.assertEqual(chart.notes[0].tick, 80)  # beat 8
        self.assertEqual(chart.notes[-1].tick, 1240)

        holds = [note for note in chart.notes if note.type == "hold"]
        self.assertEqual(len(holds), 17)
        hold_keys = {(note.tick, note.end_tick, note.lane) for note in holds}
        self.assertIn((245, 270, "down"), hold_keys)  # first dense cycle
        self.assertIn((400, 420, "down"), hold_keys)  # wave 1 release
        self.assertIn((760, 780, "down"), hold_keys)  # wave 2 release
        self.assertIn((1120, 1140, "down"), hold_keys)  # wave 3 release
        self.assertIn((1240, 1280, "down"), hold_keys)  # coda Hold
        self.assertIn((1240, 1280, "up"), hold_keys)

        # Three density waves get denser; the coda is sparse again.
        wave_counts = [
            sum(1 for note in chart.notes if start * 10 <= note.tick < end * 10)
            for start, end in [(8, 44), (44, 80), (80, 116), (116, 132)]
        ]
        self.assertEqual(wave_counts, [59, 63, 63, 6])

        # Dense cycle: double -> Hold on one lane + taps on the other -> double.
        dense = [
            note for note in chart.notes
            if 240 <= note.tick <= 280
        ]
        self.assertEqual(
            {note.lane for note in dense if note.tick == 240},
            {"up", "down"},
        )
        self.assertEqual(
            [(note.tick, note.end_tick, note.lane) for note in dense if note.type == "hold"],
            [(245, 270, "down")],
        )
        taps = [
            note for note in dense
            if note.type == "tap" and 245 <= note.tick <= 270
        ]
        self.assertEqual([note.tick for note in taps], [245, 250, 255, 260, 265, 270])
        self.assertEqual({note.lane for note in taps}, {"up"})
        self.assertEqual(taps[-1].tick, 270)  # last tap lands on the Hold release
        self.assertEqual(
            {note.lane for note in dense if note.tick == 280},
            {"up", "down"},
        )

        assert chart.music is not None
        self.assertEqual(len(chart.music.parts), 3)
        self.assertEqual(chart.music.parts[0].notes[0][2], "A2")
        melody = chart.music.parts[1].notes
        for beat, note_name in [(44, "A3"), (80, "A4"), (116, "A5")]:
            first = next(event for event in melody if abs(event[0] - beat) < 1e-9)
            self.assertEqual(first[2], note_name)
        self.assertEqual(chart.warnings, [])

    def test_music_reference_validation(self):
        base = {
            "duration_ms": 8000,
            "timing": {
                "mode": "grid",
                "bpm": 120,
                "beats_per_bar": 4,
                "tick_hz": 20,
                "intro_ms": 0,
            },
            "notes": [{"id": 1, "beat": 4, "lane": "up", "type": "tap"}],
        }

        chart = build_chart({**base, "music_file": "music/x.json"})
        self.assertEqual(chart.music_file, "music/x.json")
        self.assertIsNone(chart.music)
        display = chart.to_display()
        self.assertIn("music_file", display)
        self.assertNotIn("music", display)

        loaded = build_chart(
            {**base, "music_file": "music/canon-in-c.json"},
            music_loader=lambda name: load_music_score(TRACKS / name),
        )
        assert loaded.music is not None
        self.assertEqual(loaded.music.bpm, 100)
        self.assertEqual(len(loaded.music.parts), 4)
        display = loaded.to_display()
        self.assertIn("music", display)
        self.assertNotIn("music_file", display)

        with self.assertRaises(ChartError):
            build_chart({**base, "music_file": "music/x.json", "music": {"parts": []}})
        with self.assertRaises(ChartError):
            build_chart({**base, "music_file": "../x.json"})
        with self.assertRaises(ChartError):
            build_chart({**base, "music_file": "https://example.com/x.json"})

        with self.assertRaises(MusicError):
            build_music_score({"bpm": 120, "parts": []})
        with self.assertRaises(MusicError):
            build_music_score({
                "bpm": 120,
                "parts": [{"timbre": "bell", "gain": 0.2, "notes": [[0, 0.5, "H4"]]}],
            })

    def test_external_music_files(self):
        for path in sorted((TRACKS / "charts").glob("*.json")):
            chart = load_chart(path)
            if chart.music_file is None:
                continue

            with self.subTest(chart=path.name):
                music_path = TRACKS / chart.music_file
                self.assertTrue(music_path.is_file(), f"missing {music_path}")
                assert chart.music is not None
                self.assertGreater(chart.music.bpm, 0)
                self.assertTrue(chart.music.parts)
                for part in chart.music.parts:
                    self.assertIn(part.timbre, {"bass", "pluck", "bell", "pad", "piano"})
                    self.assertTrue(part.notes)

    def test_all_committed_charts(self):
        for path in sorted((TRACKS / "charts").glob("*.json")):
            with self.subTest(path=path.name):
                chart = load_chart(path)
                self.assertTrue(chart.notes)
                self.assertEqual(chart.warnings, [])


class ScoreTests(unittest.TestCase):
    def test_score_and_accuracy(self):
        score = Score()
        score.on_judge("tap", "EP")
        self.assertEqual(score.score, 100)
        self.assertEqual(score.combo, 1)
        self.assertEqual(score.accuracy, 100)

        score.on_judge("tap", "Miss")
        self.assertEqual(score.combo, 0)
        self.assertEqual(score.score, 100)
        self.assertEqual(score.accuracy, 50)


class InputAndSessionTests(unittest.TestCase):
    def test_keyboard_source(self):
        source = KeyboardSource()

        result = source.handle({
            "type": "key",
            "code": "KeyF",
            "down": True,
            "audioMs": 1000,
        })
        self.assertEqual([event.kind for event in result.events], ["tap", "hold"])
        self.assertEqual(result.events[0].lane, "up")
        self.assertIsNone(result.visual)

        self.assertEqual(source.handle({
            "type": "key",
            "code": "KeyF",
            "down": True,
            "audioMs": 1001,
        }).events, ())

        result = source.handle({
            "type": "key",
            "code": "KeyF",
            "down": False,
            "audioMs": 1100,
        })
        self.assertEqual(result.events[0].kind, "hold")
        self.assertFalse(result.events[0].active)

    def test_input_registry(self):
        keyboard = create_input_source("keyboard")
        self.assertIsInstance(keyboard, InputSource)
        self.assertEqual(keyboard.name, "keyboard")
        self.assertFalse(keyboard.capabilities.camera)
        self.assertFalse(keyboard.capabilities.visual)

        gesture = create_input_source("gesture")
        self.assertIsInstance(gesture, GestureSource)
        self.assertEqual(gesture.name, "gesture")
        self.assertTrue(gesture.capabilities.camera)
        self.assertTrue(gesture.capabilities.visual)

        self.assertEqual(available_modes(), ["gesture", "keyboard"])

        with self.assertRaises(ValueError):
            create_input_source("replay")

    def test_input_sources_share_one_isomorphic_contract(self):
        for mode in available_modes():
            source = create_input_source(mode)
            result = source.handle({})

            self.assertIsInstance(source, InputSource)
            self.assertIsInstance(result, InputResult)
            self.assertEqual(result.events, ())
            self.assertIsNone(result.visual)
            self.assertEqual(source.release_all(), [])
            source.reset()

    def test_gesture_source_placeholder(self):
        source = GestureSource()

        result = source.handle({
            "type": "gesture",
            "lane": "up",
            "active": True,
            "audioMs": 0,
        })
        self.assertEqual(result.events, ())
        self.assertIsNone(result.visual)
        self.assertEqual(source.release_all(), [])
        source.reset()  # must not raise

    def test_presenter_gesture_placeholder(self):
        chart = chart_with([
            {"id": 1, "beat": 4, "lane": "down", "type": "tap"},
        ], duration_ms=8000)
        presenter = GamePresenter(chart, GestureSource())

        init = presenter.init_payload()
        self.assertEqual(init["mode"], "gesture")
        self.assertEqual(init["input"]["name"], "gesture")
        self.assertTrue(init["input"]["camera"])
        self.assertTrue(init["input"]["visual"])

        presenter.start(0)
        snapshot = presenter.sync(1900)
        assert snapshot is not None

        self.assertEqual(snapshot["score"], 0)
        self.assertEqual(snapshot["combo"], 0)
        self.assertFalse(snapshot["finished"])

    def test_keyboard_release_all(self):
        source = create_input_source("keyboard")
        source.handle({"type": "key", "code": "KeyF", "down": True, "audioMs": 0})

        events = source.release_all()
        self.assertEqual(
            [(event.kind, event.lane, event.active) for event in events],
            [("hold", "up", False)],
        )
        self.assertEqual(source.release_all(), [])

    def test_model_flow(self):
        chart = chart_with([
            {"id": 1, "beat": 4, "lane": "down", "type": "tap"},
        ], duration_ms=8000)
        model = GameModel(chart)
        view = GameView()

        model.start(0)
        model.advance_to_audio_ms(1900)
        model.tap("down", 2000)
        model.advance_to_audio_ms(2050)

        snapshot = view.render(model)
        self.assertEqual(snapshot["score"], 100)
        self.assertEqual(snapshot["combo"], 1)
        self.assertEqual(snapshot["notes"][0]["grade"], "EP")
        self.assertEqual(snapshot["events"][0]["kind"], "tap")

        model.advance_to_audio_ms(8100)
        self.assertTrue(view.render(model)["finished"])

    def test_presenter_keyboard_flow(self):
        chart = chart_with([
            {"id": 1, "beat": 4, "lane": "down", "type": "tap"},
        ], duration_ms=8000)
        presenter = GamePresenter(chart, KeyboardSource())

        init = presenter.init_payload()
        self.assertEqual(init["type"], "init")
        self.assertEqual(init["mode"], "keyboard")
        self.assertEqual(init["input"]["name"], "keyboard")
        self.assertFalse(init["input"]["camera"])
        self.assertFalse(init["input"]["visual"])

        presenter.start(0)
        presenter.sync(1900)
        snapshot = presenter.process_input({
            "type": "key",
            "code": "KeyJ",
            "down": True,
            "audioMs": 2000,
        })

        assert snapshot is not None
        self.assertEqual(snapshot["score"], 100)
        self.assertEqual(snapshot["combo"], 1)
        self.assertEqual(snapshot["notes"][0]["grade"], "EP")

    def test_presenter_restart_resets_run(self):
        chart = chart_with([
            {"id": 1, "beat": 4, "lane": "down", "type": "tap"},
        ], duration_ms=8000)
        presenter = GamePresenter(chart, KeyboardSource())

        presenter.start(0)
        presenter.sync(1900)
        presenter.process_input({
            "type": "key",
            "code": "KeyJ",
            "down": True,
            "audioMs": 2000,
        })

        snapshot = presenter.restart(0)
        assert snapshot is not None
        self.assertEqual(snapshot["score"], 0)
        self.assertEqual(snapshot["combo"], 0)
        self.assertEqual(snapshot["accuracy"], 100)
        self.assertFalse(snapshot["finished"])
        self.assertFalse(snapshot["paused"])
        self.assertEqual(snapshot["notes"][0]["state"], "pending")
        self.assertIsNone(snapshot["notes"][0]["grade"])

        # The chart can be played again from the beginning.
        presenter.sync(1900)
        snapshot = presenter.process_input({
            "type": "key",
            "code": "KeyJ",
            "down": True,
            "audioMs": 2000,
        })
        assert snapshot is not None
        self.assertEqual(snapshot["score"], 100)
        self.assertEqual(snapshot["notes"][0]["grade"], "EP")

    def test_session_dispatches_actions_and_reloads(self):
        session = GameSession(TRACKS / "charts" / "canon-in-c.json", KeyboardSource())

        self.assertEqual(session.init_payload()["type"], "init")

        snapshot = session.handle_message({"type": "start", "audioMs": 0})
        assert snapshot is not None
        self.assertEqual(snapshot["type"], "snapshot")
        self.assertFalse(snapshot["paused"])

        paused = session.handle_message({"type": "pause"})
        assert paused is not None
        self.assertTrue(paused["paused"])

        reloaded = session.handle_message({
            "type": "load",
            "chart": "charts/canon-in-c.json",
        })
        assert reloaded is not None
        self.assertEqual(reloaded["type"], "init")
        self.assertEqual(reloaded["mode"], "keyboard")

    def test_view_vision_accepts_plain_input_dicts(self):
        payload = GameView().vision(
            None,
            None,
            [{"kind": "tap", "lane": "up", "active": False}],
        )

        self.assertEqual(
            payload["inputs"],
            [{"kind": "tap", "lane": "up", "active": False}],
        )


if __name__ == "__main__":
    unittest.main()
