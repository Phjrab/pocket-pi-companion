"""Sensor observations and profile behavior without physical GPIO access."""

import unittest
from unittest.mock import patch

from flask import Flask

from pocket_pi.device_facts import SensorObservation, device_fact_reply
from pocket_pi.web.devices import register
from pocket_pi.web.hardware.input import Inputs
from pocket_pi.web.hardware.light_advice import calibrated_percent
from pocket_pi.web.hardware.live import LiveDevices
from pocket_pi.web.hardware.observations import hardware_observations
from pocket_pi.web.hardware.profile import load_profile
from pocket_pi.web.state import DeskState


class WebSensorTests(unittest.TestCase):
    def make_live_service(self, profile, clock):
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="sensor-test", DEVICE_MODE="live", DEVICE_AUTOSTART=False,
                          DEVICE_PROFILE=profile, DEVICE_CLOCK=clock)
        desk = DeskState()
        self.addCleanup(desk.close)
        register(app, desk)
        return app.test_client(), app.extensions["devices"], desk

    def test_live_adc_preserves_counts_and_y_only_profile_in_both_polarities(self):
        for inverted, percent in ((False, 25600 / 1023), (True, 76700 / 1023)):
            with self.subTest(inverted=inverted):
                profile = load_profile({"adc": {"invert_light": inverted}})
                live = LiveDevices(profile)
                with patch.object(live, "_adc", side_effect=[256, 767]) as read:
                    light, joystick = live._sample("adc", live.parts["adc"], 100)
                self.assertEqual([0, 1], [call.args[1] for call in read.call_args_list])
                self.assertEqual(light, ("light_relative", "light_relative", {"raw": 256, "percent": percent}, 100))
                axes = joystick[2]
                self.assertEqual((None, None, 767), (axes["raw_x"], axes["x"], axes["raw_y"]))
                self.assertGreater(axes["y"], 0)
        self.assertEqual(0, calibrated_percent(1000, 900, 100))
        self.assertEqual(8, calibrated_percent(840, 900, 100))
        self.assertEqual(100, calibrated_percent(0, 900, 100))

    def test_default_wiring_accepts_shared_i2c_and_rejects_pin_or_channel_overlap(self):
        base = {"adc": True, "question_button": True, "joystick_button": True, "dht11": True,
                "keypad": True, "buzzer": {"pins": [12, 13, 19]}, "led": True, "oled": True}
        profile = load_profile({**base, "bh1750": True, "adxl345": True})
        self.assertEqual({(1, 0x3C), (1, 0x23), (1, 0x53)}, {
            (profile[part]["bus"], profile[part]["address"]) for part in ("oled", "bh1750", "adxl345")
        })
        self.assertEqual([None, 1, 0], [profile["adc"][f"{key}_channel"] for key in ("x", "y", "light")])
        for selection, error in (
            ({"keypad": True, "i2s": True}, "i2s overlaps keypad"),
            ({"buzzer": base["buzzer"], "i2s": True}, "i2s overlaps buzzer"),
            ({**base, "reserved_pins": [14]}, "reserved_pins overlaps led"),
            ({**base, "reserved_pins": [2]}, "reserved_pins overlaps I2C1"),
            ({**base, "adc": {"x_channel": 1}}, "channels must be distinct"),
            ({**base, "bh1750": {"address": 0x3C}}, "unsupported I2C address"),
        ):
            with self.subTest(selection=selection), self.assertRaisesRegex(ValueError, error):
                load_profile(selection)

    def test_snapshot_projection_ignores_non_hardware_unready_and_mismatched_samples(self):
        sample = dict(state="ready", source="hardware", type="climate", sample_at=99,
                      data=dict(temperature_c=25.5, humidity_percent=62))
        snapshot = {"climate": sample}
        observations = hardware_observations(snapshot, None)
        self.assertEqual(observations, {
            "temperature": SensorObservation("dht11", "temperature", 25.5, "°C", 99, "hardware", "ready"),
            "humidity": SensorObservation("dht11", "humidity", 62, "%", 99, "hardware", "ready"),
        })
        for override in (dict(source="replay", origin="hardware"), dict(source="simulation"),
                         dict(state="stale"), dict(state="error"), dict(type="light"),
                         dict(sample_at=float("inf"))):
            with self.subTest(override=override):
                self.assertEqual({}, hardware_observations({"climate": {**sample, **override}}, None))
        self.assertEqual({}, hardware_observations({"unrelated": sample}, None))

    def test_live_service_supplies_fresh_calibrated_values_and_expires_each_sensor_type(self):
        now = 100.
        client, service, desk = self.make_live_service(
            {"adc": True, "dht11": True, "bh1750": True, "adxl345": True}, lambda: now)
        self.assertEqual(200, client.post("/api/devices/light-calibration", json={"dark": 900, "bright": 100}).status_code)
        frames = [
            ("light_relative", "light_relative", {"raw": 840, "percent": 82}, now),
            ("climate", "climate", {"temperature_c": 24.5, "humidity_percent": 52}, now - 1),
            ("bh1750", "light", {"lux": 90}, now),
            ("adxl345", "tilt", {"degrees": -30}, now),
        ]
        with patch.object(service.live, "tick", return_value=frames):
            service.tick()
        readings = client.get("/api/devices/status").json["readings"]
        self.assertEqual(readings["light_relative"]["data"], {"raw": 840, "percent": 82})
        self.assertEqual(readings["light_relative"]["calibrated_percent"], 8)
        self.assertEqual({key: item.value for key, item in desk.observations().items()},
                         {"light_relative": 8, "temperature": 24.5, "humidity": 52, "light": 90, "tilt": -30})

        now += 2
        self.assertEqual(set(desk.observations()), {"temperature", "humidity"})
        with patch("pocket_pi.device_facts.time.monotonic", return_value=now):
            self.assertIn("24.5 °C", device_fact_reply("현재 온도는?", "usagi", desk.observations()).text)
        now += 9
        self.assertEqual({}, desk.observations())

    def test_calibrated_darkness_uses_a_new_dwell_after_recalibration(self):
        now = 100.
        client, service, _ = self.make_live_service({"adc": True}, lambda: now)
        client.get("/api/devices/status?foreground=1&client=ldr-test")
        calibration = "/api/devices/light-calibration"

        def sample_at(captured):
            nonlocal now
            now = captured
            frame = ("light_relative", "light_relative", {"raw": 840, "percent": 82}, now)
            with patch.object(service.live, "tick", return_value=[frame]):
                service.tick()

        with patch.object(service, "_show_reaction") as reaction:
            self.assertEqual(200, client.post(calibration, json={"dark": 900, "bright": 100}).status_code)
            sample_at(100)
            now = 100.2
            self.assertEqual(200, client.post(calibration, json={"dark": 930, "bright": 100}).status_code)
            sample_at(now)
            sample_at(100.3)
            reaction.assert_not_called()
            sample_at(100.51)
            reaction.assert_called_once_with(service.lease, "sleepy", now)

    def test_ldr_bands_use_two_thresholds_and_emit_once_per_confirmed_transition(self):
        inputs = Inputs()
        samples = (
            (0, 32, None, None),
            (300, 32, "normal", None),
            (400, 27, "normal", None),
            (650, 28, "normal", None),
            (700, 27, "normal", None),
            (1000, 27, "dark", True),
            (1100, 29, "dark", None),
            (1500, 29, "dark", None),
            (1550, 30, "dark", None),
            (1850, 30, "normal", None),
            (1900, 34, "normal", None),
            (2200, 34, "bright", False),
            (2250, 32, "bright", None),
            (2600, 32, "bright", None),
            (2650, 31, "bright", None),
            (2950, 31, "normal", None),
            (3000, 33, "normal", None),
            (3350, 33, "normal", None),
        )
        for ms, percent, band, event in samples:
            with self.subTest(ms=ms, percent=percent, band=band):
                now = ms / 1000
                self.assertEqual(
                    [] if event is None else [("light_relative", event)],
                    inputs.add("ldr", "light_relative", {"percent": percent}, now,
                               source="simulation", captured=now, metadata={}),
                )
                self.assertEqual(band, inputs.snapshot(now)["ldr"]["light_band"])

    def test_ldr_expiry_breaks_a_pending_transition(self):
        inputs = Inputs()

        def sample(at):
            return inputs.add("ldr", "light_relative", {"percent": 27}, at,
                              source="hardware", captured=at, metadata={})

        self.assertEqual([], sample(100))
        stale = inputs.snapshot(102)["ldr"]
        self.assertEqual("stale", stale["state"])
        self.assertNotIn("light_band", stale)
        self.assertEqual([], sample(102.1))
        self.assertEqual([], sample(102.39))
        self.assertEqual([("light_relative", True)], sample(102.4))

    def test_live_inverted_calibration_delivers_dark_and_bright_actions(self):
        now = 100.
        client, service, _ = self.make_live_service({"adc": True}, lambda: now)
        client.get("/api/devices/status?foreground=1&client=ldr-test")
        self.assertEqual(200, client.post("/api/devices/light-calibration",
                                         json={"dark": 900, "bright": 100}).status_code)
        with patch.object(service, "_react", wraps=service._react) as react:
            # More raw counts here means less light. Neither source percentage is dark.
            for now, raw in ((100, 684), (100.3, 684), (100.4, 628), (100.7, 628)):
                frame = ("light_relative", "light_relative", {"raw": raw, "percent": raw / 1023 * 100}, now)
                with patch.object(service.live, "tick", return_value=[frame]):
                    service.tick()
        self.assertEqual([[("light_relative", True)], [("light_relative", False)]],
                         [call.args[1] for call in react.call_args_list if call.args[1]])
        reading = client.get("/api/devices/status").json["readings"]["light_relative"]
        self.assertEqual(("bright", 34, 628), (reading["light_band"], reading["calibrated_percent"], reading["data"]["raw"]))
