"""Configuration preflight only: no audio, models, subprocesses or sockets."""
import copy
import unittest
from unittest.mock import patch

from pocket_pi.voice import CommandTTS, validate_voice_config


class VoiceConfigTests(unittest.TestCase):
    def setUp(self):
        self.voice = {
            "enabled": True, "whisper_executable": "whisper-cli",
            "whisper_model": "/not-installed/model.bin", "tts_voice": "korean-local",
            "tts_command": ["wrapper", "{text_file}", "{output_wav}", "{voice}"],
        }

    def test_disabled_needs_no_models(self):
        self.assertFalse(validate_voice_config({}, {}))
        self.assertFalse(validate_voice_config({"enabled": False}, {}))

    def test_enabled_is_strict_boolean(self):
        for value in ("false", "true", 0, 1, None, [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_voice_config({"enabled": value}, {})

    def test_objects_required(self):
        for voice, audio in ((None, {}), ([], {}), ({}, None), ({}, [])):
            with self.subTest(voice=voice, audio=audio), self.assertRaises(ValueError):
                validate_voice_config(voice, audio)

    def test_valid_defaults_no_io_or_mutation(self):
        original = copy.deepcopy(self.voice)
        with patch("pocket_pi.voice.subprocess.Popen") as process, patch("pocket_pi.voice.http.client.HTTPConnection") as connection:
            self.assertTrue(validate_voice_config(self.voice, {}))
            process.assert_not_called(); connection.assert_not_called()
        self.assertEqual(self.voice, original)

    def test_required_strings(self):
        for key in ("whisper_executable", "whisper_model", "tts_voice", "llm_model"):
            for value in (None, "", "  ", 3, "bad\0value"):
                voice = dict(self.voice, **{key: value})
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    validate_voice_config(voice, {})
        for key in ("whisper_executable", "whisper_model", "tts_voice", "tts_command"):
            voice = dict(self.voice); del voice[key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                validate_voice_config(voice, {})

    def test_command_structure_and_placeholders(self):
        invalid = (None, "tts {text_file}", [], [2], [""],
                   ["tts", "{text_file}", "{output_wav}"],
                   ["tts", "{text_file}", "{output_wav}", "{voice}", "{unknown}"],
                   ["tts", "{text_file.name}", "{output_wav}", "{voice}"],
                   ["tts", "{text_file!r}", "{output_wav}", "{voice}"],
                   ["tts", "{text_file:10}", "{output_wav}", "{voice}"],
                   ["tts", "{text_file}", "{output_wav}", "{voice}", "{"],
                   ["tts", "{{text_file}}", "{output_wav}", "{voice}"])
        for command in invalid:
            with self.subTest(command=command), self.assertRaises(ValueError):
                validate_voice_config(dict(self.voice, tts_command=command), {})
            with self.subTest(adapter_command=command), self.assertRaises(ValueError):
                CommandTTS(command, 'korean-local')

    def test_empty_format_spec_matches_adapter_and_formats_paths(self):
        for container in (list, tuple):
            command = container(['wrapper', '{text_file:}', '{output_wav:}', '{voice:}'])
            # JSON config uses lists; the adapter also retains tuple support.
            self.assertTrue(validate_voice_config(dict(self.voice, tts_command=list(command)), {}))
            tts = CommandTTS(command, 'korean-local')
            values = {'text_file': '/tmp/input.txt', 'output_wav': '/tmp/out.wav', 'voice': tts.voice}
            self.assertEqual([part.format_map(values) for part in tts.command],
                             ['wrapper', '/tmp/input.txt', '/tmp/out.wav', 'korean-local'])

    def test_endpoint_restrictions_and_ipv6(self):
        for endpoint in (None, "", "http://localhost/v1/chat/completions",
                         "http://192.168.1.1/v1/chat/completions",
                         "https://127.0.0.1/v1/chat/completions",
                         "http://127.0.0.1/v1/chat/completions?q=1",
                         "http://user@127.0.0.1/v1/chat/completions",
                         "http://127.0.0.1:0/v1/chat/completions",
                         "http://127.0.0.1:65536/v1/chat/completions",
                         "http://127.0.0.1:\n80/v1/chat/completions"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                validate_voice_config(dict(self.voice, llm_endpoint=endpoint), {})
        self.assertTrue(validate_voice_config(dict(self.voice, llm_endpoint="http://[::1]:8080/v1/chat/completions"), {}))

    def test_audio_types_and_boundaries(self):
        for value in (True, False, 0, 16, 1.5, "5", None):
            with self.subTest(seconds=value), self.assertRaises(ValueError):
                validate_voice_config(self.voice, {"record_seconds": value})
        for value in (1, 15):
            self.assertTrue(validate_voice_config(self.voice, {"record_seconds": value}))
        for key in ("capture_device", "playback_device"):
            for value in (None, "", "  ", 1, "bad\0value"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    validate_voice_config(self.voice, {key: value})
        self.assertTrue(validate_voice_config(self.voice, {"capture_device": "plughw:1,0", "playback_device": "default"}))
