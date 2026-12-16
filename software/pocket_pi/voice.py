"""Local, opt-in voice adapters. See docs/VOICE_BACKENDS.md for setup/contracts."""
from __future__ import annotations

from concurrent.futures import Future, CancelledError
from dataclasses import dataclass
import errno
import http.client
import ipaddress
import json
import math
import os
from pathlib import Path
import queue
import re
import selectors
import signal
import socket
import string
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
import wave

from .memory import DEFAULT_RECENT_REPLIES, MAX_RECENT_REPLIES, validated_history
from .persona_speech import USAGI_REPLY_GRAMMAR


class VoiceError(RuntimeError):
    """A local backend failed or exceeded a configured resource limit."""


def _validate_tts_command(command):
    """Share argument/format validation between preflight and the adapter."""
    if not isinstance(command, (list, tuple)) or not command:
        raise ValueError("TTS command must be a nonempty argument array")
    fields = set()
    try:
        for part in command:
            if not isinstance(part, str) or not part.strip() or "\0" in part:
                raise ValueError("Invalid TTS argument")
            for _, field, spec, conversion in string.Formatter().parse(part):
                if field is not None:
                    if field not in ("text_file", "output_wav", "voice") or spec or conversion:
                        raise ValueError("Unsupported TTS placeholder")
                    fields.add(field)
    except ValueError as exc:
        raise ValueError("Invalid TTS command arguments or placeholders") from exc
    if fields != {"text_file", "output_wav", "voice"}:
        raise ValueError("TTS command requires {text_file}, {output_wav}, and {voice}")


def validate_text_chat_config(config):
    """Explicit opt-in local text chat; no connection or model acquisition."""
    if not isinstance(config, dict) or type(config.get('enabled', False)) is not bool:
        raise ValueError('text_chat.enabled must be a JSON boolean in an object')
    if not config.get('enabled', False):
        return False
    endpoint = config.get('endpoint')
    timeout, max_tokens = config.get('timeout'), config.get('max_tokens')
    if (not isinstance(endpoint, str) or not endpoint
            or any(char.isspace() or ord(char) < 32 for char in endpoint)):
        raise ValueError('text_chat.endpoint must be numeric loopback HTTP')
    if type(timeout) not in (int, float) or not 0 < timeout <= 90:
        raise ValueError('text_chat.timeout must be a number in (0, 90]')
    if type(max_tokens) is not int or not 1 <= max_tokens <= 96:
        raise ValueError('text_chat.max_tokens must be an integer in 1..96')
    if config.get('model', 'local') != 'local':
        raise ValueError('text_chat.model must be local')
    if type(config.get('sensor_block', False)) is not bool:
        raise ValueError('text_chat.sensor_block must be a JSON boolean')
    recent = config.get('recent_reply_count', DEFAULT_RECENT_REPLIES)
    if type(recent) is not int or not 0 <= recent <= MAX_RECENT_REPLIES:
        raise ValueError(f'text_chat.recent_reply_count must be an integer in 0..{MAX_RECENT_REPLIES}')
    validate_sampling(config.get('sampling', {}))
    LocalLLM(endpoint=endpoint, timeout=timeout, max_tokens=max_tokens)
    if urlsplit(endpoint).port == 0:
        raise ValueError('Invalid text_chat endpoint port')
    return True


_SAMPLING = {
    'temperature': (0.7, 0, 2), 'top_p': (0.8, 0, 1), 'top_k': (20, 0, 200),
    'min_p': (0.0, 0, 1), 'repeat_penalty': (1.0, 0.1, 2), 'presence_penalty': (0.0, -2, 2),
}


def validate_sampling(values):
    if not isinstance(values, dict) or values.keys() - _SAMPLING.keys():
        raise ValueError('text_chat.sampling must use the supported sampling parameter names')
    result = {}
    for name, (default, minimum, maximum) in _SAMPLING.items():
        value = values.get(name, default)
        if (type(value) not in (int, float) or not minimum <= value <= maximum or not math.isfinite(value)
                or (name == 'top_k' and type(value) is not int)):
            raise ValueError(f'text_chat.sampling.{name} must be within {minimum}..{maximum}')
        result[name] = value
    return result


