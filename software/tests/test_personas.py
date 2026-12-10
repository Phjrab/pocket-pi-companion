"""Preset data and existing selection-to-local-request integration (no model/hardware)."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pocket_pi.app import App
from pocket_pi.dialogue import persona_prompt
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.voice import CancelToken, LocalLLM

ROOT = Path(__file__).resolve().parents[1]
CHARACTERS = ('chiikawa', 'hachiware', 'usagi')


class PersonaTests(unittest.TestCase):
    def setUp(self):
        self.personas = json.loads((ROOT / 'pocket_pi/config/personas.json').read_text())

    def test_packaged_and_editable_defaults_identical(self):
        self.assertEqual((ROOT / 'config/personas.json').read_bytes(),
                         (ROOT / 'pocket_pi/config/personas.json').read_bytes())

    def test_compact_distinct_source_labeled_adaptations(self):
        prompts = []
        for character in CHARACTERS:
            p = self.personas[character]
            self.assertIs(p['stage_expressions'], True)
            prompt = persona_prompt(self.personas, character)
            prompts.append(prompt)
            self.assertLessEqual(len(prompt.encode('utf-8')), 4096)
            self.assertEqual(prompt.count(self.personas['common_system_prompt']), 1)
            lines = p['system_prompt'].splitlines()
            self.assertTrue(all(line.endswith('.') for line in lines[1:4]))
            self.assertEqual(len(lines[4].removeprefix('말버릇: ').split(', ')), 3)
            self.assertEqual(sum(line.startswith('예시: ') for line in lines), 2)
            self.assertFalse(p['device_adaptation']['canonical_dialogue'])
            self.assertTrue(p['device_adaptation']['examples_are_authored'])
            self.assertEqual(set(p['emotion_map']), {'tap','doubletap','longpress','pet','tilt','dark'})
        self.assertEqual(len(set(prompts)), len(CHARACTERS))
        self.assertEqual(set(self.personas) - {'notice', 'common_system_prompt'}, set(CHARACTERS))

    def test_only_selected_prompt_enters_system_message(self):
        for character in CHARACTERS:
            with self.subTest(character=character):
                response = Mock(status=200)
                response.read.return_value = json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'반가워요.'}}]}).encode()
                connection = Mock()
                connection.getresponse.return_value = response
                prompt = persona_prompt(self.personas, character)
                llm = LocalLLM(system_prompt=prompt,
                               connection_factory=Mock(return_value=connection))
                llm.reply('안녕', CancelToken())
                payload = json.loads(connection.request.call_args.args[2])
                self.assertEqual(payload['messages'], [
                    {'role':'system','content':prompt},
                    {'role':'user','content':'안녕'}])
                self.assertEqual(payload['max_tokens'], 160)
                self.assertNotIn('https://', payload['messages'][0]['content'])

    def test_character_switch_passes_actual_preset_and_isolated_history(self):
        with tempfile.TemporaryDirectory() as d:
            app = App(Settings(Path(d)/'settings.json'),
                      {'voice':{'enabled':True,'whisper_executable':'stub','whisper_model':'stub','tts_command':['stub','{text_file}','{output_wav}','{voice}'],'tts_voice':'stub'}},
                      self.personas, Renderer())
            self.addCleanup(app.close)
            app.memories['usagi'].remember('private usagi turn','reply')
            for character in CHARACTERS:
                app.settings.update(character=character)
                app.apply_settings()
                self.assertEqual(app.state.character, character)
                with patch('pocket_pi.app.CommandRunner.run'), \
                     patch('pocket_pi.app.WhisperASR.transcribe', return_value='산책길을 상상하며 같이 놀자'), \
                     patch('pocket_pi.dialogue.LocalLLM') as llm:
                    # Stop after LLM selection; no TTS/audio/device operations.
                    llm.return_value.reply.side_effect = RuntimeError('test stops before TTS')
                    app.voice_turn(app.generation, CancelToken(), character,
                                   app.memories[character].snapshot())
                    self.assertEqual(llm.call_args.kwargs['system_prompt'],
                                     persona_prompt(self.personas, character))
                    self.assertEqual(llm.call_args.kwargs['history'],
                                     (('user','private usagi turn'),('assistant','reply'))
                                     if character=='usagi' else ())


if __name__ == '__main__':
    unittest.main()
