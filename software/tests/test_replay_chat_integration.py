"""Cross-module races using a real replay, real App workers and a delayed model."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from pocket_pi.app import App, ROOT, load_json
from pocket_pi.chat_provider import ChatProviderStore
from pocket_pi.device_facts import device_fact_reply
from pocket_pi.render import Renderer
from pocket_pi.sensor_input import make_replay
from pocket_pi.settings import Settings
from pocket_pi.voice import LocalLLM


class ReplayChatIntegration(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        folder = Path(private.name)
        self.app = App(Settings(folder / 'settings.json'),
                       load_json(ROOT.parent / 'config/hdmi-local-chat.json'),
                       load_json(ROOT / 'config/personas.json'), Renderer(),
                       chat_store=ChatProviderStore(folder / 'provider'))
        self.addCleanup(self.app.close)
        self.app.sensor_replay = make_replay(ROOT.parent / 'examples/sensor-input/demo.jsonl')

    def finish_worker(self):
        self.app.thread.join(3)
        self.assertFalse(self.app.thread.is_alive())
        self.app.tick()

    def test_control_panel_keeps_character_awake_during_replay(self):
        app = self.app
        app.control_panel_open = True
        app.last_input = time.monotonic() - app.settings.values['sleep_seconds'] - 1
        character = app.state.character
        start = time.monotonic()
        with patch('pocket_pi.app.time.monotonic', return_value=start) as clock:
            app.tick()
            clock.return_value = start + 1
            app.tick()
        self.assertFalse(app.sleeping)
        self.assertEqual(app.state.character, character)
        self.assertIsNone(app.state.lux)
        self.assertTrue(app.sensor_replay.observations)

    def test_live_replay_cannot_supply_measured_facts(self):
        app = self.app
        app.tick()
        self.assertTrue(any(o.kind == 'light' for o in app.sensor_replay.observations.values()))
        question = '지금 방의 조도 센서 값이 얼마야?'
        unavailable = device_fact_reply(question, app.state.character)
        self.assertIsNotNone(unavailable)
        with patch.object(LocalLLM, 'reply') as model:
            self.assertTrue(app.submit_text(question))
            self.finish_worker()
            model.assert_not_called()
        self.assertEqual(app.chat_reply, unavailable.text)
        self.assertEqual(app.chat_status, 'ready')

    def test_folded_request_survives_replay_but_explicit_switch_discards_it(self):
        app = self.app
        entered, release = threading.Event(), threading.Event()

        def late_reply(*_):
            entered.set()
            release.wait(3)
            return '야하!'

        start = time.monotonic()
        clock = self.enterContext(patch('pocket_pi.app.time.monotonic', return_value=start))
        with patch.object(LocalLLM, 'reply', late_reply):
            app.chat_panel_open = True
            self.assertTrue(app.submit_text('우리랑 산책하자.'))
            try:
                self.assertTrue(entered.wait(1))
                generation, character = app.generation, app.state.character
                app.chat_panel_open = False
                # Includes right/left joystick, bouncy touch, dark threshold and device error.
                for step in range(0, 5801, 50):
                    clock.return_value = start + step / 1000
                    app.tick()
                    self.assertEqual(app.state.mood.value, 'think')
                    self.assertEqual(app.state.character, character)
                    self.assertEqual(app.generation, generation)
                self.assertNotIn('light_0', app.sensor_replay.observations)
                app.event('next')
                self.assertNotEqual(app.state.character, character)
            finally:
                release.set()
            self.finish_worker()
        self.assertFalse(app.chat_reply)
        self.assertTrue(all(not memory.snapshot() for memory in app.memories.values()))
        self.assertTrue(app.submit_text('안녕'))
        self.finish_worker()
        self.assertTrue(app.memories[app.state.character].snapshot())
        self.assertFalse(app.memories[character].snapshot())
