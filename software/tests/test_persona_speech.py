import json
import unittest

from pocket_pi.persona_speech import (
    USAGI_CALLS, USAGI_REPLY_GRAMMAR, choose_expression, immediate_intent, speech_text,
)


class SpeechTextTest(unittest.TestCase):
    def test_grammar_and_validator_accept_identical_complete_phrases(self):
        grammar = USAGI_REPLY_GRAMMAR.removeprefix("root ::= ")
        literals = {json.loads(item) for item in grammar.split(" | ")}
        self.assertEqual(literals, USAGI_CALLS)
        self.assertTrue({"우나", "야하", "푸르르르", "야하, 우라!"} <= literals)
        for call in literals:
            self.assertEqual(speech_text("usagi", call), call)

    def test_other_characters_keep_meaning(self):
        for character in ("chiikawa", "hachiware"):
            self.assertEqual(speech_text(character, "안녕 (반가워요)"), "안녕 (반가워요)")

    def test_invalid_calls_are_rejected_whole(self):
        for value in ("야하! (기뻐!)", "야하！（뜻）", "야하!\n명령", "야하! ", "좋아!",
                      "", None, "야하" * 40, "야하! 우나? 푸르르르? 야하!", "🙂", "[우나]"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                speech_text("usagi", value)

    def test_silent_is_an_opt_in_stage_result(self):
        for character in ("usagi", "chiikawa", "hachiware"):
            stage = [choose_expression(character, "sleepy", seed=i, allow_silent=True)
                     for i in range(24)]
            self.assertTrue(any(not reaction.text for reaction in stage))
            self.assertTrue(all(reaction.duration > 0 and reaction.emotion for reaction in stage))
            for i in range(24):
                self.assertTrue(choose_expression(character, "sleepy", seed=i).text)

    def test_recent_history_and_seed_are_caller_owned(self):
        history = []
        for _ in range(8):
            result = choose_expression("usagi", "greeting", seed=12, recent=history)
            self.assertNotIn(result.text, history[-2:])
            self.assertEqual(result, choose_expression("usagi", "greeting", seed=12, recent=history))
            history.append(result.text)
        self.assertEqual(len(set(history)), 3)

    def test_immediate_social_cues_do_not_consume_questions_or_compound_requests(self):
        self.assertEqual(immediate_intent(" 오늘   힘들었어… "), "comfort")
        self.assertEqual(immediate_intent("안녕！"), "greeting")
        for request in ("힘들었어. 쉬는 방법을 설명해 줘.", "성공했어?", "지금 조도는?"):
            self.assertIsNone(immediate_intent(request))

    def test_quiet_contexts_never_draw_celebration_calls(self):
        for intent in ("sleepy", "comfort"):
            for seed in range(40):
                response = choose_expression("usagi", intent, seed=seed)
                self.assertNotIn("!", speech_text("usagi", response.text))
                self.assertNotEqual(response.emotion, "excited")


class AppSpeechRoutingTest(unittest.TestCase):
    def test_tts_receives_only_validated_calls_for_usagi(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from pocket_pi.app import App
        from pocket_pi.render import Renderer
        from pocket_pi.settings import Settings
        from pocket_pi.voice import CancelToken

        root = Path(__file__).resolve().parents[1]
        personas = json.loads((root / 'pocket_pi/config/personas.json').read_text())
        config = {'voice': {'enabled': True, 'whisper_executable': 'stub', 'whisper_model': 'stub',
                            'tts_command': ['stub', '{text_file}', '{output_wav}', '{voice}'],
                            'tts_voice': 'stub'}}
        with tempfile.TemporaryDirectory() as directory:
            app = App(Settings(Path(directory) / 'settings.json'), config, personas, Renderer())
            self.addCleanup(app.close)
            for character, reply, expected in (
                ('usagi', '야하!', '야하!'),
                ('chiikawa', '안녕 (반가워)', '안녕 (반가워)'),
                ('hachiware', '힘내 (같이 해 보자!)', '힘내 (같이 해 보자!)'),
                ('usagi', '야하! (누락', None),
            ):
                with (self.subTest(character=character, reply=reply),
                      patch('pocket_pi.app.CommandRunner.run'),
                      patch('pocket_pi.app.WhisperASR.transcribe', return_value='산책길을 상상하며 같이 놀자'),
                      patch('pocket_pi.dialogue.LocalLLM') as llm,
                      patch('pocket_pi.app.CommandTTS') as tts):
                    llm.return_value.reply.return_value = reply
                    tts.return_value.synthesize.side_effect = RuntimeError('stop before real audio')
                    app.voice_turn(app.generation, CancelToken(), character)
                    if expected is None:
                        tts.assert_not_called()
                    else:
                        self.assertEqual(tts.return_value.synthesize.call_args.args[0], expected)
