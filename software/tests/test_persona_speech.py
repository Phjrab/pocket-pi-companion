import unittest
from pocket_pi.persona_speech import speech_text

class SpeechTextTest(unittest.TestCase):
    def test_usagi_display_kept_speech_stripped(self):
        reply='야하! (좋아, 같이 해보자!)'
        self.assertEqual(speech_text('usagi',reply),'야하!')
        self.assertEqual(reply,'야하! (좋아, 같이 해보자!)')
    def test_combinations(self):
        self.assertEqual(speech_text('usagi',' 야하, 우라! (하나씩 확인하자.) '),'야하, 우라!')
    def test_other_characters_unchanged(self):
        for c in ('chiikawa','speaki','hachiware','kurimanju'):
            self.assertEqual(speech_text(c,'안녕 (반가워요)'),'안녕 (반가워요)')
    def test_malformed_fails_before_tts(self):
        for text in ('야하!', '야하! (누락', '야하! 누락)', '(의미만)', '  (의미)',
                     '야하! ()', '야하! ( )', '야하! ((의미))', '야하! (뜻) 후문',
                     '야하! （뜻）', '', None, '좋아! (뜻)', '!!! (뜻)'):
            with self.subTest(text=text),self.assertRaises(ValueError):
                speech_text('usagi',text)

class AppSpeechRoutingTest(unittest.TestCase):
    def test_tts_receives_only_usagi_calls(self):
        import json, tempfile
        from pathlib import Path
        from unittest.mock import patch
        from pocket_pi.app import App
        from pocket_pi.render import Renderer
        from pocket_pi.settings import Settings
        from pocket_pi.voice import CancelToken
        root=Path(__file__).resolve().parents[1]
        personas=json.loads((root/'pocket_pi/config/personas.json').read_text())
        with tempfile.TemporaryDirectory() as d:
            app=App(Settings(Path(d)/'settings.json'),{'voice':{'enabled':True,
                'whisper_executable':'stub','whisper_model':'stub',
                'tts_command':['stub','{text_file}','{output_wav}','{voice}'],'tts_voice':'stub'}},personas,Renderer())
            self.addCleanup(app.close)
            for c,reply,expected in [('usagi','야하! (좋아!)','야하!'),
                                      ('chiikawa','안녕 (반가워)','안녕 (반가워)'),
                                      ('speaki','네, 네!','네, 네!'),
                                      ('usagi','야하! (누락',None)]:
                with self.subTest(character=c,reply=reply),patch('pocket_pi.app.CommandRunner.run'), \
                     patch('pocket_pi.app.WhisperASR.transcribe',return_value='안녕'), \
                     patch('pocket_pi.app.LocalLLM') as llm,patch('pocket_pi.app.CommandTTS') as tts:
                    llm.return_value.reply.return_value=reply
                    tts.return_value.synthesize.side_effect=RuntimeError('stop before real audio')
                    app.voice_turn(app.generation,CancelToken(),c)
                    if expected is None:tts.assert_not_called()
                    else:self.assertEqual(tts.return_value.synthesize.call_args.args[0],expected)