def validate_voice_config(voice, audio):
    """Validate before capture; return enabled without I/O or changing config.

    Paths and command names need not exist on the validation host. Installation,
    device availability and Korean model provenance require separate checks.
    """
    if not isinstance(voice, dict) or not isinstance(audio, dict):
        raise ValueError("voice and audio must be JSON objects")
    enabled = voice.get("enabled", False)
    if type(enabled) is not bool:
        raise ValueError("voice.enabled must be a JSON boolean")
    if not enabled:
        return False

    def text(value, name):
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            raise ValueError(f"{name} must be a nonempty string without NUL")
        return value

    for key in ("whisper_executable", "whisper_model", "tts_voice"):
        text(voice.get(key), f"voice.{key}")
    if "whisper_vad_model" in voice:
        text(voice["whisper_vad_model"], "voice.whisper_vad_model")
    command = voice.get("tts_command")
    if not isinstance(command, list) or not command:
        raise ValueError("voice.tts_command must be a nonempty JSON argument array")
    _validate_tts_command(command)
    # Exercise the same endpoint contract as the adapter without connecting.
    endpoint = text(voice.get("llm_endpoint", "http://127.0.0.1:8080/v1/chat/completions"),
                    "voice.llm_endpoint")
    if any(char.isspace() or ord(char) < 32 for char in endpoint):
        raise ValueError("LLM endpoint must not contain whitespace or control characters")
    llm = LocalLLM(endpoint=endpoint)
    if not 1 <= llm.port <= 65535 or urlsplit(endpoint).port == 0:
        raise ValueError("Invalid LLM port")
    text(voice.get("llm_model", "local"), "voice.llm_model")
    seconds = audio.get("record_seconds", 5)
    if type(seconds) is not int or not 1 <= seconds <= 15:
        raise ValueError("audio.record_seconds must be an integer in 1..15")
    for key in ("capture_device", "playback_device"):
        text(audio.get(key, "default"), f"audio.{key}")
    return True


def playback_device(configured, asound=Path('/proc/asound')):
    """Resolve the Pi HDMI jack at playback time, including a newly attached TV."""
    if configured != 'auto-hdmi':
        return configured
    for card in sorted(asound.glob('card[0-9]*')):
        try:
            name = (card / 'id').read_text().strip()
            if name not in ('vc4hdmi0', 'vc4hdmi1'):
                continue
            for eld in card.glob('eld*'):
                fields = dict(line.split(None, 1) for line in eld.read_text().splitlines()
                              if len(line.split(None, 1)) == 2)
                if int(fields.get('sad_count', '0')) > 0:
                    return 'default:CARD=' + name
        except (ValueError, OSError):
            continue
    raise VoiceError('HDMI 오디오 출력을 찾지 못했어요.')



class CancelToken:
    def __init__(self):
        self._event = threading.Event()

    def cancel(self):
        self._event.set()

    def is_cancelled(self):
        return self._event.is_set()

    def check(self):
        if self._event.is_set():
            raise CancelledError()


