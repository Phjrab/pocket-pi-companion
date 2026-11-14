import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pocket_pi.app import App
from pocket_pi.settings import Settings
from pocket_pi.render import Renderer
from pocket_pi.state import Mood
from pocket_pi.intents import animation_intent
from pocket_pi.voice import CancelToken
ASSETS=Path(__file__).resolve().parents[1]/'assets/private_characters'
class VoiceMotion(unittest.TestCase):
    def app(self,d):
        s=Settings(Path(d)/'settings');s.update(character='speaki')
        voice={'enabled':True,'whisper_executable':'stub','whisper_model':'stub',
               'tts_command':['stub','{text_file}','{output_wav}','{voice}'],'tts_voice':'stub'}
        return App(s,{'voice':voice},{c:{'system_prompt':'test'} for c in ('usagi','chiikawa','speaki')},Renderer(ASSETS))
    def test_exact_intents(self):
        for text in ('청소해줘','닦아 줘!','스핔이 청소해','스피키 바닥 닦아줘'):self.assertEqual(animation_intent(text),'cleaning')
        for text in ('청소하지마','청소가 뭐야','청소해줘 그리고 종료해','"청소해줘"라고 말했어','rm -rf /','a'*100,None):self.assertIsNone(animation_intent(text))
    def test_injected_asr_routes_before_llm_without_touch_lock(self):
        with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.CommandRunner.run'),patch('pocket_pi.app.WhisperASR.transcribe',return_value='청소해줘'),patch('pocket_pi.app.LocalLLM') as llm:
            a=self.app(d);a.voice_turn(a.generation,CancelToken(),'speaki');a.tick()
            self.assertEqual(a.state.emotion,'cleaning');self.assertEqual(a.clean_until,0);llm.assert_not_called()
            end=a.state.emotion_until;a.state.tick(end+.1);self.assertEqual(a.state.emotion,'neutral');self.assertEqual(a.state.mood,Mood.IDLE)
    def test_cancel_character_mismatch_and_recognition_failure(self):
        with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.CommandRunner.run'),patch('pocket_pi.app.WhisperASR.transcribe',return_value='닦아줘'):
            a=self.app(d);a.state.react('happy',0);a.emit('user_intent',('chiikawa','닦아줘'),a.generation);a.tick();self.assertNotEqual(a.state.emotion,'cleaning')
            a.voice_turn(a.generation,CancelToken(),'speaki');a.cancel();a.tick();self.assertEqual(a.state.emotion,'neutral')
            with patch('pocket_pi.app.WhisperASR.transcribe',side_effect=ValueError('ASR failed')) as asr:
                a.voice_turn(a.generation,CancelToken(),'speaki');a.tick();self.assertEqual(a.state.mood,Mood.ERROR);self.assertNotEqual(a.state.emotion,'cleaning')
                asr.assert_called_once();self.assertEqual(a.state.message,'ASR failed')
    def test_no_asset_cooldown_priority(self):
        with tempfile.TemporaryDirectory() as d:
            a=self.app(d);a.handle_text('청소해줘',100);end=a.state.emotion_until
            self.assertFalse(a.handle_text('청소해줘',101));self.assertEqual(a.state.emotion_until,end)
            self.assertFalse(a.react('tap',101));self.assertEqual(a.state.emotion,'cleaning')
            a.cancel();a.renderer=Renderer();self.assertFalse(a.handle_text('청소해줘',200));self.assertEqual(a.clean_until,0)
    def test_gesture_repeat_and_animation_clock(self):
        with tempfile.TemporaryDirectory() as d:
            a=self.app(d);self.assertTrue(a.react('pet',100));end=a.state.emotion_until
            self.assertFalse(a.react('pet',100.5));self.assertFalse(a.react('pet',102));self.assertEqual(a.state.emotion_until,end)
            with patch('pocket_pi.app.time.monotonic',return_value=100.25),patch.object(a.renderer,'draw',wraps=a.renderer.draw) as draw:
                a.frame(999);self.assertEqual(draw.call_args.args[1],.25)
            a.state.tick(105);self.assertEqual(a.state.emotion,'neutral')

    def test_queue_duplicate_and_mismatch_preserve_reaction(self):
        with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.time.monotonic',return_value=100) as clock:
            a=self.app(d);a.emit('user_intent',('speaki','청소해줘'),a.generation);a.tick();end=a.state.emotion_until
            clock.return_value=101;a.emit('user_intent',('speaki','청소해줘'),a.generation);a.tick();self.assertEqual(a.state.emotion_until,end)
            a.emit('user_intent',('chiikawa','청소해줘'),a.generation);a.tick();self.assertEqual(a.state.emotion,'cleaning')
            old=a.generation;a.settings.update(character='usagi');a.apply_settings();self.assertGreater(a.generation,old)
    def test_unsupported_request_keeps_llm_path(self):
        with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.CommandRunner.run'),patch('pocket_pi.app.WhisperASR.transcribe',return_value='청소해줘'),patch('pocket_pi.app.LocalLLM') as llm:
            llm.return_value.reply.side_effect=ValueError('stop after verifying LLM route')
            a=self.app(d);a.voice_turn(a.generation,CancelToken(),'usagi');llm.return_value.reply.assert_called_once()
            llm.reset_mock();a.renderer=Renderer();a.voice_turn(a.generation,CancelToken(),'speaki');llm.return_value.reply.assert_called_once()
    def test_captured_character_asset_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            a=self.app(d);a.settings.update(character='usagi');a.apply_settings()
            self.assertIn('cleaning',a.available_motions('speaki'));self.assertNotIn('cleaning',a.available_motions('usagi'))
