import unittest
from datetime import datetime
from unittest.mock import patch
from flask import Flask, session

from pocket_pi.web.state import DeskState, StaleGeneration


class WebSessionTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "unit-test"
        self.desk = DeskState(capacity=2)

    def test_new_character_invalidates_old_work_but_preserves_theme(self):
        invalid = []
        self.desk.on_invalidate(lambda *args: invalid.append(args))
        with self.app.test_request_context():
            sid = self.desk.session_id()
            first = self.desk.snapshot(sid)
            self.desk.change(sid, {"theme": "garden"})
            self.assertTrue(self.desk.apply(sid, first["generation"], activity="listen"))
            changed = self.desk.change(sid, {"character_id": "usagi"})
            self.assertEqual((changed["theme"], changed["activity"]), ("garden", "idle"))
            self.assertEqual(invalid, [(sid, first["generation"])])
            self.assertFalse(self.desk.when_current(sid, first["generation"], self.fail))
            self.assertEqual(sid, self.desk.session_id())

    def test_delayed_joystick_selection_cannot_replace_a_newer_choice(self):
        with self.app.test_request_context():
            sid = self.desk.session_id()
            generation = self.desk.snapshot(sid)["generation"]
            chosen = self.desk.change(sid, {"stage_character": "cat", "expected_generation": generation})
            with self.assertRaises(StaleGeneration):
                self.desk.change(sid, {"stage_character": "usagi", "expected_generation": generation})
            self.assertEqual(chosen, self.desk.snapshot(sid))

    def test_desk_characters_share_stage_and_preserve_chat_persona(self):
        with self.app.test_request_context():
            sid = self.desk.session_id()
            first = self.desk.change(sid, {"character_id": "usagi"})
            generation = first["generation"]
            for stage in ("robot", "astronaut", "sprout", "cat", "rabbit", "bear", "penguin"):
                state = self.desk.change(sid, {"stage_character": stage})
                self.assertEqual((state["stage_character"], state["character_id"]), (stage, "usagi"))
                self.assertEqual(state["generation"], generation + 1)
                self.assertFalse(self.desk.apply(sid, generation, activity="speak"))
                self.assertEqual(self.desk.change(sid, {"stage_character": stage}), state)
                generation = state["generation"]
            for changes in ({"stage_character": []}, {"character_id": "usagi", "stage_character": "chiikawa"}):
                with self.assertRaises(ValueError):
                    self.desk.change(sid, changes)
            self.assertEqual(self.desk.snapshot(sid), state)
            for changes, expected in (({"character_id": "usagi"}, "usagi"), ({"stage_character": "hachiware"}, "hachiware")):
                state = self.desk.change(sid, changes)
                self.assertEqual((state["stage_character"], state["character_id"]), (expected, expected))

    def test_all_characters_can_share_winter_scenes_without_resetting_session(self):
        with self.app.test_request_context():
            sid = self.desk.session_id()
            for theme in ("neutral", "evening", "morning", "evergreen", "tree", "christmas"):
                active = self.desk.snapshot(sid)
                changed = self.desk.change(sid, {"theme": theme})
                self.assertEqual(changed["generation"], active["generation"])
                for actor in ("usagi", "chiikawa", "hachiware", "robot", "cat"):
                    changed = self.desk.change(sid, {"stage_character": actor})
                    self.assertEqual((changed["theme"], changed["stage_character"]), (theme, actor))

    def test_automatic_background_uses_pi_clock_without_changing_character_generation(self):
        with self.app.test_request_context(), patch("pocket_pi.web.state.datetime") as clock:
            sid = self.desk.session_id()
            for hour, period in ((5, "evening"), (6, "morning"), (10, "morning"), (11, "day"),
                                 (17, "day"), (18, "evening"), (23, "evening"), (0, "evening")):
                clock.now.return_value = datetime(2026, 11, 29, hour)
                state = self.desk.snapshot(sid)
                self.assertEqual((state["theme"], state["local_period"], state["generation"]), ("auto", period, 1))
            self.desk.change(sid, {"theme": "garden"})
            clock.now.return_value = datetime(2026, 11, 30, 7)
            self.assertEqual(self.desk.snapshot(sid)["theme"], "garden")

    def test_eviction_close_and_stale_cookie(self):
        invalid = []
        self.desk.on_invalidate(lambda sid, generation: invalid.append(sid))
        issued = []
        for _ in range(3):
            with self.app.test_request_context():
                issued.append(self.desk.session_id())
        self.assertEqual(invalid, issued[:1])
        with self.app.test_request_context():
            session["desk"] = issued[0]
            self.assertNotEqual(self.desk.session_id(), issued[0])
        self.desk.close()
        self.desk.close()
        self.assertEqual(len(invalid), 4)
        self.assertFalse(self.desk.apply(issued[0], 1, activity="speak"))

    def test_invalid_preference_cannot_partially_change_state(self):
        with self.app.test_request_context():
            sid = self.desk.session_id()
            before = self.desk.snapshot(sid)
            with self.assertRaises(ValueError):
                self.desk.change(sid, {"character_id": "usagi", "theme": []})
            self.assertEqual(before, self.desk.snapshot(sid))