class CommandRunner:
    """POSIX subprocess runner. Never invokes a shell; bounds captured output."""
    def __init__(self, max_output_bytes=65536, kill_grace=0.3):
        if max_output_bytes < 1 or kill_grace <= 0:
            raise ValueError("Invalid process limits")
        self.max_output_bytes = max_output_bytes
        self.kill_grace = kill_grace

    def _stop(self, process):
        # The leader is intentionally not reaped until all group signals have
        # been sent: retaining its PID prevents a reused-PID/process-group race.
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(process.pid, sig)
            except ProcessLookupError:
                break
            except PermissionError as exc:
                if (sys.platform != 'darwin' or exc.errno != errno.EPERM
                        or not self._darwin_group_has_only_exited_leader(process.pid)):
                    raise
                break
            if sig == signal.SIGTERM:
                time.sleep(self.kill_grace)
        process.wait(timeout=self.kill_grace + 1)

    @staticmethod
    def _darwin_group_has_only_exited_leader(pid):
        # Darwin may return EPERM when the only group member is a zombie.
        # Confirm our child's exit without reaping it, then ask the kernel for
        # group membership in one call. Two slots let any additional member
        # fail the check, even if the list is truncated. The private session
        # cannot gain group members once its only member has exited.
        import ctypes

        try:
            status = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if status is None or status.si_pid != pid:
                return False
            list_members = ctypes.CDLL('/usr/lib/libproc.dylib').proc_listpgrppids
            list_members.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_int)
            list_members.restype = ctypes.c_int
            members = (ctypes.c_int * 2)()
            return list_members(pid, members, ctypes.sizeof(members)) == 1 and members[0] == pid
        except (AttributeError, OSError):
            return False

    def run(self, argv, token, timeout=60, watched_files=(), *, on_started=None, input_factory=None, stream=None):
        """Run an owned subprocess and optionally notify after a successful spawn.

        watched_files is an iterable of (Path, maximum bytes) pairs.
        on_started and input_factory run inside the cleanup scope. Stream
        callbacks consume raw stdout and return True for an early stop.
        """
        if isinstance(argv, str) or not argv or timeout <= 0:
            raise ValueError("Expected an argument list and a positive timeout")
        token.check()
        process = subprocess.Popen(list(argv), stdin=subprocess.PIPE if input_factory else subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL if stream else subprocess.STDOUT,
                                   start_new_session=True, shell=False)
        output = bytearray()
        deadline = time.monotonic() + timeout
        try:
            if on_started is not None:
                token.check()
                on_started()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                if input_factory:
                    data = memoryview(input_factory())
                    token.check()
                    os.set_blocking(process.stdin.fileno(), False)
                    selector.register(process.stdin, selectors.EVENT_WRITE)
                while selector.get_map():
                    token.check()
                    if time.monotonic() >= deadline:
                        raise VoiceError("Local command timed out")
                    for path, maximum in watched_files:
                        if Path(path).exists() and Path(path).stat().st_size > maximum:
                            raise VoiceError("Backend output file exceeded limit")
                    for key, _ in selector.select(0.05):
                        if key.fileobj is process.stdin:
                            data = data[os.write(key.fd, data[:4096]):]
                            if not data:
                                selector.unregister(process.stdin)
                                process.stdin.close()
                            continue
                        block = os.read(key.fileobj.fileno(), 4096)
                        if not block:
                            selector.unregister(key.fileobj)
                        elif stream:
                            if stream(block):
                                token.check()
                                return ""
                        else:
                            output.extend(block)
                            if len(output) > self.max_output_bytes:
                                raise VoiceError("Local command output exceeded limit")
                status = None
                while status is None:
                    # WNOWAIT observes exit without reaping the process-group leader.
                    status = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                    if status is not None:
                        break
                    token.check()
                    if time.monotonic() >= deadline:
                        raise VoiceError("Local command timed out")
                    for path, maximum in watched_files:
                        if Path(path).exists() and Path(path).stat().st_size > maximum:
                            raise VoiceError("Backend output file exceeded limit")
                    time.sleep(0.02)
                token.check()
                for path, maximum in watched_files:
                    if Path(path).exists() and Path(path).stat().st_size > maximum:
                        raise VoiceError("Backend output file exceeded limit")
                if status.si_code != os.CLD_EXITED or status.si_status != 0:
                    raise VoiceError(f"Local command failed with exit status {status.si_status}")
            return output.decode("utf-8", errors="replace")
        finally:
            self._stop(process)
            process.stdout.close()
            if process.stdin:
                process.stdin.close()


def _bounded_text(path, limit=16384):
    with open(path, "rb") as file:
        content = file.read(limit + 1)
    if len(content) > limit:
        raise VoiceError("Text output exceeded limit")
    text = content.decode("utf-8").strip()
    if not text:
        raise VoiceError("말소리를 듣지 못했어요. 마이크를 누른 뒤 다시 말해 주세요.")
    return text


