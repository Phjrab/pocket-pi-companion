import time
import unittest
from unittest.mock import patch

from pocket_pi import dialogue
from pocket_pi.device_facts import OBSERVATION_BLOCK_RULE, SensorObservation, observation_block
from pocket_pi.voice import CancelToken, validate_text_chat_config


def reading(kind, value, unit, age, device="dht11", **change):
    fields = dict(device=device, kind=kind, value=value, unit=unit, captured_at=100 - age,
                  source="hardware", status="ready")
    fields.update(change)
    return SensorObservation(**fields)


class ObservationBlockTests(unittest.TestCase):
    def test_fresh_values_are_listed_and_missing_or_stale_read_no_observation(self):
        block = observation_block({
            "temperature": reading("temperature", 24.5, "°C", 3),
            "humidity": reading("humidity", 55, "%", 13),
            "tilt": reading("tilt", 3, "°", 1, device="adxl345", source="replay"),
        }, now=100)
        self.assertEqual(block.splitlines(), [
            OBSERVATION_BLOCK_RULE, "[센서 관측]",
            "- 온도: 24.5 °C (dht11, 3초 전)", "- 습도: 관측 없음", "- 상대 밝기: 관측 없음",
            "- 기울기: 관측 없음",
        ])
        self.assertEqual(observation_block(None, now=100).count("관측 없음"), 4)

    def test_block_is_opt_in_and_skipped_for_explanations(self):
        prompts = []

        class Fake:
            def __init__(self, **options):
                prompts.append(options["system_prompt"])

            def reply(self, text, token):
                return "그렇구나."

        cfg = dict(provider="local", endpoint="http://127.0.0.1:18080/v1/chat/completions", timeout=5,
                   max_tokens=32, observations={"temperature": reading("temperature", 26, "°C", 1,
                                                                       captured_at=time.monotonic() - 1)})
        with patch.object(dialogue, "LocalLLM", Fake):
            dialogue.reply("오늘 방 좀 덥지 않아?", CancelToken(), "hachiware", (), "PERSONA", cfg)
            dialogue.reply("오늘 방 좀 덥지 않아?", CancelToken(), "hachiware", (), "PERSONA",
                           dict(cfg, sensor_block=True))
        self.assertEqual(prompts[0], "PERSONA")
        self.assertTrue(prompts[1].startswith("PERSONA\n" + OBSERVATION_BLOCK_RULE))
        self.assertIn("- 온도: 26 °C (dht11, 1초 전)", prompts[1])

    def test_config_flag_must_be_boolean(self):
        base = dict(enabled=True, endpoint="http://127.0.0.1:18080/v1/chat/completions", timeout=5, max_tokens=32)
        self.assertTrue(validate_text_chat_config(dict(base, sensor_block=True)))
        with self.assertRaises(ValueError):
            validate_text_chat_config(dict(base, sensor_block="yes"))
