import errno
import io
import json
from pathlib import Path
import queue
import signal
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import CancelledError
from unittest.mock import Mock, patch
import wave

from pocket_pi.persona_speech import USAGI_REPLY_GRAMMAR
from pocket_pi.voice import (CancelToken, CommandRunner, CommandTTS, LocalLLM,
                             VoiceError, VoicePipeline, VoiceWorker, WhisperASR)


def make_wav(path, rate=16000):
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\0\0" * 160)


class VoiceTests(unittest.TestCase):
    def test_command_success(self):
        self.assertEqual(CommandRunner().run([sys.executable, "-c", "print('ok')"], CancelToken()).strip(), "ok")

    def test_command_failure_is_not_replaced_by_cleanup_error(self):
        with self.assertRaisesRegex(VoiceError, 'exit status 7'):
            CommandRunner().run([sys.executable, '-c', 'raise SystemExit(7)'], CancelToken())

    def test_group_permission_failure_requires_darwin_exit_proof(self):
        for platform, error_number, proven in (
                ('darwin', errno.EPERM, True), ('darwin', errno.EPERM, False),
                ('darwin', errno.EACCES, True), ('linux', errno.EPERM, True)):
            with self.subTest(platform=platform, errno=error_number, proven=proven):
                runner = CommandRunner()
                process = Mock(pid=42)
                error = PermissionError(error_number, 'group signal denied')
                with patch('pocket_pi.voice.sys.platform', platform), \
                        patch('pocket_pi.voice.os.killpg', side_effect=error) as send, \
                        patch.object(runner, '_darwin_group_has_only_exited_leader', return_value=proven) as verify:
                    if platform == 'darwin' and error_number == errno.EPERM and proven:
                        runner._stop(process)
                        process.wait.assert_called_once()
                    else:
                        with self.assertRaises(PermissionError) as raised:
                            runner._stop(process)
                        self.assertIs(raised.exception, error)
                        process.wait.assert_not_called()
                    send.assert_called_once_with(42, signal.SIGTERM)
                    if platform == 'darwin' and error_number == errno.EPERM:
                        verify.assert_called_once_with(42)
                    else:
                        verify.assert_not_called()

    def test_started_callback_is_inside_owned_process_cleanup(self):
        runner = CommandRunner()
        process = Mock()
        with patch('pocket_pi.voice.subprocess.Popen', return_value=process) as launch, \
                patch.object(runner, '_stop') as stop:
            def started():
                launch.assert_called_once()
                stop.assert_not_called()
                raise RuntimeError('callback failed')
            callback = Mock(side_effect=started)
            with self.assertRaisesRegex(RuntimeError, 'callback failed'):
                runner.run(['player'], CancelToken(), on_started=callback)
            callback.assert_called_once_with()
            stop.assert_called_once_with(process)
            process.stdout.close.assert_called_once_with()

    def test_started_callback_is_skipped_on_spawn_failure_or_cancellation(self):
        runner = CommandRunner()
        callback = Mock()
        with patch('pocket_pi.voice.subprocess.Popen', side_effect=OSError('failed spawn')):
            with self.assertRaisesRegex(OSError, 'failed spawn'):
                runner.run(['player'], CancelToken(), on_started=callback)

        token = CancelToken()
        process = Mock()

        def spawn(*args, **kwargs):
            token.cancel()
            return process

        with patch('pocket_pi.voice.subprocess.Popen', side_effect=spawn), \
                patch.object(runner, '_stop') as stop:
            with self.assertRaises(CancelledError):
                runner.run(['player'], token, on_started=callback)
            stop.assert_called_once_with(process)
        callback.assert_not_called()

    def test_command_no_shell(self):
        with self.assertRaises(ValueError):
            CommandRunner().run("echo nope", CancelToken())
        argument = "$(touch /not-executed); &"
        result = CommandRunner().run([sys.executable, "-c", "import sys; print(sys.argv[1])", argument], CancelToken())
        self.assertEqual(result.strip(), argument)

    def test_command_output_bounded(self):
        with self.assertRaises(VoiceError):
            CommandRunner(max_output_bytes=100).run([sys.executable, "-c", "print('x'*1000)"], CancelToken())

    def test_local_default_timeout_and_output_limit(self):
        llm = LocalLLM()
        self.assertEqual((llm.timeout, llm.max_tokens), (90, 160))

    def test_command_timeout(self):
        start = time.monotonic()
        with self.assertRaises(VoiceError):
            CommandRunner(kill_grace=.03).run([sys.executable, "-c", "import time; time.sleep(5)"], CancelToken(), timeout=.1)
        self.assertLess(time.monotonic() - start, 2)

    def test_command_cancellation(self):
        token = CancelToken()
        timer = threading.Timer(.1, token.cancel)
        timer.start()
        try:
            with self.assertRaises(CancelledError):
                CommandRunner(kill_grace=.03).run([sys.executable, "-c", "import time; time.sleep(5)"], token)
        finally:
            timer.join()

    def test_cancel_kills_descendants(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "survived"
            child = "import time,pathlib,sys,signal; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(.7); pathlib.Path(sys.argv[1]).touch()"
            parent = "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2]]); time.sleep(5)"
            token = CancelToken()
            timer = threading.Timer(.15, token.cancel)
            timer.start()
            try:
                with self.assertRaises(CancelledError):
                    CommandRunner(kill_grace=.03).run([sys.executable, "-c", parent, child, str(marker)], token)
            finally:
                timer.join()
            time.sleep(.8)
            self.assertFalse(marker.exists())

    def test_exited_leader_still_cleans_up_a_live_descendant(self):
        with tempfile.TemporaryDirectory() as temp:
            ready = Path(temp) / 'ready'
            survived = Path(temp) / 'survived'
            grandchild = '''
import pathlib, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
pathlib.Path(sys.argv[1]).touch()
time.sleep(1)
pathlib.Path(sys.argv[2]).touch()
'''
            child = '''
import pathlib, subprocess, sys, time
subprocess.Popen([sys.executable, '-c', *sys.argv[1:]],
                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
while not pathlib.Path(sys.argv[2]).exists():
    time.sleep(.01)
'''
            runner = CommandRunner(kill_grace=.03)
            runner.run([sys.executable, '-c', child, grandchild, str(ready), str(survived)],
                       CancelToken(), timeout=3)
            self.assertTrue(ready.exists())
            time.sleep(1.05)
            self.assertFalse(survived.exists())

    def test_command_file_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "large"
            with self.assertRaises(VoiceError):
                CommandRunner().run([sys.executable, "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_bytes(b'x'*200)", str(file)], CancelToken(), watched_files=[(file, 100)])

    def test_whisper_cli_contract(self):
        runner = Mock()
        def run(argv, token, **kwargs):
            self.assertEqual(argv[:3], ["whisper-cli", "-m", "/model.bin"])
            self.assertIn("-otxt", argv)
            Path(argv[argv.index("-of") + 1] + ".txt").write_text("안녕", encoding="utf-8")
        runner.run.side_effect = run
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.wav"
            make_wav(path)
            self.assertEqual(WhisperASR("whisper-cli", "/model.bin", runner).transcribe(path, CancelToken()), "안녕")

    def test_whisper_thread_override_is_bounded(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'input.wav'
            make_wav(path)
            for value in ('3', '0', '8', '-t 99'):
                with self.subTest(value=value), patch.dict('os.environ', POCKET_WHISPER_THREADS=value):
                    def run(argv, token, **options):
                        if value == '3':
                            self.assertEqual(argv[argv.index('-t') + 1], value)
                        else:
                            self.assertNotIn('-t', argv)
                        Path(argv[argv.index('-of') + 1] + '.txt').write_text('안녕', encoding='utf-8')
                    asr = WhisperASR('whisper-cli', 'model.bin', Mock(run=run))
                    self.assertEqual(asr.transcribe(path, CancelToken()), '안녕')

    def test_whisper_vad_short_turn_rejects_noise_transcript(self):
        runner = Mock()
        result = [' ', 'PNNNNNNNNNNNNN', '비 오는 날 학교에 뭘 가져갈까?']

        def transcribe(argv, token, **options):
            self.assertEqual(argv[argv.index('-vm') + 1], 'silero.bin')
            self.assertEqual(argv[argv.index('-ac') + 1], '320')
            self.assertEqual(argv[argv.index('-vp') + 1], '700')
            self.assertEqual(argv[argv.index('-bs') + 1], '2')
            Path(argv[argv.index('-of') + 1] + '.txt').write_text(result.pop(0))

        runner.run.side_effect = transcribe
        asr = WhisperASR('whisper-cli', 'base.bin', runner, vad_model='silero.bin')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'microphone.wav'
            make_wav(path)
            for _ in range(2):
                with self.assertRaisesRegex(VoiceError, '말소리'):
                    asr.transcribe(path, CancelToken())
            self.assertIn('학교', asr.transcribe(path, CancelToken()))

    def test_whisper_rejects_wrong_audio(self):
        runner = Mock()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.wav"
            make_wav(path, 22050)
            with self.assertRaises(VoiceError):
                WhisperASR("whisper-cli", "/model.bin", runner).transcribe(path, CancelToken())
        runner.run.assert_not_called()

    def test_llm_rejects_nonlocal_and_redirectable_urls(self):
        for endpoint in ["http://example.com/v1/chat/completions", "http://localhost:8080/v1/chat/completions", "https://127.0.0.1/v1/chat/completions", "http://127.0.0.1/v1/chat/completions?q=1", "http://user@127.0.0.1/v1/chat/completions"]:
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                LocalLLM(endpoint)
        LocalLLM("http://[::1]:8080/v1/chat/completions")

    def test_llm_request_and_response(self):
        response = Mock(status=200)
        response.read.return_value = json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": "안녕!"}}]}).encode()
        connection = Mock()
        connection.getresponse.return_value = response
        factory = Mock(return_value=connection)
        self.assertEqual(LocalLLM(connection_factory=factory, system_prompt="custom persona").reply("안녕", CancelToken()), "안녕!")
        request = connection.request.call_args.args
        self.assertEqual(request[:2], ("POST", "/v1/chat/completions"))
        self.assertFalse(json.loads(request[2])["stream"])
        self.assertEqual(json.loads(request[2])["messages"][0]["content"], "custom persona")
        connection.close.assert_called_once()

    def test_only_explicit_local_usagi_gets_response_grammar(self):
        reply = "야하! 우라! 푸르르르!"
        for character in (None, "chiikawa", "hachiware", "usagi"):
            with self.subTest(character=character):
                response = Mock(status=200)
                response.read.return_value = json.dumps({
                    "choices": [{"finish_reason": "stop", "message": {"content": reply}}],
                }).encode()
                connection = Mock()
                connection.getresponse.return_value = response
                client = LocalLLM(connection_factory=Mock(return_value=connection), character=character)
                self.assertEqual(client.reply("안녕", CancelToken()), reply)
                payload = json.loads(connection.request.call_args.args[2])
                if character == "usagi":
                    self.assertEqual(payload["grammar"], USAGI_REPLY_GRAMMAR)
                else:
                    self.assertNotIn("grammar", payload)
                self.assertFalse(payload["stream"])

    def test_llm_rejects_redirect(self):
        connection = Mock()
        connection.getresponse.return_value.status = 302
        with self.assertRaises(VoiceError):
            LocalLLM(connection_factory=Mock(return_value=connection)).reply("hello", CancelToken())
        connection.getresponse.return_value.read.assert_not_called()

    def test_llm_bounded_response(self):
        response = Mock(status=200)
        response.read.return_value = b"x" * 65537
        connection = Mock()
        connection.getresponse.return_value = response
        with self.assertRaises(VoiceError):
            LocalLLM(connection_factory=Mock(return_value=connection)).reply("hello", CancelToken())

    def test_tts_explicit_voice(self):
        for voice, language in [("", "ko"), ("voice", "en")]:
            with self.assertRaises(ValueError):
                CommandTTS(["tts", "{text_file}", "{output_wav}", "{voice}"], voice, language)

    def test_tts_contract(self):
        runner = Mock()
        def run(argv, token, **kwargs):
            self.assertEqual(Path(argv[1]).read_text(), "안녕하세요")
            self.assertEqual(argv[3], "licensed-korean-voice")
            make_wav(argv[2])
        runner.run.side_effect = run
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "reply.wav"
            tts = CommandTTS(["tts", "{text_file}", "{output_wav}", "{voice}"], "licensed-korean-voice", runner=runner)
            self.assertEqual(tts.synthesize("안녕하세요", out, CancelToken()), out)
            self.assertTrue(out.is_file())
            self.assertEqual(list(Path(temp).iterdir()), [out])

    def test_tts_cancel_during_validation_preserves_existing_output(self):
        token = CancelToken()
        runner = Mock()
        runner.run.side_effect = lambda argv, *_args, **_kwargs: make_wav(argv[2])
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "reply.wav"
            make_wav(out, rate=22050)
            original = out.read_bytes()
            tts = CommandTTS(["tts", "{text_file}", "{output_wav}", "{voice}"],
                             "licensed-korean-voice", runner=runner)
            with patch("pocket_pi.voice._validate_wav", side_effect=lambda *_: token.cancel()):
                with self.assertRaises(CancelledError):
                    tts.synthesize("안녕하세요", out, token)
            self.assertEqual(out.read_bytes(), original)
            self.assertEqual(list(Path(temp).iterdir()), [out])

    def test_pipeline(self):
        asr, llm, tts = Mock(), Mock(), Mock()
        asr.transcribe.return_value = "hello"
        llm.reply.return_value = "hi"
        tts.synthesize.return_value = Path("out.wav")
        result = VoicePipeline(asr, llm, tts).run("in.wav", "out.wav", CancelToken())
        self.assertEqual((result.transcript, result.reply, result.wav_path), ("hello", "hi", Path("out.wav")))

    def test_worker_bounded_queue_and_cancel(self):
        started = threading.Event()
        def run(wav, out, token):
            started.set()
            while True:
                token.check()
                time.sleep(.01)
        pipeline = Mock()
        pipeline.run.side_effect = run
        worker = VoiceWorker(pipeline, max_pending=1)
        first = worker.submit("in.wav", "out.wav")
        self.assertTrue(started.wait(1))
        waiting = worker.submit("two.wav", "two-out.wav")
        with self.assertRaises(queue.Full):
            worker.submit("three.wav", "three-out.wav")
        worker.close(timeout=2)
        with self.assertRaises(CancelledError):
            first.result()
        self.assertTrue(waiting.cancelled())
        with self.assertRaises(RuntimeError):
            worker.submit("in.wav", "out.wav")


if __name__ == "__main__":
    unittest.main()