def _validate_wav(path, max_bytes=16_000_000, asr=False):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > max_bytes:
        raise VoiceError("WAV missing or too large")
    try:
        with wave.open(str(path), "rb") as audio:
            if audio.getnframes() < 1 or audio.getframerate() <= 0:
                raise VoiceError("Empty WAV")
            if asr and (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 16000):
                raise VoiceError("ASR input must be mono 16-bit PCM at 16000 Hz")
            if audio.getnframes() / audio.getframerate() > 120:
                raise VoiceError("WAV exceeds 120 seconds")
            expected = audio.getnframes() * audio.getnchannels() * audio.getsampwidth()
            if expected > max_bytes or len(audio.readframes(audio.getnframes())) != expected:
                raise VoiceError("Truncated or oversized WAV payload")
    except (wave.Error, EOFError) as exc:
        raise VoiceError("Invalid PCM WAV") from exc


class WhisperASR:
    def __init__(self, executable, model, runner=None, language="ko", timeout=90, *, vad_model=None):
        self.vad_model = vad_model
        self.executable, self.model = str(executable), str(model)
        self.runner = runner or CommandRunner()
        self.language, self.timeout = language, timeout

    def transcribe(self, wav, token, *, capture=None, seconds=None):
        # whisper-cli loads weights before it reads stdin. For an explicit
        # microphone turn this overlaps model loading with the one recording.
        options = {}
        if capture:
            def recorded_wav():
                capture()
                _validate_wav(wav, asr=True)
                return Path(wav).read_bytes()
            options["input_factory"] = recorded_wav
        else:
            _validate_wav(wav, asr=True)
        with tempfile.TemporaryDirectory(prefix="pocket-asr-") as temp:
            prefix = Path(temp) / "transcript"
            text_path = prefix.with_suffix(".txt")
            command = [self.executable, "-m", self.model, "-f", "-" if capture else str(Path(wav).resolve()),
                       "-l", self.language, "-otxt", "-of", str(prefix)]
            threads = os.environ.get("POCKET_WHISPER_THREADS")
            if threads and threads in {"1", "2", "3", "4"}:
                command.extend(["-t", threads])
            if self.vad_model:
                if capture:
                    duration = seconds
                else:
                    with wave.open(str(wav), "rb") as stream:
                        duration = stream.getnframes() / stream.getframerate()
                # Whisper encoder positions are 20 ms apart. Retain a margin for
                # the speech boundaries without encoding 30 seconds for a short turn.
                context = min(1500, max(320, int(duration * 50) + 20))
                # Keep quiet word onsets. On the C920, the VAD boundary can
                # fall half a second inside the first spoken Korean word.
                command.extend(["--vad", "-vm", str(self.vad_model), "-vt", "0.30",
                                "-vp", "700", "-vsd", "400", "-nf", "-bs", "2",
                                "-bo", "2", "-sns", "-ac", str(context)])
                # Keep timestamp decoding for short live speech to avoid loops.
                # The -otxt output still contains only the recognized words.
                if not capture:
                    command.append("-nt")
            self.runner.run(command, token, timeout=self.timeout, watched_files=[(text_path, 16384)], **options)
            token.check()
            if not text_path.is_file():
                raise VoiceError("말소리를 듣지 못했어요. 마이크를 누른 뒤 다시 말해 주세요.")
            text = _bounded_text(text_path)
            if text in ("[BLANK_AUDIO]", "[무음]") or re.search(r"(\S)\1{9,}", text):
                raise VoiceError("말소리가 분명하지 않았어요. 마이크 가까이에서 다시 말해 주세요.")
            return text


