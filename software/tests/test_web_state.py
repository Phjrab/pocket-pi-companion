import unittest
from flask import Flask, session

from pocket_pi.web.state import DeskState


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
