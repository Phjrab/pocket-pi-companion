import io
import json
from pathlib import Path
import tempfile
import unittest

from pocket_pi.sensor_input import make_replay, manual


SAMPLE = Path(__file__).resolve().parents[1] / "examples/sensor-input/demo.jsonl"


def row(seq, ms, kind="light", data=None, device="lamp", session="original"):
    return dict(schema_version=1, seq=seq, t_ms=ms, type=kind,
                data={"lux": 60} if data is None else data,
                device_id=device, session_id=session, source="hardware")


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "run.jsonl"

    def log(self, *records, speed=1.0):
        self.path.write_text("".join(json.dumps(r) + "\n" for r in records))
        return make_replay(self.path, speed)

    def test_sample_actions(self):
        replay = make_replay(SAMPLE)
        actions = []
        for ms in range(0, 6500, 10):
            for name, value in replay.poll(16543 + ms / 1000):
                actions.append((ms, name))
                if name == "tilt" and ms == 5000:
                    self.assertAlmostEqual(value, 40.91, places=2)
        self.assertEqual(actions, [(0, "light"), (100, "next"), (560, "next"),
                                   (710, "previous"), (1050, "favorite"), (2100, "longpress"),
                                   (2400, "light"), (3350, "light"), (3990, "light"),
                                   (4200, "touch"), (4550, "touch"), (5000, "tilt"),
                                   (5250, "tilt"), (6200, "light")])
        self.assertEqual(replay.origin_metadata["desktop-demo"]["adapter_version"], 1)

    def test_first_poll_pause_speed_change_and_restart(self):
        replay = self.log(row(1, 1000), speed=2)
        self.assertEqual(replay.poll(1500), [])
        replay.pause(1500.25)
        self.assertEqual(replay.poll(2000), [])
        replay.set_speed(.5, 2001)
        replay.resume(2010)
        self.assertEqual(replay.poll(2010.99), [])
        self.assertEqual(replay.poll(2011), [("light", 60)])
        self.assertEqual(replay.poll(2011), [])
        obs = replay.observations["lamp"]
        self.assertEqual((obs.session_id, obs.seq, obs.source), (replay.session_id, 1, "replay"))
        self.assertEqual((obs.origin_source, obs.origin_session_id, obs.origin_seq, obs.t_ms),
                         ("hardware", "original", 1, 1000))
        replay.restart(3000)
        self.assertNotEqual(replay.session_id, obs.session_id)
        self.assertEqual(replay.observations, {})
        self.assertEqual(replay.poll(3002), [("light", 60)])
        self.assertEqual(replay.observations['lamp'].seq, 1)
        with self.assertRaises(ValueError):
            replay.poll(3001)

    def test_status_invalidation_and_fresh_recovery(self):
        for state in ("error", "unavailable", "disabled"):
            with self.subTest(state=state):
                replay = self.log(row(1, 10), row(2, 8, "status", dict(state=state, reason="test")),
                                  row(3, 100, data=dict(lux=0)),
                                  row(4, 160, "status", dict(state="ready", reason="test")),
                                  row(5, 200))
                replay.poll(10)
                self.assertEqual(replay.poll(10.1), [])
                self.assertEqual(replay.observations, {})
                self.assertEqual(replay.poll(10.16), [])
                self.assertEqual(replay.observations, {})
                self.assertEqual(replay.poll(10.2), [("light", 60)])
                replay.pause(11)
                replay.resume(15)
                replay.poll(16.2)
                self.assertEqual(replay.observations, {})

    def test_expired_inputs_and_late_device_samples(self):
        replay = self.log(row(1, 0), row(2, 0, "touch", dict(active=True), "pad"),
                          row(3, 3000, device="b"), row(4, 100, device="c"),
                          row(5, 2900, device="d"))
        replay.poll(0)
        self.assertEqual(replay.poll(2), [])
        self.assertEqual(replay.observations, {})
        self.assertEqual(replay.poll(3), [("light", 60), ("light", 60)])
        self.assertEqual(set(replay.observations), {"b", "d"})
        self.assertEqual(replay.observations["d"].t_ms, 2900)
        replay.poll(4.9)
        self.assertEqual(set(replay.observations), {"b"})
        replay.restart(10)
        self.assertEqual(replay.poll(20), [])
        self.assertEqual(replay.observations, {})

    def test_last_light_device_and_independent_expiration(self):
        replay = self.log(row(1, 0, device="first"),
                          row(2, 100, data={"lux": 70}, device="second"),
                          row(3, 150, "touch", {"active": True}, "pad"),
                          row(4, 1000, data={"lux": 61}, device="first"))
        self.assertIsNone(replay.last_light_device)
        replay.restart(0)
        self.assertEqual(replay.poll(.15), [("light", 60), ("light", 70), ("touch", None)])
        self.assertEqual(replay.last_light_device, "second")
        self.assertEqual(replay.poll(1), [])
        self.assertIsNone(replay.last_light_device)
        self.assertEqual(replay.poll(2.1), [])
        self.assertIn("first", replay.observations)
        self.assertNotIn("second", replay.observations)
        self.assertIsNone(replay.last_light_device)

    def test_last_light_device_after_same_poll_error_and_recovery(self):
        replay = self.log(row(1, 0, device="first"),
                          row(2, 10, data={"lux": 70}, device="second"),
                          row(3, 20, "status", {"state": "error", "reason": "test"}, "second"),
                          row(4, 40, "status", {"state": "ready", "reason": "test"}, "second"),
                          row(5, 50, "status", {"state": "error", "reason": "test"}, "second"),
                          row(6, 60, "status", {"state": "ready", "reason": "test"}, "second"),
                          row(7, 70, data={"lux": 80}, device="second"))
        replay.restart(0)
        self.assertEqual(replay.poll(.04), [("light", 60)])
        self.assertEqual(replay.last_light_device, "first")
        self.assertNotIn("second", replay.observations)
        self.assertEqual(replay.poll(.07), [("light", 80)])
        self.assertEqual(replay.last_light_device, "second")
        self.assertEqual(replay.observations["second"].data, {"lux": 80})
        replay.pause(.07)
        self.assertEqual(replay.poll(1), [])
        self.assertIsNone(replay.last_light_device)
        replay.restart(2)
        self.assertEqual(replay.poll(2.07), [("light", 60), ("light", 80)])
        self.assertEqual(replay.last_light_device, "second")
        replay.restart(3)
        self.assertIsNone(replay.last_light_device)

    def test_session_boundary_clears_latches_and_samples(self):
        replay = self.log(row(1, 0), row(2, 50, "touch", dict(active=True), "pad"),
                          row(1, 0, "touch", dict(active=True), "pad", session="new"))
        replay.poll(0)
        self.assertEqual(replay.poll(.05), [("touch", None)])
        self.assertEqual(set(replay.observations), {"pad"})
        obs = replay.observations["pad"]
        self.assertEqual((obs.origin_seq, obs.seq, obs.origin_session_id), (1, 3, "new"))

    def test_initial_held_button_and_vertical_axis(self):
        replay = self.log(row(1, 0, "button", dict(pressed=True)), row(2, 900, "button", dict(pressed=False)),
                          row(3, 950, "joystick", dict(raw_x=800, raw_y=1023, x=.5, y=1), "stick"))
        replay.poll(0)
        self.assertEqual(replay.poll(1), [])

    def test_bad_input_has_line_number(self):
        for change in (dict(schema_version=True), dict(seq=0), dict(seq=1.5),
                       dict(t_ms=-10), dict(source="app"), dict(session_id=""),
                       dict(type="cancel"), dict(data={}), dict(data={"lux": -1}),
                       dict(data={"lux": float("nan")}), dict(data={"lux": float("inf")}),
                       dict(type="button", data={"pressed": 1}),
                       dict(type="joystick", data=dict(raw_x=512, raw_y=1, x=1.1, y=0)),
                       dict(type="acceleration", data=dict(ax_g=True, ay_g=0, az_g=0)),
                       dict(type="status", data=dict(state="good", reason=""))):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, r"run.jsonl:1:"):
                self.log(row(1, 0) | change)
        for bad in ([row(1, 0), row(1, 0)], [row(1, 0), row(2, 0, session="other")],
                    [row(1, 0), row(1, 0, session="other"), row(1, 1)]):
            with self.assertRaises(ValueError):
                self.log(*bad)
        for text in ("{", "null", "[]"):
            self.path.write_text(text)
            with self.assertRaisesRegex(ValueError, r"run.jsonl:1:"):
                make_replay(self.path)

    def test_invalid_speeds_and_source_file_preserved(self):
        original = SAMPLE.read_bytes()
        replay = make_replay(SAMPLE)
        for speed in (0, -1, True, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                replay.set_speed(speed, 100)
        replay.poll(0)
        replay.restart(10)
        self.assertEqual(SAMPLE.read_bytes(), original)

    def test_manual_log_round_trip(self):
        output = io.StringIO()
        manual(io.StringIO('touch pad {"active":true}\nlight lamp {"lux":33}\n'),
               output, iter((7, 7.25, 7.5)).__next__)
        self.path.write_text(output.getvalue())
        replay = make_replay(self.path)
        replay.poll(0)
        self.assertEqual(replay.poll(.5), [("touch", None), ("light", 33)])
        obs = replay.observations["pad"]
        self.assertEqual((obs.origin_source, obs.t_ms), ("simulation", 250))
        self.assertIn("created_utc", replay.origin_metadata[obs.origin_session_id])