class LocalLLM:
    """Direct numeric-loopback HTTP only: no proxies, redirects, DNS, cloud API."""
    def __init__(self, endpoint="http://127.0.0.1:8080/v1/chat/completions",
                 model="local", timeout=90, max_tokens=160, connection_factory=None,
                 system_prompt="한국어로 짧고 친근하게 답하세요. 두 문장 이내로 답하세요.", history=(),
                 *, character=None, sampling=None):

        parsed = urlsplit(endpoint)
        try:
            local = ipaddress.ip_address(parsed.hostname or "").is_loopback
        except ValueError:
            local = False
        if (parsed.scheme != "http" or not local or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path != "/v1/chat/completions"):
            raise ValueError("LLM endpoint must be numeric loopback HTTP /v1/chat/completions")
        if not 0 < timeout <= 120 or not 1 <= max_tokens <= 1024:
            raise ValueError("Invalid LLM limits")
        self.host, self.port, self.path = parsed.hostname, parsed.port or 80, parsed.path
        self.model, self.timeout, self.max_tokens = model, timeout, max_tokens
        self.system_prompt = system_prompt
        self.grammar = USAGI_REPLY_GRAMMAR if character == "usagi" else None
        self.history = validated_history(history)
        self.sampling = validate_sampling({} if sampling is None else sampling)
        self.connection_factory = connection_factory or http.client.HTTPConnection

    def request_payload(self, text):
        payload = {"model": self.model, "stream": False, "max_tokens": self.max_tokens, **self.sampling,
                   "messages": [{"role": "system", "content": self.system_prompt},
                                *({"role": role, "content": content} for role, content in self.history),
                                {"role": "user", "content": text}]}
        if self.grammar is not None:
            payload["grammar"] = self.grammar
        return payload

    def reply(self, text, token):
        if not text.strip() or len(text.encode("utf-8")) > 16384:
            raise VoiceError("Invalid LLM input length")
        if not isinstance(self.system_prompt, str) or len(self.system_prompt.encode("utf-8")) > 16384:
            raise VoiceError("Invalid system prompt length")
        token.check()
        # Loopback connect is bounded separately so cancellation cannot be stuck
        # behind a full generation timeout before a socket exists to interrupt.
        deadline = time.monotonic() + self.timeout
        connection = self.connection_factory(self.host, self.port, timeout=min(self.timeout, .25))
        finished = threading.Event()
        expired = threading.Event()
        watcher = None
        transport = None
        response = None

        def check_request():
            token.check()
            if expired.is_set() or time.monotonic() >= deadline:
                raise VoiceError("Local LLM wall-clock deadline exceeded")

        def interrupt_http():
            while not finished.wait(.02):
                if token.is_cancelled() or time.monotonic() >= deadline:
                    if time.monotonic() >= deadline:
                        expired.set()
                    # Retain the socket even when HTTPConnection clears .sock
                    # for a Connection: close response. shutdown wakes a blocking
                    # buffered read; close alone does not reliably do that.
                    try:
                        transport.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return

        try:
            connection.connect()
            transport = connection.sock
            check_request()
            transport.settimeout(max(.001, deadline - time.monotonic()))
            watcher = threading.Thread(target=interrupt_http, name="local-llm-deadline", daemon=True)
            watcher.start()
            payload = json.dumps(self.request_payload(text)).encode("utf-8")
            connection.request("POST", self.path, payload, {"Content-Type": "application/json"})
            response = connection.getresponse()
            check_request()
            if response.status != 200:
                raise VoiceError(f"Local LLM returned HTTP {response.status}")
            body = response.read(65537)
            check_request()
            if len(body) > 65536:
                raise VoiceError("LLM response exceeded limit")
            try:
                choice = json.loads(body)["choices"][0]
                finish_reason = choice["finish_reason"]
                answer = choice["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise VoiceError("Invalid or incomplete LLM response") from exc
            if finish_reason == "length":
                raise VoiceError("Local LLM reply reached the output limit")
            if finish_reason != "stop":
                raise VoiceError("Local LLM response did not complete normally")
            if not isinstance(answer, str) or not answer.strip() or len(answer.encode("utf-8")) > 16384:
                raise VoiceError("Invalid LLM reply length")
            check_request()
            return answer.strip()
        except (OSError, http.client.HTTPException) as exc:
            check_request()
            raise VoiceError("Local LLM connection failed") from exc
        finally:
            finished.set()
            if watcher is not None:
                watcher.join()
            if response is not None:
                response.close()
            connection.close()


class CommandTTS:
    """Trusted local wrapper: UTF-8 input file -> PCM WAV; Korean voice explicit."""
    def __init__(self, command, voice, language="ko", runner=None, timeout=60):
        if isinstance(command, str) or not command or not voice or language != "ko":
            raise ValueError("Provide argument list and explicit Korean voice")
        _validate_tts_command(command)
        self.command, self.voice = tuple(command), voice
        self.runner, self.timeout = runner or CommandRunner(), timeout

    def synthesize(self, text, output_wav, token):
        if not text.strip() or len(text.encode("utf-8")) > 16384:
            raise VoiceError("Invalid TTS input length")
        output_wav = Path(output_wav)
        # Generate privately; publish only a complete, validated result.
        with tempfile.TemporaryDirectory(prefix="pocket-tts-", dir=output_wav.parent) as temp:
            text_file, wav_file = Path(temp) / "input.txt", Path(temp) / "output.wav"
            text_file.write_text(text, encoding="utf-8")
            values = {"text_file": str(text_file.resolve()), "output_wav": str(wav_file.resolve()), "voice": self.voice}
            argv = [part.format_map(values) for part in self.command]
            self.runner.run(argv, token, timeout=self.timeout, watched_files=[(wav_file, 16_000_000)])
            token.check()
            _validate_wav(wav_file)
            token.check()
            os.replace(wav_file, output_wav)
        return output_wav


@dataclass(frozen=True)
class VoiceResult:
    transcript: str
    reply: str
    wav_path: Path


class VoicePipeline:
    def __init__(self, asr, llm, tts):
        self.asr, self.llm, self.tts = asr, llm, tts

    def run(self, wav, output_wav, token):
        transcript = self.asr.transcribe(wav, token)
        token.check()
        reply = self.llm.reply(transcript, token)
        token.check()
        path = self.tts.synthesize(reply, output_wav, token)
        token.check()
        return VoiceResult(transcript, reply, Path(path))


class VoiceWorker:
    """One worker and bounded pending queue. submit raises queue.Full when busy.

    cancel_current does not cancel waiting requests. close cancels both. HTTP
    cancellation interrupts connected HTTP I/O and enforces a wall-clock deadline.
    This does not guarantee that the independent server stops model generation.
    """
    def __init__(self, pipeline, max_pending=1):
        if max_pending < 1:
            raise ValueError("max_pending must be positive")
        self.pipeline = pipeline
        self._queue = queue.Queue(maxsize=max_pending)
        self._lock = threading.Lock()
        self._closed = False
        self._current = None
        self._thread = threading.Thread(target=self._work, name="local-voice", daemon=True)
        self._thread.start()

    def submit(self, wav, output_wav):
        with self._lock:
            if self._closed:
                raise RuntimeError("Voice worker is closed")
            future = Future()
            self._queue.put_nowait((future, wav, output_wav))
            return future

    def cancel_current(self):
        with self._lock:
            if self._current:
                self._current.cancel()

    def _work(self):
        while True:
            with self._lock:
                if self._closed:
                    return
                try:
                    future, wav, output_wav = self._queue.get_nowait()
                except queue.Empty:
                    future = None
                if future is not None:
                    token = self._current = CancelToken()
            if future is None:
                time.sleep(0.02)
                continue
            try:
                if future.set_running_or_notify_cancel():
                    try:
                        future.set_result(self.pipeline.run(wav, output_wav, token))
                    except Exception as exc:
                        future.set_exception(exc)
            finally:
                with self._lock:
                    self._current = None
                self._queue.task_done()

    def close(self, timeout=25):
        with self._lock:
            self._closed = True
            if self._current:
                self._current.cancel()
            while True:
                try:
                    future, _, _ = self._queue.get_nowait()
                except queue.Empty:
                    break
                future.cancel()
                self._queue.task_done()
        self._thread.join(timeout)
        if self._thread.is_alive():
            raise TimeoutError("Voice worker still stopping; wait for backend timeout")

