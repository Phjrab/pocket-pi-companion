"""Local audio only. No actual recording device, network or language model."""
from concurrent.futures import CancelledError
from importlib.util import find_spec
import io
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from pocket_pi.voice import CancelToken, CommandRunner, VoiceError
from pocket_pi.web.companion_voice import LocalVoice, SpeechEnd
from scripts.expand_whisper_q5 import convert


class VoiceLatencyTests(unittest.TestCase):
    def test_end_requires_voice_and_sustained_quiet(self):
        loud = struct.pack("<hh", 700, -700) * 400
        quiet = bytes(1600)
        self.assertFalse(SpeechEnd(6)(quiet * 120))
        self.assertFalse(SpeechEnd(6)(loud * 4 + quiet * 116))
        self.assertFalse(SpeechEnd(6)(loud * 120))
        self.assertFalse(SpeechEnd(6)(loud * 10 + struct.pack("<h", 170) * 88000))
        end = SpeechEnd(6)
        self.assertFalse(end(quiet * 44 + loud * 8 + quiet * 19))
        self.assertFalse(end(loud * 8 + quiet * 19 + quiet[:1]))
        self.assertTrue(end(quiet[1:]))
        with self.assertRaises(VoiceError):
            end(quiet * 120)

    def test_preload_reads_once_and_streams_checked_audio(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, POCKET_WHISPER_FAST="1",
                                                         POCKET_VOICE_EARLY_STOP="1"):
            model = Path(folder) / "turbo.bin"
            model.touch()
            config = dict(whisper_model=str(model), whisper_executable="whisper-cli",
                          whisper_vad_model="silero.bin", tts_command=["tts", "{text_file}", "{output_wav}", "{voice}"],
                          tts_voice="voice")
            self.assertFalse(LocalVoice(config, {}, 0).preload)
            expanded = model.with_suffix(".expanded.bin")
            expanded.write_bytes(b"fixture")
            backend = LocalVoice(config, {"record_seconds": 6}, 0)
            self.assertTrue(backend.preload)
            path = Path(folder) / "input.wav"
            token = CancelToken()
            order = []

            def run(argv, token, **kwargs):
                order.append(argv[0])
                if argv[0] == "arecord":
                    self.assertIn("raw", argv)
                    kwargs["on_started"]()
                    self.assertTrue(kwargs["stream"](b"\x00\x10" * 16000 + bytes(32000)))
                    return
                self.assertEqual(argv[argv.index("-f") + 1], "-")
                self.assertIn(str(expanded), argv)
                self.assertNotIn("-nt", argv)
                with wave.open(io.BytesIO(kwargs["input_factory"]())) as clip:
                    self.assertEqual(clip.getnframes(), 32000)
                Path(argv[argv.index("-of") + 1] + ".txt").write_text("안녕", encoding="utf-8")

            def capture():
                backend.capture(path, token, lambda: order.append("listening"))

            with patch.object(backend.runner, "run", side_effect=run):
                self.assertEqual(backend.transcribe(path, token, capture=capture), "안녕")
            self.assertEqual(order, ["whisper-cli", "arecord", "listening"])
            os.utime(model, (expanded.stat().st_mtime + 10,) * 2)
            self.assertFalse(LocalVoice(config, {}, 0).preload)

    def test_stdin_pipe_drains_output_and_obeys_cancel(self):
        runner = CommandRunner(kill_grace=.02)
        data = bytes(192044)
        args = [sys.executable, "-c", "import sys;print('x'*32000,flush=True);print(len(sys.stdin.buffer.read()))"]
        self.assertTrue(runner.run(args, CancelToken(), input_factory=lambda: data, timeout=4)
                        .strip().endswith(str(len(data))))
        token = CancelToken()
        with self.assertRaises(CancelledError):
            runner.run(args, token, input_factory=lambda: token.cancel() or data, timeout=3)

    def test_early_stop_keeps_stderr_out_of_pcm(self):
        blocks = []
        args = [sys.executable, "-c", "import os,time;os.write(2,b'warn');os.write(1,b'pcm');time.sleep(5)"]
        CommandRunner(kill_grace=.02).run(args, CancelToken(), timeout=2,
                                          stream=lambda block: blocks.append(block) or True)
        self.assertEqual(blocks, [b"pcm"])

    @unittest.skipUnless(find_spec("numpy"), "offline model conversion uses numpy")
    def test_q5_expansion_preserves_scale_and_every_signed_value(self):
        header = struct.pack("<12I", 0x67676D6C, *([1] * 10), 2008)
        metadata = struct.pack("<II f II", 1, 1, .5, 1, 1) + b"x"
        tensor = struct.pack("<4I", 1, 1, 6, 32) + b"w"
        scale = struct.pack("<e", -.125)
        block = scale + struct.pack("<I", 0xffff0000) + bytes(i * 17 for i in range(16))
        output = io.BytesIO()
        self.assertEqual(convert(io.BytesIO(header + metadata + tensor + block), output), 1)
        expected = (header[:-4] + struct.pack("<I", 2007) + metadata +
                    struct.pack("<4I", 1, 1, 8, 32) + b"w" + scale + struct.pack("<32b", *range(-16, 16)))
        self.assertEqual(output.getvalue(), expected)
        with self.assertRaises(ValueError):
            convert(io.BytesIO(header + metadata + tensor + block[:-1]), io.BytesIO())
