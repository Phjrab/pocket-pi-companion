import json
import tempfile
import unittest
from pathlib import Path
from threading import Lock
from unittest.mock import Mock, patch

from flask import Flask

from pocket_pi.persona_speech import Expression, choose_expression
from pocket_pi.sensor_input import make_replay
from pocket_pi.web.devices import TREE_MELODY, register
from pocket_pi.web.hardware.input import Inputs, LogReplay, Matrix
from pocket_pi.web.hardware.light_advice import COOLDOWN_SECONDS, DARK_SECONDS, MESSAGE, RECOVERY_SECONDS, LightAdvice
from pocket_pi.web.hardware.live import LiveDevices, ghosted, normalize
from pocket_pi.web.hardware.outputs import Outputs
from pocket_pi.web.hardware.profile import load_profile
from pocket_pi.web.state import DeskState


DEMO = Path(__file__).resolve().parents[1] / "examples" / "sensor-input" / "demo.jsonl"


class Clock:
    now = 100.

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class DeviceRouteTests(unittest.TestCase):
    def make_service(self, mode="fake", **config):
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="generated-test-only", DEVICE_MODE=mode,
                          DEVICE_AUTOSTART=False, DEVICE_CLOCK=Clock(), **config)
        desk = DeskState()
        register(app, desk)
        self.addCleanup(desk.close)

        @app.get("/test-state")
        def state():
            return desk.snapshot(desk.session_id())

        return app.test_client(), app.extensions["devices"], desk

    @staticmethod
    def fake(client, device, kind, **data):
        return client.post("/api/devices/fake", json=dict(device_id=device, type=kind, data=data))

    @staticmethod
    def status(client, token="one", since=0):
        return client.get(f"/api/devices/status?foreground=1&client={token}&since={since}").json

    def test_oled_follows_only_the_foreground_stage_including_desk_mate(self):
        from pocket_pi.web.state import STAGE_CHARACTERS
        client, service, desk = self.make_service()
        service.hardware["oled"]["state"] = "ready"
        sid = client.get("/test-state").json["session_id"]
        spectator = client.application.test_client()
        frames = set()
        for character in STAGE_CHARACTERS:
            desk.change(sid, {"stage_character": character})
            self.assertEqual(self.status(client)["oled_idle"], "follow")
            frames.add(service.outputs.idle_character)
            service.outputs.shown = service.outputs.idle_character
            self.assertEqual(self.status(spectator, token="other")["oled_showing_character"], character)
        self.assertEqual(len(frames), len(STAGE_CHARACTERS))
        client.post("/api/devices/oled-idle", json={"mode": "climate"})
        desk.change(sid, {"stage_character": "usagi"})
        self.status(client)
        self.assertIsNone(service.outputs.idle_character)
        client.post("/api/devices/oled-idle", json={"mode": "follow"})
        self.status(client)
        self.assertEqual(service.oled_character, "usagi")

    def test_oled_characters_persist_and_yield_to_tool_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = dict(POCKET_SETTINGS=str(Path(tmp) / "settings.json"))
            client, service, _ = self.make_service(**config)
            route = "/api/devices/oled-idle"
            self.assertEqual(409, client.post(route, json={"mode": "usagi"}).status_code)
            service.hardware["oled"]["state"] = "ready"
            self.assertEqual(400, client.post(route, json={"mode": "../other"}).status_code)
            live = Mock()
            live.output.side_effect = lambda name: object() if name == "oled" else None
            frames = []
            for selected in ("chiikawa", "usagi", "hachiware"):
                self.assertEqual(selected, client.post(route, json={"mode": selected}).json["oled_idle"])
                frame = service.outputs.advance(live, 1)
                self.assertEqual(len(frame), 1024)
                self.assertTrue(any(frame))
                frames.append(frame)
            self.assertEqual(len(set(frames)), 3)
            other, restored, _ = self.make_service(**config)
            self.assertEqual(self.status(other)["oled_idle"], "hachiware")
            self.assertEqual(restored.outputs.advance(live, 2), frames[-1])
            restored.outputs.drawing = bytes([85]) * 1024
            self.assertEqual(restored.outputs.advance(live, 3), restored.outputs.drawing)
            self.assertEqual(restored.outputs.advance(live, 3, show_drawing=False), frames[-1])
            self.assertEqual(client.post(route, json={"mode": "climate"}).status_code, 200)
            self.assertIsNone(service.outputs.idle_character)

    def test_idle_oled_returns_to_current_climate_after_drawing(self):
        _, service, _ = self.make_service("none")
        live = Mock()
        oled = Mock()
        live.output.side_effect = lambda name: oled if name == "oled" else None
        outputs = service.outputs
        first = {"temperature_c": 24.5, "humidity_percent": 50}
        second = {"temperature_c": 26, "humidity_percent": 55}
        idle = outputs.advance(live, 0, first)
        outputs.show(live, idle, 0)
        self.assertIsNone(outputs.advance(live, 1, first))
        outputs.drawing = bytes([85]) * 1024
        self.assertEqual(outputs.advance(live, 2, second), outputs.drawing)
        fresh = outputs.advance(live, 3, second, show_drawing=False)
        self.assertEqual(outputs.advance(live, 3, second), outputs.drawing)
        outputs.drawing = None
        missing = outputs.advance(live, 4)
        self.assertEqual(len(fresh), 1024)
        self.assertTrue(any(missing))
        self.assertEqual(len({idle, fresh, missing}), 3)

    def test_hardware_absent_tools_remain_usable(self):
        client, service, _ = self.make_service("none")
        self.assertIsNone(service.worker)
        result = self.status(client)
        self.assertEqual("none", result["mode"])
        self.assertTrue(all(item["state"] == "disabled" for item in result["hardware"].values()))
        self.assertEqual(409, self.fake(client, "ldr", "light_relative", percent=10).status_code)
        self.assertEqual(409, client.post("/api/devices/led", json={}).status_code)
        drawing = client.post("/api/devices/drawing", json={"preset": "cat"}).json
        self.assertTrue(drawing["geometry"])
        self.assertFalse(drawing["oled"])
        music = client.post("/api/devices/music", json={"preset": "tree"}).json
        self.assertTrue(music["notes"])
        self.assertFalse(music["buzzer"])
        client.post("/api/devices/stop", json={"playback_id": "cancelled"})
        cancelled = client.post("/api/devices/music", json={"preset": "tree", "playback_id": "cancelled"})
        self.assertEqual(409, cancelled.status_code)
        note = client.post("/api/devices/keypad", json={"key": 1}).json
        self.assertEqual([{"key": 1, "sequence": 1}], note["pianoEvents"])
        game = client.post("/api/devices/keypad", json={"mode": "mole"}).json
        hit = client.post("/api/devices/keypad", json={"key": game["target"]}).json
        self.assertEqual((1, 1), (hit["score"], hit["combo"]))
        math = client.post("/api/devices/keypad", json={"mode": "math"}).json
        self.assertEqual(16, len(math["choices"]))
        quiz = client.post("/api/devices/keypad", json={"mode": "quiz"}).json
        self.assertEqual(4, len(quiz["choices"]))
        self.assertEqual(400, client.post("/api/devices/keypad", json={"key": True}).status_code)
        self.assertEqual(409, client.post("/api/devices/keypad", json={"generation": 0, "key": 3}).status_code)

    def test_imported_music_uses_existing_endpoint_and_stop_contract(self):
        client, service, _ = self.make_service("none")
        notes = [[64, 250], [0, 100], [67, 150]] * 360
        score = {"title": "연습곡", "notes": notes}
        endpoint = "/api/devices/music"
        res = client.post(endpoint, json={"score": score, "playback_id": "file"})
        self.assertEqual(200, res.status_code)
        self.assertEqual({"label": "연습곡", "notes": notes, "duration": 180,
                          "buzzer": False, "oled": False}, res.json)
        self.assertFalse(service.outputs.queue)
        self.assertEqual(200, client.post("/api/devices/stop", json={"playback_id": "file"}).status_code)
        self.assertEqual(409, client.post(endpoint, json={"score": score, "playback_id": "file"}).status_code)
        self.assertEqual(400, client.post(endpoint, json={"score": score, "preset": "carol"}).status_code)
        self.assertEqual(400, client.post(endpoint, json={"notes": notes}).status_code)
        self.assertEqual(200, client.post(endpoint, json={"preset": "mini-stage-demo"}).status_code)

    def test_old_keyed_stop_does_not_cancel_a_newer_song(self):
        client, service, _ = self.make_service("none")
        service.hardware["buzzer"]["state"] = "ready"
        music, stop = "/api/devices/music", "/api/devices/stop"
        for playback_id in ("previous", "current"):
            result = client.post(music, json={"preset": "mini-stage-demo", "playback_id": playback_id})
            self.assertTrue(result.json["buzzer"])
            if playback_id == "previous":
                self.assertTrue(client.post(stop, json={"playback_id": playback_id}).json["stopped"])
        self.assertEqual(1, len(service.outputs.queue))
        self.assertFalse(client.post(stop, json={"playback_id": "previous"}).json["stopped"])
        self.assertEqual(1, len(service.outputs.queue))
        self.assertTrue(client.post(stop, json={"playback_id": "current"}).json["stopped"])
        self.assertFalse(service.outputs.queue)

    def test_fake_problem_button_has_baseline_debounce_and_one_tab_delivery(self):
        client, service, _ = self.make_service()
        self.assertTrue(self.status(client)["owns_input"])
        self.assertFalse(self.status(client, "same-cookie-tab")["owns_input"])
        for pressed in (True, True, False, False, True, True, True):
            self.assertEqual(200, self.fake(client, "question_button", "button", pressed=pressed).status_code)
            service.clock.advance(.06)
        fired = self.status(client)
        self.assertEqual(["open-study"], [event["type"] for event in fired["events"]])
        self.assertEqual([], self.status(client, "same-cookie-tab")["events"])
        self.assertEqual([], self.status(client, since=fired["cursor"])["events"])
        # A second physical press must reach the UI once, even when held.
        for pressed in (False, False, True, True, True, True):
            self.assertEqual(200, self.fake(client, "question_button", "button", pressed=pressed).status_code)
            service.clock.advance(.06)
        second = self.status(client, since=fired["cursor"])
        self.assertEqual(["open-study"], [event["type"] for event in second["events"]])
        # A failed input stays blocked until an explicit ready sample.
        self.fake(client, "question_button", "status", state="error", reason="disconnected")
        self.fake(client, "question_button", "button", pressed=False)
        self.assertEqual("error", self.status(client)["readings"]["question_button"]["state"])
        self.fake(client, "question_button", "status", state="ready", reason="")
        self.assertNotIn("data", self.status(client)["readings"]["question_button"])

    def test_axis_direction_units_and_priority_keep_observations_honest(self):
        client, service, desk = self.make_service()
        self.status(client)
        self.fake(client, "joystick", "joystick", raw_x=None, x=None, raw_y=0, y=-1)
        self.assertEqual([], self.status(client)["events"])
        self.fake(client, "joystick", "joystick", raw_x=None, x=None, raw_y=512, y=0)
        self.fake(client, "joystick", "joystick", raw_x=None, x=None, raw_y=0, y=-1)
        status = self.status(client)
        [navigation] = status["events"]
        stick = status["readings"]["joystick"]
        self.assertEqual(("joystick", "next", stick["seq"]),
                         (navigation["type"], navigation["value"]["action"], navigation["value"]["input_seq"]))
        self.assertEqual({"raw_x": None, "x": None, "raw_y": 0, "y": -1}, stick["data"])
        self.fake(client, "ldr", "light_relative", percent=5)
        service.clock.advance(.35)
        self.fake(client, "ldr", "light_relative", percent=6)
        state = client.get("/test-state").json
        self.assertIn(state["emotion"], {"calm", "sleepy"})
        desk.apply(state["session_id"], state["generation"], activity="speaking", emotion="happy")
        self.fake(client, "imu", "acceleration", ax_g=1, ay_g=0, az_g=0)
        self.assertEqual("happy", client.get("/test-state").json["emotion"])
        self.fake(client, "bh1750", "light", lux=77)
        readings = self.status(client)["readings"]
        self.assertEqual({"percent": 6}, readings["ldr"]["data"])
        self.assertEqual({"lux": 77}, readings["bh1750"]["data"])
        self.assertEqual({}, desk.observations())
        service.clock.advance(2.05)
        self.assertEqual("stale", self.status(client)["readings"]["ldr"]["state"])

    def test_sensor_expressions_keep_authored_duration_and_recent_choices(self):
        client, service, desk = self.make_service()
        state = client.get("/test-state").json
        switched = desk.change(state["session_id"], {"character_id": "usagi"})
        owner = (switched["session_id"], switched["generation"])
        self.status(client)
        with patch("pocket_pi.web.devices.choose_expression", side_effect=(
            Expression("우나…", "sleepy", 3.2), Expression("", "sleepy", 3.2),
            Expression("푸르르르…", "calm", 3.2),
        )) as choose:
            service._react(owner, [("light", 5)], service.clock())
            self.assertEqual(("sleepy", "우나…"), self.read_reaction(client))
            self.assertEqual("주변이 어두워요.", client.get("/test-state").json["reaction_reason"])
            choose.assert_called_once_with("usagi", "sleepy", recent=(), allow_silent=True)
            service.clock.advance(.5)
            service._react(owner, [("light_relative", True)], service.clock())
            self.assertEqual(1, choose.call_count)
            service.clock.advance(1.5)
            self.status(client)
            service._react(owner, [("light_relative", True)], service.clock())
            self.assertEqual(2, choose.call_count)
            self.assertEqual(("sleepy", "우나…"), self.read_reaction(client))
            self.assertEqual(1, client.get("/test-state").json["actionId"])
            service.clock.advance(1)
            service.tick()
            self.assertEqual(("sleepy", "우나…"), self.read_reaction(client))
            service.clock.advance(.21)
            service.tick()
            self.assertEqual((None, None), self.read_reaction(client))
            self.assertIsNone(client.get("/test-state").json["reaction_reason"])
            self.status(client)
            service._react(owner, [("light_relative", True)], service.clock())
            choose.assert_called_with("usagi", "sleepy", recent=("우나…",), allow_silent=True)
            self.assertEqual(("calm", "푸르르르…"), self.read_reaction(client))

    @staticmethod
    def read_reaction(client):
        current = client.get("/test-state").json
        return current["emotion"], current["reaction"]

    def test_silent_choice_is_retained_and_expiry_does_not_overwrite_chat(self):
        client, service, desk = self.make_service()
        state = client.get("/test-state").json
        owner = (state["session_id"], state["generation"])
        self.status(client)
        with patch("pocket_pi.web.devices.choose_expression", side_effect=(
            Expression("", "shy", 1.4), Expression("어…?", "worried", 1.4),
        )) as choose:
            service._react(owner, [("tilt", 30)], service.clock())
            self.assertEqual(("shy", None), self.read_reaction(client))
            self.assertEqual(("",), tuple(service.expression_history[owner[0]]["chiikawa"]))
            service.clock.advance(1.5)
            service.tick()
            self.assertEqual((None, None), self.read_reaction(client))
            service._react(owner, [("tilt", 30)], service.clock())
            choose.assert_called_with("chiikawa", "surprise", recent=("",), allow_silent=True)
            self.assertEqual(("worried", "어…?"), self.read_reaction(client))
            desk.apply(*owner, activity="thinking", emotion="happy", actionId=3)
            service._react(owner, [("climate", None)], service.clock())
            self.assertEqual(2, choose.call_count)
            service.clock.advance(2)
            service.tick()
            self.assertEqual(("happy", None), self.read_reaction(client))

    def test_real_persona_choice_avoids_last_two_and_is_session_scoped(self):
        client, service, desk = self.make_service()
        state = client.get("/test-state").json
        owner = (state["session_id"], state["generation"])
        profile = choose_expression("chiikawa", "sleepy", seed=0, allow_silent=True)
        previous = []
        for _ in range(5):
            self.status(client)
            service._react(owner, [("light", 5)], service.clock())
            text = self.read_reaction(client)[1] or ""
            self.assertNotIn(text, previous[-2:])
            previous.append(text)
            service.clock.advance(profile.duration + .01)
            service.tick()
        self.assertEqual(previous[-4:], list(service.expression_history[owner[0]]["chiikawa"]))
        changed = desk.change(owner[0], {"character_id": "usagi"})
        self.assertIsNone(changed["reaction"])
        self.assertIn("chiikawa", service.expression_history[owner[0]])
        desk.end_session(owner[0])
        self.assertNotIn(owner[0], service.expression_history)

    def test_pin_overlap_and_absent_oled_degrade_independently(self):
        client, service, _ = self.make_service("live", DEVICE_PROFILE={"i2s": True, "keypad": True})
        self.assertIsNone(service.live)
        self.assertIn("BCM20", self.status(client)["error"])
        live = LiveDevices(load_profile({"oled": True, "led": True}))
        led = Mock()
        def open_device(name, *_):
            if name == "oled":
                raise OSError("no SSD1306")
            return led
        with patch.object(live, "_open", side_effect=open_device):
            list(live.tick(100.))
        self.assertEqual("unavailable", live.status()["oled"]["state"])
        self.assertEqual("ready", live.status()["led"]["state"])
        self.assertTrue(ghosted({0, 1, 4, 5}))
        self.assertFalse(ghosted({0, 1, 4}))
        self.assertEqual(-1, normalize(0, 500, False))
        self.assertEqual(-1, normalize(1023, 500, True))

    def test_display_calibration_reports_inverted_defaults_and_keeps_raw(self):
        client, _, _ = self.make_service("live", DEVICE_PROFILE={"adc": {"invert_light": True}})
        self.assertEqual({"dark": 1023, "bright": 0}, self.status(client)["light_calibration"])
        fake, _, _ = self.make_service()
        self.assertEqual(400, self.fake(fake, "ldr", "light_relative", percent=12, raw=True).status_code)
        self.assertEqual(400, self.fake(fake, "ldr", "light_relative", percent=12, raw=1024).status_code)
        self.assertEqual(200, self.fake(fake, "ldr", "light_relative", percent=49, raw=501).status_code)
        self.assertEqual({"percent": 49, "raw": 501}, self.status(fake)["readings"]["ldr"]["data"])

    def test_light_advice_requires_continuity_and_is_delivered_once_per_episode(self):
        client, service, _ = self.make_service("live", DEVICE_PROFILE={"adc": True})

        def sample(raw=None, reason=""):
            now = service.clock()
            if raw is None:
                data = ("status", {"state": "error", "reason": reason})
            else:
                data = ("light_relative", {"percent": raw / 1023 * 100, "raw": raw})
            with patch.object(service.live, "tick", return_value=[("light_relative", *data, now)]):
                service.tick()
            service.clock.advance(1)

        def events(browser=client, token="one"):
            return [event["value"] for event in self.status(browser, token)["events"]
                    if event["type"] == "light-advice"]

        for _ in range(DARK_SECONDS - 2):
            sample(40)
        sample(reason="disconnected")
        for _ in range(DARK_SECONDS):
            sample(40)
        self.assertEqual([], events())
        sample(40)
        self.assertEqual([], client.get("/api/devices/status").json["events"])
        self.assertEqual([MESSAGE], events())
        self.assertEqual([], events())
        self.assertEqual([], events(token="same-cookie-reload"))
        sample(reason="reconnect")
        for _ in range(DARK_SECONDS + 1):
            sample(40)
        self.assertEqual([], events(client, "same-cookie-reload"))
        for _ in range(RECOVERY_SECONDS + 1):
            sample(320)  # Between the entry and recovery thresholds.
        for _ in range(DARK_SECONDS + 1):
            sample(40)
        self.assertEqual([], events(client, "same-cookie-reload"))
        for _ in range(RECOVERY_SECONDS + 1):
            sample(500)
        for _ in range(DARK_SECONDS + 1):
            sample(40)
        self.assertEqual([], events(client, "same-cookie-reload"))
        service.clock.advance(COOLDOWN_SECONDS)
        self.assertEqual([], events(client, "same-cookie-reload"))  # Last sample expired.
        for _ in range(DARK_SECONDS + 1):
            sample(40)
        self.assertEqual([MESSAGE], events(client, "same-cookie-reload"))

    def test_light_advice_uses_applied_endpoint_direction_not_original_percent(self):
        client, service, _ = self.make_service("live", DEVICE_PROFILE={"adc": True})
        path = "/api/devices/light-calibration"
        self.assertEqual(400, client.post(path, json={"dark": 700, "bright": 700}).status_code)
        self.assertEqual(400, client.post(path, json={"dark": False, "bright": 800}).status_code)
        response = client.post(path, json={"dark": 900, "bright": 100})
        self.assertEqual({"dark": 900, "bright": 100}, response.json["light_calibration"])
        for _ in range(DARK_SECONDS + 1):
            captured = service.clock()
            frame = ("light_relative", "light_relative", {"percent": 82, "raw": 840}, captured)
            with patch.object(service.live, "tick", return_value=[frame]):
                service.tick()
            service.clock.advance(1)
        result = self.status(client)
        self.assertEqual([MESSAGE], [event["value"] for event in result["events"] if event["type"] == "light-advice"])
        self.assertEqual({"raw": 840, "percent": 82}, result["readings"]["light_relative"]["data"])
        self.assertEqual({"dark": 0, "bright": 1023}, client.post(path, json={"reset": True}).json["light_calibration"])

    def test_light_advice_rejects_missing_simulated_replayed_and_stale_input(self):
        for source, state, lag, raw in (
            ("simulation", "ready", 0, 12), ("replay", "ready", 0, 12),
            ("hardware", "unavailable", 0, 12), ("hardware", "ready", 2, 12),
            ("hardware", "ready", 0, None),
        ):
            with self.subTest(source=source, state=state, lag=lag, raw=raw):
                tracker = LightAdvice()
                for now in range(50):
                    reading = dict(source=source, state=state, type="light_relative",
                                   data={"raw": raw}, sample_at=now - lag)
                    tracker.observe(reading, now, 0, 1023)
                    self.assertIsNone(tracker.take(now))
        fake, _, _ = self.make_service()
        self.assertEqual(409, fake.post("/api/devices/light-calibration", json={"dark": 100, "bright": 500}).status_code)

    def test_light_advice_ignores_a_brief_shadow_and_near_threshold_flicker(self):
        tracker = LightAdvice()
        frames = [50] * 8 + [300] + [50] * DARK_SECONDS
        for now, raw in enumerate(frames):
            reading = dict(source="hardware", state="ready", type="light_relative", data={"raw": raw}, sample_at=now)
            tracker.observe(reading, now, 0, 1023)
            self.assertIsNone(tracker.take(now))
        now = len(frames)
        tracker.observe(dict(source="hardware", state="ready", type="light_relative",
                             data={"raw": 50}, sample_at=now), now, 0, 1023)
        self.assertEqual(MESSAGE, tracker.take(now))

    def test_preview_and_clear_are_independent_of_hardware_drawing(self):
        client, service, _ = self.make_service("none")
        missing = client.post("/api/devices/drawing", json={"preset": "cat", "display": "both"})
        self.assertEqual(409, missing.status_code)
        service.hardware["oled"]["state"] = "ready"

        def draw(display):
            return client.post("/api/devices/drawing", json={"preset": "cat", "display": display})

        self.assertFalse(draw("web").json["oled"])
        self.assertIsNone(service.outputs.drawing)
        self.assertTrue(draw("both").json["oled"])
        self.assertEqual(1024, len(service.outputs.drawing))
        self.assertTrue(client.post("/api/devices/drawing", json={"clear": True}).json["cleared"])
        self.assertIsNone(service.outputs.drawing)

    def test_tree_contract_and_led_only_start_stop_and_expiry(self):
        client, service, _ = self.make_service("none")
        service.hardware["led"]["state"] = "ready"
        started = client.post("/api/devices/music", json={"preset": "tree", "playback_id": "first"}).json
        self.assertFalse(started["buzzer"])
        self.assertFalse(started["oled"])
        self.assertTrue(started["led"])
        self.assertEqual(sum(ms for _, ms in TREE_MELODY) / 1000, started["duration"])
        self.assertGreater(started["starAt"], 0)
        self.assertEqual(3, len(started["chime"]))
        self.assertEqual(409, client.post("/api/devices/music", json={"preset": "tree"}).status_code)
        device, led = Mock(), Mock()
        device.output.side_effect = lambda output: led if output == "led" else None
        service.outputs.advance(device, service.clock())
        self.assertIs(led.value, True)
        self.assertFalse(client.post("/api/devices/stop", json={"target": "tree", "playback_id": "old"}).json["stopped"])
        self.assertIsNotNone(service.outputs.tree)
        owner = service.outputs.tree.owner
        self.assertTrue(service.outputs.enqueue(owner, "piano", [((440,), .1)], [((440,), .1)]))
        self.assertTrue(client.post("/api/devices/stop", json={"target": "tree", "playback_id": "first"}).json["stopped"])
        self.assertEqual("piano", service.outputs.queue[0][1])
        service.outputs.advance(device, service.clock())
        self.assertIs(led.value, False)
        self.assertEqual(200, client.post("/api/devices/music", json={"preset": "tree"}).status_code)
        service.outputs.advance(device, service.clock())
        self.assertIs(led.value, True)
        service.clock.advance(started["duration"] + .1)
        service.outputs.advance(device, service.clock())
        self.assertIs(led.value, False)
        self.assertIsNone(service.outputs.tree)

    def test_web_replay_preserves_other_legacy_actions_and_raw_joystick_axes(self):
        legacy = make_replay(DEMO)
        replay = LogReplay(DEMO)
        inputs = Inputs()
        sideways = []
        for ms in sorted({0, 7200, *legacy._times}):
            older, newer = legacy.poll(ms / 1000), replay.poll(ms / 1000, inputs)
            # With both axes present, the web stick turns X into left/right (T3).
            sideways += [action[1]["action"] for action in newer if action[0] == "joystick"]
            self.assertEqual([action for action in older if action[0] not in ("next", "previous")],
                             [action for action in newer if action[0] != "joystick"], f"at {ms}ms")
            if ms == 100:
                stick = inputs.snapshot(.1)["stick"]
                self.assertEqual({"x": .8, "y": 0, "raw_x": 940, "raw_y": 512}, stick["data"])
        self.assertTrue(all(row["source"] == "replay" for row in inputs.snapshot(7.2).values() if "source" in row))
        self.assertTrue(sideways)
        self.assertLessEqual(set(sideways), {"left", "right"})

    def test_replay_extension_preserves_origin_and_climate_expiry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.jsonl"
            raw = [(0, "climate", "climate", dict(temperature_c=24, humidity_percent=45)),
                   (3000, "climate", "status", dict(state="error", reason="no response")),
                   (3100, "climate", "climate", dict(temperature_c=27, humidity_percent=45)),
                   (4000, "climate", "status", dict(state="ready", reason="")),
                   (4100, "climate", "climate", dict(temperature_c=26, humidity_percent=45))]
            rows = [dict(schema_version=1, session_id="origin", t_ms=ms, device_id=device,
                         seq=index, source="hardware", type=kind, data=data)
                    for index, (ms, device, kind, data) in enumerate(raw, 1)]
            path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            client, service, desk = self.make_service("replay", REPLAY_PATH=path)
            self.status(client)
            service.tick()
            service.clock.advance(3.5)
            service.tick()
            bad = self.status(client)["readings"]["climate"]
            self.assertEqual(("error", "replay", "hardware", 1, 0, 3500),
                             tuple(bad[key] for key in ("state", "source", "origin_source",
                                                        "origin_seq", "t_ms", "age_ms")))
            self.assertEqual(24, bad["data"]["temperature_c"])
            service.clock.advance(.7)
            service.tick()
            good = self.status(client)["readings"]["climate"]
            self.assertEqual(("ready", 5, 26), (good["state"], good["origin_seq"], good["data"]["temperature_c"]))
            self.assertEqual({}, desk.observations())
            service.clock.advance(12.01)
            self.assertEqual("stale", self.status(client)["readings"]["climate"]["state"])

    def test_keypad_reconnect_and_long_press(self):
        matrix = Matrix()
        self.assertEqual([], matrix.update([0], 0))
        self.assertEqual([], matrix.update([0], .02))
        matrix.update([], .04)
        matrix.update([], .06)
        matrix.update([15], .1)
        self.assertEqual([], matrix.update([15], .12))
        self.assertEqual(["cycle"], matrix.update([15], .78))
        self.assertEqual([], matrix.update([15], .9))
        matrix.update(None, 1)
        matrix.update([15], 1.1)
        self.assertEqual([], matrix.update([15], 2))
        matrix.update([], 2.1)
        self.assertEqual([], matrix.update([], 2.2))
        matrix.update([0], 2.3)
        self.assertEqual([0], matrix.update([0], 2.4))

    def test_pwm_uses_shared_audio_lock_and_bounded_queue(self):
        lock = Lock()
        output = Outputs(lock)
        device = Mock()
        buzzer = Mock()
        device.output.side_effect = lambda name: [buzzer] if name == "buzzer" else None
        owner = ("test", 1)
        frames = [((440,), .1)]
        for _ in range(5):
            self.assertTrue(output.enqueue(owner, "piano", frames, frames))
        self.assertFalse(output.enqueue(owner, "piano", frames, frames))
        with lock:
            output.advance(device, 0)
            self.assertIsNone(output.playing)
            self.assertEqual([], list(output.queue))
            buzzer.off.assert_not_called()
        output.enqueue(owner, "piano", frames, frames)
        output.advance(device, .1)
        self.assertTrue(lock.locked())
        self.assertEqual(440, buzzer.frequency)
        self.assertEqual(.3, buzzer.value)
        output.cancel(owner)
        output.advance(device, .11)
        self.assertFalse(lock.locked())
        buzzer.off.assert_called_once()
        notes = [((440,), .1), ((0,), .1)]
        output.enqueue(owner, "music", notes, notes)
        output.advance(device, 1)
        self.assertEqual(.5, buzzer.value)
        output.music_volume = 0
        output.advance(device, 1.02)
        self.assertEqual(0, buzzer.value)
        output.music_volume = 60
        output.advance(device, 1.05)
        self.assertEqual(.3, buzzer.value)
        output.advance(device, 1.11)
        self.assertEqual(0, buzzer.value)
        output.advance(device, 1.22)
        self.assertFalse(lock.locked())


if __name__ == "__main__":
    unittest.main()
