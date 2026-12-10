import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from pocket_pi.web.hardware.input import Inputs, LogReplay, validate_sample
from pocket_pi.web.hardware.live import LiveDevices
from pocket_pi.web.hardware.profile import load_profile


def axis_data(*, x=None, y=None):
    return {
        "x": x, "raw_x": None if x is None else round(512 + (512 if x < 0 else 511) * x),
        "y": y, "raw_y": None if y is None else round(512 + (512 if y < 0 else 511) * y),
    }


class JoystickTests(unittest.TestCase):
    def setUp(self):
        self.inputs = Inputs()
        self.seq = 0

    def add(self, device, kind, data, ms, *, source="hardware", captured=None):
        self.seq += 1
        validate_sample(device, kind, data)
        now = ms / 1000
        return self.inputs.add(device, kind, data, now, source=source, captured=now if captured is None else captured,
                               metadata={"seq": self.seq})

    def axis(self, ms, *, x=None, y=None):
        return self.add("joystick", "joystick", axis_data(x=x, y=y), ms)

    def button(self, ms, pressed):
        return self.add("joystick_button", "button", {"pressed": pressed}, ms)

    def expect_action(self, actual, action, device="joystick"):
        [(kind, value)] = actual
        self.assertEqual(("joystick", action, self.seq, device),
                         (kind, value["action"], value["input_seq"], value["device_id"]))
        self.assertTrue(self.inputs.joystick_current(value))
        return value

    def test_mcp3008_profiles_preserve_normalized_and_raw_axes(self):
        fixtures = (
            ("Y-only", True, (
                ({1: 512}, (None, 512, None, 0), None),
                ({1: 1023}, (None, 1023, None, 1), "previous"),
                ({1: 512}, (None, 512, None, 0), None),
                ({1: 0}, (None, 0, None, -1), "next"),
            )),
            ("X-only", {"x_channel": 2, "y_channel": None}, (
                ({2: 512}, (512, None, 0, None), None),
                ({2: 0}, (0, None, -1, None), "previous"),
                ({2: 512}, (512, None, 0, None), None),
                ({2: 1023}, (1023, None, 1, None), "next"),
            )),
            ("dual", {"x_channel": 2}, (
                ({1: 512, 2: 1023}, (1023, 512, 1, 0), None),
                ({1: 512, 2: 0}, (0, 512, -1, 0), None),
                ({1: 1023, 2: 0}, (0, 1023, -1, 1), "previous"),
                ({1: 512, 2: 1023}, (1023, 512, 1, 0), None),
                ({1: 0, 2: 1023}, (1023, 0, 1, -1), "next"),
                # Once centred, X is its own left/right action next to Y.
                ({1: 512, 2: 512}, (512, 512, 0, 0), None),
                ({1: 512, 2: 1023}, (1023, 512, 1, 0), "right"),
                ({1: 512, 2: 512}, (512, 512, 0, 0), None),
                ({1: 512, 2: 0}, (0, 512, -1, 0), "left"),
            )),
            ("inverted Y", {"y_center": 400, "invert_y": True}, (
                ({1: 400}, (None, 400, None, 0), None),
                ({1: 1023}, (None, 1023, None, -1), "next"),
            )),
        )
        for profile, adc, samples in fixtures:
            with self.subTest(profile=profile):
                self.inputs.reset()
                live = LiveDevices(load_profile({"adc": adc}))
                part = live.parts["adc"]
                part.device = Mock()
                for index, (channels, values, expected) in enumerate(samples, 1):
                    raw = {0: 600, **channels}

                    def transfer(message):
                        value = raw[(message[1] >> 4) - 8]
                        return [0, value >> 8, value & 255]

                    part.device.xfer2.side_effect = transfer
                    ms = index * 50
                    for device, kind, data, captured in live._sample("adc", part, ms / 1000):
                        actions = self.add(device, kind, data, round(captured * 1000))
                        if kind == "joystick":
                            if expected:
                                self.expect_action(actions, expected)
                            else:
                                self.assertEqual([], actions)
                    reading = self.inputs.snapshot(ms / 1000)["joystick"]
                    self.assertEqual((values, self.seq, "hardware", ms / 1000),
                                     (tuple(reading["data"][key] for key in ("raw_x", "raw_y", "x", "y")),
                                      reading["seq"], reading["source"], reading["sample_at"]))

    def test_neutral_hysteresis_and_repeats_use_sample_clock(self):
        self.assertEqual([], self.axis(0, x=.9))
        self.assertEqual([], self.axis(50, x=.25))
        self.assertEqual([], self.axis(75, x=.20))
        self.assertEqual([], self.axis(90, x=.34))
        entered = self.expect_action(self.axis(100, x=.35), "next")
        self.assertEqual([], self.axis(549, x=.30))
        repeated = self.expect_action(self.axis(550, x=.30), "next")
        self.assertEqual(entered["stream_id"], repeated["stream_id"])
        self.assertEqual([], self.axis(799, x=.30))
        self.expect_action(self.axis(800, x=.30), "next")
        self.assertEqual([], self.axis(810, x=.25))
        self.assertEqual([], self.axis(1050, x=.34))
        self.expect_action(self.axis(1060, x=-.35), "previous")
        self.expect_action(self.axis(1080, x=.9), "next")
        self.expect_action(self.axis(2000, x=.9), "next")
        self.assertEqual([], self.axis(2001, x=.9))

    def test_button_emits_only_on_release_and_discards_short_noise(self):
        for ms, pressed in ((0, True), (70, False), (100, True), (130, False), (170, True)):
            self.assertEqual([], self.button(ms, pressed))
        self.expect_action(self.button(210, False), "activate", "joystick_button")
        self.assertEqual([], self.button(440, True))
        self.assertEqual([], self.button(1089, True))
        self.expect_action(self.button(1090, False), "back", "joystick_button")
        self.assertEqual([], self.button(1100, False))
        self.assertEqual([], self.button(1200, True))
        self.expect_action(self.button(1849, False), "activate", "joystick_button")

    def test_rearm_requires_new_center_and_release_independently(self):
        self.assertEqual([], self.axis(0, y=0))
        self.assertEqual([], self.button(0, False))
        self.assertEqual([], self.button(30, True))
        queued_button = self.expect_action(self.button(70, False), "activate", "joystick_button")
        queued_axis = self.expect_action(self.axis(70, y=.8), "previous")
        self.assertEqual([], self.button(150, True))
        snapshot = self.inputs.snapshot(.15)
        self.inputs.rearm_joystick()
        self.assertEqual(snapshot, self.inputs.snapshot(.15))
        self.assertFalse(self.inputs.joystick_current(queued_button))
        self.assertFalse(self.inputs.joystick_current(queued_axis))
        self.assertEqual([], self.axis(600, y=.8))
        self.assertEqual([], self.button(650, True))
        self.assertEqual([], self.button(850, False))
        self.assertEqual([], self.button(900, True))
        self.expect_action(self.button(1000, False), "activate", "joystick_button")
        self.assertEqual([], self.axis(1050, y=.8))
        self.assertEqual([], self.axis(1100, y=0))
        self.expect_action(self.axis(1150, y=-.8), "next")

    def test_stale_error_and_axis_change_invalidate_queued_events(self):
        self.axis(0, y=0)
        queued_axis = self.expect_action(self.axis(50, y=-1), "next")
        self.button(100, False)
        self.button(150, True)
        queued_button = self.expect_action(self.button(250, False), "activate", "joystick_button")
        self.assertEqual("stale", self.inputs.snapshot(2.05)["joystick"]["state"])
        self.assertFalse(self.inputs.joystick_current(queued_axis))
        self.assertTrue(self.inputs.joystick_current(queued_button))
        self.assertEqual([], self.axis(2070, y=-1))
        self.assertEqual([], self.axis(2100, y=0))
        current_axis = self.expect_action(self.axis(2150, y=-1), "next")
        self.assertEqual([], self.axis(2200, x=1, y=None))
        self.assertFalse(self.inputs.joystick_current(current_axis))
        self.assertEqual([], self.axis(2250, x=0, y=None))
        self.expect_action(self.axis(2300, x=1, y=None), "next")
        self.assertFalse(self.inputs.joystick_current(queued_button))  # Now stale too.
        self.button(2350, False)
        self.button(2400, True)
        ready_button = self.expect_action(self.button(2450, False), "activate", "joystick_button")
        self.button(2500, True)
        self.add("joystick_button", "status", {"state": "error", "reason": "disconnected"}, 2550)
        self.assertFalse(self.inputs.joystick_current(ready_button))
        self.assertEqual([], self.button(2600, True))
        self.assertEqual([], self.button(3200, False))
        self.assertEqual([], self.button(3250, True))
        self.expect_action(self.button(3310, False), "activate", "joystick_button")

    def test_samples_captured_before_rearm_cannot_set_a_new_baseline(self):
        self.inputs.rearm_joystick(not_before=.10)
        center = axis_data(y=0)
        self.assertEqual([], self.add("joystick", "joystick", center, 110, captured=.09))
        self.assertEqual(center, self.inputs.snapshot(.11)["joystick"]["data"])
        self.assertEqual([], self.axis(120, y=-1))
        self.assertEqual([], self.add("joystick_button", "button", {"pressed": False}, 120, captured=.09))
        self.assertEqual([], self.button(160, True))
        self.assertEqual([], self.button(820, False))
        self.assertEqual([], self.axis(850, y=0))
        self.expect_action(self.axis(900, y=-1), "next")

    def test_replay_preserves_provenance_and_requires_center_after_origin_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stick.jsonl"
            rows = [
                ("first", 1, 0, 0),
                ("first", 2, 100, 1),
                ("second", 1, 0, 1),
                ("second", 2, 50, 0),
                ("second", 3, 100, -1),
            ]
            path.write_text("\n".join(json.dumps(dict(schema_version=1, session_id=session, seq=seq,
                            device_id="stick", t_ms=ms, type="joystick", source="hardware",
                            data=axis_data(y=y))) for session, seq, ms, y in rows), encoding="utf-8")
            replay = LogReplay(path)
            self.assertEqual([], replay.poll(0, self.inputs))
            self.assertEqual([], replay.poll(.1, self.inputs))
            [(kind, value)] = replay.poll(.2, self.inputs)
            self.assertEqual(("joystick", "next", "stick", 5),
                             (kind, value["action"], value["device_id"], value["input_seq"]))
            self.assertTrue(self.inputs.joystick_current(value))
            reading = self.inputs.snapshot(.2)["stick"]
            self.assertEqual(("replay", "hardware", "second", 3, 5, axis_data(y=-1)),
                             (reading["source"], reading["origin_source"], reading["origin_session_id"],
                              reading["origin_seq"], reading["seq"], reading["data"]))
