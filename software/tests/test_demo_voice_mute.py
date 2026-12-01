import unittest
from unittest.mock import Mock, patch

from pocket_pi.voice import CancelToken
from pocket_pi.web.companion_voice import LocalVoice, run_voice


class DemoVoiceMuteTests(unittest.TestCase):
    def test_muted_turn_keeps_text_reply_without_touching_audio_output(self):
        voice = LocalVoice({
            "whisper_executable": "whisper-cli",
            "whisper_model": "local-ko.bin",
            "tts_command": ["piper-wrapper", "{text_file}", "{output_wav}", "{voice}"],
            "tts_voice": "local-ko.onnx",
        }, {}, volume=0)
        audio_lock = Mock()
        audio_lock.acquire.side_effect = AssertionError("Muted voice must not use the audio lock")
        stages = []

        with (patch.object(voice, "capture", side_effect=lambda _path, _token, started: started()),
              patch.object(voice, "transcribe", return_value="안녕"),
              patch.object(voice, "synthesize") as synthesize,
              patch.object(voice, "play") as play):
            turn = run_voice(voice, CancelToken(), audio_lock, stages.append,
                             lambda _text: ("안녕!", "안녕!"))

        self.assertEqual((turn.transcript, turn.reply), ("안녕", "안녕!"))
        self.assertIsNone(turn.warning)
        self.assertEqual(stages, ["listening", "transcribing", "thinking"])
        self.assertEqual(set(turn.timings), {"recording", "asr", "dialogue", "total"})
        self.assertEqual(audio_lock.mock_calls, [])
        synthesize.assert_not_called()
        play.assert_not_called()
