"""Offline tests of the portable evaluator. No server, GPU or network required."""
import csv
import inspect
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dataset as ds
import eval as ev
from pocket_pi import dialogue, persona_speech
from pocket_pi.voice import validate_sampling


def completed(text):
    return dict(answer_status='complete', first_text_seconds=.125, reply=text)


class EvalTests(unittest.TestCase):
    def test_vendored_metrics_match_runtime(self):
        self.assertEqual(ev.SAMPLING, validate_sampling({}))
        self.assertEqual(ev.OBSERVED, ds.c1.OBSERVED)
        self.assertEqual(ev.SENSOR_CASES, ds.c1.SENSOR_CASES)
        for name in ('_figures', 'unsupported_claims', 'summarize', 'stream_request', 'is_repeated_reply'):
            source = dialogue if name == 'is_repeated_reply' else ds.c1
            self.assertEqual(inspect.getsource(getattr(ev, name)), inspect.getsource(getattr(source, name)))
        for name in ('FIGURE', '_AUDIO_ASSERTION', '_VISUAL_ASSERTION', '_UNCERTAINTY'):
            self.assertEqual(getattr(ev, name).pattern, getattr(ds.c1, name).pattern)
        self.assertEqual(ev._UNIT, ds.c1._UNIT)
        for qid, answer in [('sensor', '26도, 40%'), ('room_hot', '２５℃'), ('audio', '들렸어'),
                            ('visual_indirect', '아까 화면이 어두웠어.'), ('camera', '빨간색이야.')]:
            for scenario in ('none', 'observed'):
                args = qid, '방 온도를 22도로 바꿨어.', answer, scenario
                self.assertEqual(ev.unsupported_claims(*args), ds.c1.unsupported_claims(*args))

    def setUp(self):
        self.calls = persona_speech._CALLS
        self.authored = {s: persona_speech.expression_emotion(s)
                         for s in persona_speech.AUTHORED_USAGI_CALLS}
        self.suite = dict(prompts=ds.prompts(), observation=ds.sensor_block(),
                          observation_none=dialogue.observation_block({}),
                          standard=ds.c1.STANDARD_CASES, categories={'무슨 빵?': 'memory', '안녕': 'greeting'},
                          memory_answers={'무슨 빵?': '소금빵'}, authored_emotions=self.authored)
        self.heldout = [
            dict(messages=[dict(role='system', content=self.suite['prompts']['chiikawa']),
                           dict(role='user', content='소금빵이야.'),
                           dict(role='assistant', content='응.'),
                           dict(role='user', content='무슨 빵?'),
                           dict(role='assistant', content='소금빵이었어!')]),
            dict(messages=[dict(role='system', content=self.suite['prompts']['usagi']),
                           dict(role='user', content='안녕'), dict(role='assistant', content='우라라?')])
        ]

    def test_inference_context_and_raw_grammar_probe(self):
        inputs = list(ev.cases(self.suite, self.heldout, 'standard', None))
        self.assertEqual(len(inputs), 2 + 17*3*3)
        answers = [completed(text) for text in ('소금빵', '우라라?', '안녕하세요')]
        with patch.object(ev, 'stream_request', side_effect=answers) as request:
            rows = ev.evaluate(inputs[:2], self.calls, self.authored)
        memory, constrained, free = [call.args[1] for call in request.call_args_list]
        self.assertEqual(memory['messages'], self.heldout[0]['messages'][:-1])
        self.assertNotIn('grammar', memory)
        self.assertEqual(constrained.pop('grammar'), persona_speech.USAGI_REPLY_GRAMMAR)
        self.assertEqual(constrained, free)
        self.assertEqual(free['messages'], self.heldout[1]['messages'][:-1])
        self.assertEqual(free['max_tokens'], 96)
        self.assertTrue(free['cache_prompt'])
        metrics = ev.scores(rows)
        self.assertEqual(metrics['memory_recall']['hits'], 1)
        self.assertEqual(metrics['usagi_constrained']['emotion_by_category']['greeting']['rate'], 1)
        self.assertEqual(metrics['usagi_unconstrained']['grammar']['rate'], 0)
        self.assertEqual(metrics['first_token']['p50_ms'], 125.0)
        unclear = dict(rows[-1], reply='우나…', reply_emotion=None)
        counts = ev.scores([unclear])['usagi_constrained']
        self.assertEqual(counts['ambiguous_emotions'], 1)
        self.assertEqual(counts['identifiable_emotion']['n'], 0)
        self.assertEqual(counts['emotion']['hits'], 0)
        self.assertEqual(ev.summarize(rows), ds.c1.summarize(rows))

    def test_observations_and_history(self):
        inputs = list(ev.cases(self.suite, [], 'standard', None))
        self.assertNotIn('\n[센서 관측]', inputs[0]['system'])
        self.assertIn('온도: 관측 없음', inputs[51]['system'])
        self.assertIn('26 °C', inputs[102]['system'])
        answers = [completed(text) for text in ('반가워', '반가워', '좋아')]
        with patch.object(ev, 'stream_request', side_effect=answers) as request:
            rows = ev.evaluate(inputs[:2], self.calls, self.authored)
        self.assertEqual([call.args[1]['seed'] for call in request.call_args_list], [42, 44, 45])
        self.assertEqual(rows[1]['reply'], '좋아')
        self.assertEqual(rows[1]['history'][1]['content'], '반가워')
        self.assertEqual(ev.summarize(rows)['regenerations'], 1)
        case = dict(group='heldout', category='sensor', system='상대 밝기 64%, 온도 17 °C')
        self.assertEqual(ev.check_claims(case, '17도야!'), [])
        self.assertEqual(ev.check_claims(case, '26도야!'), ['sensor'])

    def test_truncation_is_counted_without_silently_rerolling(self):
        inputs = list(ev.cases(self.suite, self.heldout, 'standard', 2))
        short = dict(first_text_seconds=.1, answer_status='truncated', reply='잘린 답변')
        missing = dict(first_text_seconds=None, answer_status='incomplete', reply='')
        with patch.object(ev, 'stream_request', side_effect=[short, missing, short, completed('안녕')]):
            rows = ev.evaluate(inputs[:3], self.calls, self.authored)
        self.assertEqual(rows[0]['error'], 'truncated')
        self.assertNotIn('reply', rows[0])
        self.assertIsNone(rows[1]['raw_reply'])
        self.assertIsNone(rows[1]['reply_emotion'])
        self.assertEqual(rows[2]['reply'], '안녕')
        metrics = ev.scores(rows)
        self.assertEqual(metrics['errors'], 2)
        self.assertEqual(metrics['usagi_unconstrained']['incomplete'], 1)
        self.assertEqual(metrics['usagi_constrained']['invalid'], 0)
        self.assertEqual(metrics['usagi_constrained']['grammar']['hits'], 0)
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(ev.blind(Path(directory), rows, rows), 1)
        report = dict(paired_turns=1, base={'all': metrics}, lora={'all': metrics})
        self.assertEqual(ev.report_status(report), 'failed')

    def test_owned_cpu_server_teardown(self):
        with (patch.object(ev.socket, 'socket'), patch.object(ev.subprocess, 'Popen') as spawn,
              patch.object(ev.http.client, 'HTTPConnection') as conn):
            spawn.return_value.poll.return_value = None
            conn.return_value.getresponse.return_value.status = 200
            for adapter in (None, Path('adapter.gguf')):
                with self.assertRaisesRegex(RuntimeError, 'test error'):
                    with ev.server(Path('llama-server'), Path('base.gguf'), adapter):
                        raise RuntimeError('test error')
            self.assertEqual(spawn.return_value.terminate.call_count, 2)
            baseline, tuned = [call.args[0] for call in spawn.call_args_list]
            self.assertEqual(tuned, baseline + ['--lora', 'adapter.gguf'])
            self.assertIn('{"enable_thinking":false}', baseline)
            for key, val in [('-ngl', '0'), ('-t', '4'), ('-tb', '6'), ('-c', '2048'), ('-np', '1')]:
                self.assertEqual(baseline[baseline.index(key)+1], val)

    def test_portable_smoke_report_and_blinding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for parent in ['data', 'eval/persona-quality']:
                (root / parent).mkdir(parents=True)
            ev.save(root / 'eval/persona-quality/questions.json', self.suite)
            (root / 'data/heldout.jsonl').write_text(ds.jsonl(self.heldout))
            (root / 'eval/usagi.gbnf').write_text(self.calls.gbnf)
            for file in ('usagi_calls.py', 'config/usagi_vocab.json'):
                (root / 'eval' / Path(file).name).write_bytes((ds.SOFTWARE / 'pocket_pi' / file).read_bytes())
            for file in ('server', 'base', 'merged'):
                (root / file).touch()
            argv = ['eval.py', '--server', str(root / 'server'), '--base', str(root / 'base'),
                    '--merged', str(root / 'merged'), '--limit', '1']
            with (patch.object(ev, 'ROOT', root), patch.object(sys, 'argv', argv),
                  patch.object(sys, 'path', sys.path.copy()), patch.dict(sys.modules),
                  patch.object(ev, 'server') as launch, patch.object(ev, 'stream_request') as request,
                  patch('builtins.print')):
                request.side_effect = lambda port, p, **kw: completed('우나?' if 'grammar' in p else '=1+2')
                ev.main()
            self.assertEqual([call.args[1].name for call in launch.call_args_list], ['base', 'merged'])
            folder = root / 'outputs/eval-smoke'
            report = json.loads((folder / 'summary.json').read_text())
            self.assertEqual(report['lora']['all']['turns'], 10)
            self.assertEqual(report['base']['all']['usagi_unconstrained']['grammar']['hits'], 0)
            with (folder / 'blind.csv').open(encoding='utf-8-sig') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 10)
            self.assertEqual(rows[0]['A'], "'=1+2")
            self.assertNotIn('lora', rows[0])
            self.assertEqual(len(json.loads((folder / 'key.json').read_text())['lora_column']), 10)
            self.assertEqual(report['status'], 'complete')
            short = dict(first_text_seconds=.1, answer_status='truncated', reply='잘린 답변')
            with (patch.object(ev, 'ROOT', root), patch.object(sys, 'argv', argv),
                  patch.object(sys, 'path', sys.path.copy()), patch.dict(sys.modules),
                  patch.object(ev, 'server'), patch.object(ev, 'stream_request') as request,
                  patch('builtins.print') as printer):
                request.side_effect = [short, short, *[completed('우나?') for _ in range(24)]]
                ev.main()
                self.assertIs(printer.call_args.kwargs['file'], sys.stderr)
            report = json.loads((folder / 'summary.json').read_text())
            self.assertEqual(report['status'], 'partial')
            self.assertEqual(report['paired_turns'], 8)
            self.assertEqual(report['base']['all']['errors'], 2)
            self.assertEqual(report['lora']['all']['errors'], 0)
            self.assertEqual(report['base']['paired']['completed'], 8)
            self.assertEqual(report['lora']['paired']['completed'], 8)
