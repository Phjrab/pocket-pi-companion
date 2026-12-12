import unittest

from pocket_pi.web.hardware.climate import ClimateMood, HOLD_SECONDS, INTERVAL_SECONDS
from pocket_pi.web.hardware.input import Inputs


def feed(mood, temperature, humidity, start, seconds, step=3):
    found = []
    now = start
    while now <= start + seconds:
        if result := mood.update(temperature, humidity, now):
            found.append((now, result))
        now += step
    return found


class ClimateMoodTests(unittest.TestCase):
    def test_hot_needs_sixty_seconds_and_fires_once_per_episode(self):
        mood = ClimateMood()
        self.assertEqual(feed(mood, 28, 40, 0, 57), [])
        self.assertEqual(feed(mood, 28, 40, 60, 300), [(60, "hot")])
        # 27.5 is inside the hysteresis band, so the episode continues silently.
        self.assertEqual(feed(mood, 27.5, 40, 363, 900), [])

    def test_short_spike_and_sample_gap_do_not_react(self):
        mood = ClimateMood()
        self.assertEqual(feed(mood, 29, 40, 0, 30), [])
        self.assertEqual(feed(mood, 26, 40, 33, 30), [])
        self.assertEqual(feed(mood, 29, 40, 66, 30), [])
        # A 20 s gap (sensor timed out) restarts the hold.
        self.assertEqual(feed(mood, 29, 40, 116, 45), [])
        self.assertEqual(feed(mood, 29, 40, 164, 20), [(176, "hot")])

    def test_humid_and_cold_thresholds_with_ten_minute_interval(self):
        mood = ClimateMood()
        self.assertEqual(feed(mood, 22, 69, 0, 120), [])
        self.assertEqual(feed(mood, 22, 70, 123, 120), [(183, "humid")])
        # Humidity drops below release, then rises again: still within 10 minutes.
        feed(mood, 22, 60, 246, 30)
        self.assertEqual(feed(mood, 22, 75, 279, 300), [])
        later = feed(mood, 22, 75, 582, 300)
        self.assertEqual(later, [(183 + INTERVAL_SECONDS, "humid")])
        cold = ClimateMood()
        self.assertEqual(feed(cold, 18.5, 40, 0, 120), [])
        self.assertEqual(feed(cold, 18, 40, 123, HOLD_SECONDS), [(183, "cold")])

    def test_inputs_emit_named_climate_action(self):
        inputs = Inputs()
        actions = []
        for second in range(0, 64, 3):
            actions += inputs.add("climate", "climate", dict(temperature_c=17, humidity_percent=40), second,
                                  source="hardware", captured=second, metadata={"seq": second})
        self.assertEqual(actions, [("climate", "cold")])


class ClimateExpressionTests(unittest.TestCase):
    def test_every_character_has_an_authored_climate_reaction(self):
        from pocket_pi.persona_speech import choose_expression, is_usagi_call
        for intent in ("hot", "humid", "cold"):
            for character in ("chiikawa", "hachiware", "usagi"):
                expression = choose_expression(character, intent, seed=1, allow_silent=True)
                self.assertGreater(expression.duration, 0)
                if character == "usagi" and expression.text:
                    self.assertTrue(is_usagi_call(expression.text), expression.text)

    def test_device_service_maps_named_climate_to_its_intent(self):
        from unittest.mock import patch
        from flask import Flask
        from pocket_pi.web.devices import register
        from pocket_pi.web.state import DeskState
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="generated-test-only", DEVICE_MODE="fake", DEVICE_AUTOSTART=False)
        desk = DeskState()
        register(app, desk)
        self.addCleanup(desk.close)
        service = app.extensions["devices"]
        with patch.object(service, "_show_reaction") as show:
            service._react(("sid", 1), [("climate", "humid"), ("climate", None)], 0)
        self.assertEqual([call.args[1] for call in show.call_args_list], ["humid", "comfort"])
