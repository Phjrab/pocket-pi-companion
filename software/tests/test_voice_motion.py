"""Voice transcripts enter dialogue, while gestures retain their own timing."""
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from pocket_pi.app import App
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import CHARACTERS, Mood
from pocket_pi.voice import CancelToken


class VoiceMotionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = Settings(Path(folder.name) / 'settings.json')
        settings.update(character='chiikawa', sleep_seconds=0)
        voice = {
            'enabled': True, 'whisper_executable': 'stub', 'whisper_model': 'stub',
            'tts_command': ['stub', '{text_file}', '{output_wav}', '{voice}'], 'tts_voice': 'stub',
        }
        personas = {character: {'system_prompt': character} for character in CHARACTERS}
        self.app = App(settings, {'voice': voice}, personas, Renderer())
        self.addCleanup(self.app.close)

    def test_asr_cleaning_phrase_goes_through_dialogue_without_locking_touch(self):
        transcript = '청소해줘'
        reply = '먼저 주변에 떨어진 물건부터 정리해 보자.'
        original_emit = self.app.emit

        def emit(event, value, generation):
            original_emit(event, value, generation)
            if event == 'audio_on':
                value.set()  # In production the Tk event loop acknowledges playback.

        def run(argv, *args, on_started=None, **kwargs):
            if on_started is not None:
                on_started()

        def synthesize(text, path, token):
            with wave.open(str(path), 'wb') as audio:
                audio.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                audio.writeframes(b'\x00\x00' * 32)

        with (
            patch('pocket_pi.app.CommandRunner.run', side_effect=run) as command,
            patch('pocket_pi.app.WhisperASR.transcribe', return_value=transcript) as asr,
            patch('pocket_pi.dialogue.LocalLLM') as llm,
            patch('pocket_pi.app.CommandTTS.synthesize', side_effect=synthesize) as tts,
            patch.object(self.app, 'emit', side_effect=emit),
        ):
            llm.return_value.reply.return_value = reply
            token = CancelToken()
            self.app.voice_turn(self.app.generation, token, 'chiikawa')
            asr.assert_called_once()
            llm.return_value.reply.assert_called_once_with(transcript, token)
            tts.assert_called_once()
            self.assertEqual([call.args[0][0] for call in command.call_args_list], ['arecord', 'aplay'])
        self.app.tick()
        self.assertEqual(self.app.state.mood, Mood.IDLE)
        self.assertEqual(self.app.state.emotion, 'neutral')
        self.assertEqual(self.app.clean_until, 0)
        self.assertEqual(self.app.memories['chiikawa'].snapshot(), (('user', transcript), ('assistant', reply)))
        self.app.event('tap', (150, 100))
        self.assertEqual(self.app.state.emotion, 'happy')

    def test_asr_failure_stops_before_model_and_does_not_lock_touch(self):
        with (
            patch('pocket_pi.app.CommandRunner.run') as command,
            patch('pocket_pi.app.WhisperASR.transcribe', side_effect=ValueError('ASR failed')) as asr,
            patch('pocket_pi.dialogue.LocalLLM') as llm,
        ):
            self.app.voice_turn(self.app.generation, CancelToken(), 'chiikawa')
            asr.assert_called_once()
            command.assert_called_once()
            llm.assert_not_called()
        self.app.tick()
        self.assertEqual(self.app.state.mood, Mood.ERROR)
        self.assertEqual(self.app.state.message, 'ASR failed')
        self.assertEqual(self.app.clean_until, 0)

    def test_cancel_discards_queued_voice_result_for_old_generation(self):
        self.app.token = CancelToken()
        generation = self.app.generation
        self.app.emit('speak', 'late audio', generation)
        self.app.emit('completed_turn', ('chiikawa', 'old input', 'old reply'), generation)
        self.app.cancel()
        self.app.tick()
        self.assertTrue(self.app.token.is_cancelled())
        self.assertEqual(self.app.state.mood, Mood.IDLE)
        self.assertEqual(self.app.memories['chiikawa'].snapshot(), ())

    def test_voice_queue_ignores_other_character_duplicate_and_stale_turns(self):
        generation = self.app.generation
        self.app.emit('completed_turn', ('hachiware', 'mismatched', 'ignored'), generation)
        self.app.emit('completed_turn', ('chiikawa', 'question', 'reply'), generation)
        self.app.emit('completed_turn', ('chiikawa', 'duplicate', 'ignored'), generation)
        self.app.tick()
        self.assertEqual(self.app.memories['hachiware'].snapshot(), ())
        self.assertEqual(self.app.memories['chiikawa'].snapshot(), (('user', 'question'), ('assistant', 'reply')))

        self.app.settings.update(character='hachiware')
        self.app.apply_settings()
        self.assertGreater(self.app.generation, generation)
        self.app.emit('completed_turn', ('hachiware', 'stale', 'ignored'), generation)
        self.app.tick()
        self.assertEqual(self.app.memories['hachiware'].snapshot(), ())

    def test_gesture_priority_and_cooldown_are_independent_of_assets(self):
        self.assertTrue(self.app.react('doubletap', 100))
        end = self.app.state.emotion_until
        self.assertFalse(self.app.react('tap', 101))
        self.assertEqual(self.app.state.emotion, 'surprised')
        self.assertEqual(self.app.state.emotion_until, end)
        self.app.state.tick(105)
        self.assertTrue(self.app.react('tap', 105))
        self.assertEqual(self.app.state.emotion, 'happy')

    def test_gesture_repeat_does_not_restart_animation_clock(self):
        self.assertTrue(self.app.react('pet', 100))
        end = self.app.state.emotion_until
        self.assertFalse(self.app.react('pet', 100.5))
        self.assertFalse(self.app.react('pet', 102))
        self.assertEqual(self.app.state.emotion_until, end)
        with (
            patch('pocket_pi.app.time.monotonic', return_value=100.25),
            patch.object(self.app.renderer, 'draw', wraps=self.app.renderer.draw) as draw,
        ):
            self.app.frame(999)
            self.assertEqual(draw.call_args.args[1], 0.25)
        self.app.state.tick(105)
        self.assertEqual(self.app.state.emotion, 'neutral')
