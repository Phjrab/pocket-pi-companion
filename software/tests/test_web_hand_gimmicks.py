import unittest
from threading import Lock

from pocket_pi.web.application import create_app
from pocket_pi.web.devices import HAND_TONES, TREE_MELODY
from pocket_pi.web.hardware.outputs import Outputs, rps_score_frame


class Output:
    value = 0

    def off(self):
        self.value = 0


class Live:
    def __init__(self):
        self.devices = {"buzzer": [Output(), Output(), Output()], "led": Output(), "oled": Output()}

    def output(self, name):
        return self.devices[name]

    def fail(self, name, now, exc):
        raise AssertionError((name, now)) from exc


def ready():
    return {name: {"state": "ready"} for name in ("buzzer", "led", "oled")}


class HandEffectsTests(unittest.TestCase):
    def test_low_priority_cue_cannot_hold_up_music_or_replace_a_tree(self):
        live, output = Live(), Outputs(Lock())
        owner = ("session", 4)
        self.assertEqual(output.hand_effect(owner, 0, HAND_TONES["high_five"], True, ready()),
                         {"buzzer": True, "led": True})
        output.advance(live, 0)
        self.assertEqual(output.playing[1], "hand")
        self.assertEqual(live.output("led").value, True)
        self.assertTrue(output.music(owner, "carol", TREE_MELODY))
        output.advance(live, .01)
        output.advance(live, .02)
        self.assertEqual(output.playing[1], "music")
        self.assertEqual(output.hand_effect(owner, .03, HAND_TONES["thumbs_up"], True, ready()),
                         {"buzzer": False, "led": False})
        output.cancel(owner)
        output.advance(live, .04)
        self.assertTrue(output.start_tree(owner, .05, TREE_MELODY, ready()))
        self.assertEqual(output.hand_effect(owner, .06, HAND_TONES["countdown_3"], False, ready()),
                         {"buzzer": False, "led": False})
        self.assertEqual(output.queue[0][1], "tree")
        self.assertEqual(output.tree.owner, owner)

    def test_led_is_a_300ms_pulse_and_score_is_lower_priority_than_selftest(self):
        live, output = Live(), Outputs(Lock())
        owner = ("session", 1)
        output.hand_effect(owner, 1, HAND_TONES["thumbs_up"], True, ready())
        output.advance(live, 1.299)
        self.assertTrue(live.output("led").value)
        output.advance(live, 1.300)
        self.assertFalse(live.output("led").value)
        score = rps_score_frame(dict(user=17, character=2, draws=4))
        self.assertEqual(len(score), 1024)
        self.assertNotEqual(score, rps_score_frame(dict(user=1, character=2, draws=4)))
        output.hand_score = (owner, 6.3, score)
        output.selftest_frame = bytes([23]) * 1024
        output.selftest_until = 2
        self.assertEqual(output.advance(live, 1.5), output.selftest_frame)
        self.assertEqual(output.advance(live, 2), score)
        output.cancel(owner)
        self.assertNotEqual(output.advance(live, 2.1), score)

    def test_api_validates_generation_and_payload_and_reuses_device_priority(self):
        clock = [10.0]
        app = create_app(dict(TESTING=True, DEVICE_MODE="fake", DEVICE_AUTOSTART=False,
                              DEVICE_CLOCK=lambda: clock[0], POCKET_SETTINGS=None, POCKET_PROFILE=None))
        desk, devices = app.extensions["desk"], app.extensions["devices"]
        self.addCleanup(desk.close)
        devices.hardware.update(ready())
        client = app.test_client()
        state = client.get("/api/state").json
        generation, sid = state["generation"], state["session_id"]
        path = "/api/devices/hand-effect"

        def post(kind, **fields):
            return client.post(path, json={"generation": generation, "kind": kind, **fields})

        self.assertEqual(client.post(path, json={"kind": "thumbs_up"}).status_code, 409)
        self.assertEqual(post(["high_five"]).status_code, 400)
        self.assertEqual(post("rps_score", score={"user": True, "character": 0, "draws": 2}).status_code, 400)
        self.assertEqual(post("rps_score", score={"user": 10_000, "character": 0, "draws": 2}).status_code, 400)
        self.assertEqual(post("high_five").json, {"buzzer": True, "led": True})
        self.assertEqual(post("thumbs_up").json, {"buzzer": False, "led": False})
        score = {"user": 2, "character": 1, "draws": 0}
        self.assertEqual(post("rps_score", score=score).json, {"oled": True})
        self.assertEqual(devices.outputs.hand_score[2], rps_score_frame(score))
        desk.apply(sid, generation, activity="think")
        self.assertEqual(post("countdown_1").status_code, 409)
        desk.change(sid, {"character_id": "usagi"})
        self.assertEqual(post("thumbs_up").status_code, 409)
        self.assertIsNone(devices.outputs.hand_score)
        self.assertIsNone(devices.outputs.hand_led)
