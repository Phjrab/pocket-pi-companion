"""Fresh physical samples and replay expiry at the application boundary."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from pocket_pi.app import App
from pocket_pi.chat_provider import ChatProviderStore
from pocket_pi.device_facts import device_fact_reply
from pocket_pi.peripherals import BreadboardHardware
from pocket_pi.render import Renderer
from pocket_pi.sensor_input import make_replay
from pocket_pi.settings import Settings
from pocket_pi.voice import CancelToken


class ObservationWiringTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.hw = BreadboardHardware({})
        self.app = App(Settings(self.root/'settings.json'), {}, {}, Renderer(),
                       self.hw, ChatProviderStore(self.root/'provider'))
        self.addCleanup(self.app.close)

    def test_snapshot_retains_read_time_and_is_not_poll_time(self):
        now = time.monotonic()
        self.hw._observations['light'] = ('bh1750', 23.5, now)
        cfg = self.app.dialogue_config(voice=True)
        question = '지금 방 조도 센서 값이 얼마야?'
        self.assertIn('23.5 lx', device_fact_reply(question, 'usagi', cfg['observations']).text)
        self.hw._observations['light'] = ('bh1750', 17.0, now - 6)
        self.app.tick()
        fresh_cfg = self.app.dialogue_config(voice=True)
        self.assertNotIn('17', device_fact_reply(question, 'usagi', fresh_cfg['observations']).text)
        self.assertEqual(cfg['observations']['light'], ('bh1750', 23.5, now))

    def test_voice_uses_sample_from_after_transcription(self):
        self.app.config['voice'] = dict(enabled=True, whisper_executable='whisper', whisper_model='sample',
            tts_command=['tts', '{text_file}', '{output_wav}', '{voice}'], tts_voice='ko')
        self.app.personas['usagi'] = {'system_prompt': 'fixture'}
        self.hw._observations['light'] = ('bh1750', 12, time.monotonic())
        cfg = self.app.dialogue_config(voice=True)

        def transcript(*_):
            self.hw._observations['light'] = ('bh1750', 47, time.monotonic())
            return '지금 방의 조도 센서 값이 얼마야?'

        with (patch('pocket_pi.app.CommandRunner.run'),
              patch('pocket_pi.app.WhisperASR.transcribe', side_effect=transcript),
              patch('pocket_pi.app.CommandTTS.synthesize', side_effect=RuntimeError('fixture')) as tts):
            self.app.voice_turn(self.app.generation, CancelToken(), 'usagi', (), cfg)
        self.assertIn('47 lx', tts.call_args.args[0])
        self.assertEqual(cfg['observations']['light'][1], 12)

    def test_replay_light_failure_with_second_device_still_online(self):
        path = self.root/'two-lights.jsonl'
        rows = []
        for device, ms, kind, data in [
                ('other', 0, 'light', {'lux': 75}), ('dark', 100, 'light', {'lux': 3}),
                ('dark', 450, 'light', {'lux': 3}), ('dark', 600, 'status', {'state':'error','reason':'lost'})]:
            rows.append(json.dumps(dict(schema_version=1, session_id='demo', seq=len(rows)+1, t_ms=ms,
                                        source='simulation', type=kind, device_id=device, data=data)))
        path.write_text('\n'.join(rows))
        replay = self.app.sensor_replay = make_replay(path)
        for now, expected in [(10,75), (10.1,75), (10.45,3), (10.6,None)]:
            with patch('pocket_pi.app.time.monotonic', return_value=now):
                self.app.tick()
                self.assertEqual(self.app.state.lux, expected)
                self.assertFalse(self.app.dialogue_config(voice=True)['observations'])
        self.assertIn('other', replay.observations)
        self.assertEqual(self.app.state.mood.value, 'idle')
