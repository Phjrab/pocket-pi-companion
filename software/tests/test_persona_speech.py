from functools import lru_cache
from itertools import product
import json
from pathlib import Path
import random
import re
import unittest

from pocket_pi.persona_speech import (
    AUTHORED_USAGI_CALLS, USAGI_REPLY_GRAMMAR, choose_expression, expression_emotion,
    immediate_intent, is_usagi_call, speech_text,
)
from pocket_pi.usagi_calls import CallGrammar

PACKAGE = Path(__file__).resolve().parents[1] / 'pocket_pi'


def expand_gbnf(grammar):
    """Independently expand the emitted finite subset: named rules, sequences, JSON literals."""
    rules = dict(line.split(' ::= ') for line in grammar.splitlines())

    @lru_cache(None)
    def expand(name):
        if name.startswith('"'):
            return {json.loads(name)}
        values = set()
        for alternative in rules[name].split(' | '):
            tokens = re.findall(r'"[^"]*"|[a-z0-9-]+', alternative)
            assert ' '.join(tokens) == alternative
            values.update(''.join(parts) for parts in product(*(expand(token) for token in tokens)))
        return values

    return expand('root')


class SpeechTextTest(unittest.TestCase):
    def test_all_authored_emotions_including_ambiguous_lines_are_preserved(self):
        expressions = json.loads((PACKAGE / 'config/expressions.json').read_text())
        meanings = {}
        for situation in expressions.values():
            for text, _, emotion in situation['usagi']['choices']:
                if text:
                    meanings.setdefault(text, set()).add(emotion)
        self.assertEqual(len(meanings), 15)
        self.assertEqual(set(meanings), AUTHORED_USAGI_CALLS)
        for call, moods in meanings.items():
            self.assertEqual(speech_text("usagi", call), call)
            self.assertEqual(expression_emotion(call), next(iter(moods)) if len(moods) == 1 else None)

    def test_combinations_and_emotions(self):
        for call, mood in [('우라라', 'playful'), ('우라라, 야하?', 'curious'),
                           ('야하! 우나…', 'calm'), ('우나, 우라라!', 'excited'),
                           ('우라라 우나, 야하.', 'happy')]:
            self.assertEqual(speech_text('usagi', call), call)
            self.assertEqual(expression_emotion(call), mood)
        for text in ('하아', '후응!', '야하,우나', '우라!!', '우나  야하', '푸르르르!, 푸르르르!, 푸르르르!'):
            self.assertFalse(is_usagi_call(text))

    def test_generated_language_matches_validator(self):
        language = expand_gbnf(USAGI_REPLY_GRAMMAR)
        self.assertTrue(AUTHORED_USAGI_CALLS <= language)
        self.assertTrue(all(map(is_usagi_call, language)))
        rng = random.Random(42)
        words = ['우나', '야하', '우라', '푸르르르', '우라라', '후응', '가짜']
        hits = 0
        for _ in range(3000):
            sep = rng.choice([' ', ', ', ', ', ',', '  ', ''])
            phrase = sep.join(rng.choice(words) + rng.choice(['', '!', '?', '…', '.', '!!'])
                              for _ in range(rng.randint(1, 4)))
            self.assertEqual(is_usagi_call(phrase), phrase in language, phrase)
            hits += phrase in language
        self.assertTrue(0 < hits < 3000)

    def test_vocabulary_controls_emotions_endings_and_both_length_limits(self):
        vocab = json.loads((PACKAGE / 'config/usagi_vocab.json').read_text())
        stage = (PACKAGE / 'web/static/characters/stage.mjs').read_text().split('const emotions = new Set([')[1].split(']);')[0]
        palette = set(re.findall(r'"([a-z]+)"', stage))
        self.assertTrue({row['emotion'] for row in vocab['calls']} <= palette)
        self.assertTrue(set(vocab['ending_emotions'].values()) - {None} <= palette)
        vocab['max_chars'] = 6
        vocab['calls'][0]['endings'] = '?'
        grammar = CallGrammar(vocab)
        language = expand_gbnf(grammar.gbnf)
        self.assertIn('우나, 우나', language)
        self.assertNotIn('우나!', language)
        self.assertNotIn('우나, 우나?', language)
        self.assertIsNone(grammar.match('우나, 우나?'))
        self.assertTrue(all(grammar.match(text) for text in language))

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
                ('usagi', '우라라, 우나?', '우라라, 우나?'),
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
