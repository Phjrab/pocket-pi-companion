"""Use the Pocket Pi audio adapters for one explicit browser microphone request."""
import array
from dataclasses import dataclass
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic
import wave

from ..voice import CommandRunner, CommandTTS, VoiceError, WhisperASR, playback_device


class VoiceInputError(RuntimeError):
    """An input stage failed before there was a reply to display."""


class LocalVoice:
    def __init__(self, voice, audio, volume):
        self.capture_device = audio.get("capture_device", "default")
        self.playback_device = audio.get("playback_device", "default")
        self.record_seconds = audio.get("record_seconds", 5)
        self.volume = volume
        self.runner = CommandRunner()
        self.asr = WhisperASR(voice["whisper_executable"], voice["whisper_model"],
                              runner=self.runner, vad_model=voice.get("whisper_vad_model"))
        self.tts = CommandTTS(voice["tts_command"], voice["tts_voice"], runner=self.runner)

    @property
    def output_enabled(self):
        return bool(self.volume)

    def capture(self, target, token, on_started):
        seconds = self.record_seconds
        self.runner.run(
            ["arecord", "-q", "-D", self.capture_device, "-t", "wav", "-f", "S16_LE",
             "-r", "16000", "-c", "1", "-d", str(seconds), str(target)],
            token, timeout=seconds + 5, watched_files=[(target, 1_000_000)],
            on_started=on_started,
        )

    def transcribe(self, source, token):
        return self.asr.transcribe(source, token)

    def synthesize(self, text, target, token):
        self.tts.synthesize(text, target, token)

    def play(self, source, token, on_started):
        if not self.output_enabled:
            return
        device = playback_device(self.playback_device)
        if self.volume < 100:
            scaled = source.with_name("scaled.wav")
            with wave.open(str(source), "rb") as stream:
                params = stream.getparams()
                if params.sampwidth != 2:
                    raise VoiceError("Playback requires 16-bit PCM WAV")
                samples = array.array("h", stream.readframes(params.nframes))
            if sys.byteorder != "little":
                samples.byteswap()
            gain = self.volume / 100
            samples = array.array("h", (int(sample * gain) for sample in samples))
            if sys.byteorder != "little":
                samples.byteswap()
            token.check()
            with wave.open(str(scaled), "wb") as stream:
                stream.setparams(params)
                stream.writeframes(samples.tobytes())
            source = scaled
        self.runner.run(["aplay", "-q", "-D", device, str(source)], token,
                        timeout=90, on_started=on_started)


@dataclass(frozen=True)
class VoiceTurn:
    transcript: str
    reply: str
    timings: dict
    warning: str | None


_AUDIO_FAILURES = (OSError, ValueError, VoiceError, wave.Error)


def run_voice(backend, token, audio_lock, stage, respond, await_display=None):
    """Record once, use the shared dialogue, then synthesize and play once."""
    started = monotonic()
    timings = {}

    def measure(name, run, *args):
        token.check()
        before = monotonic()
        try:
            result = run(*args)
            token.check()
            return result
        finally:
            timings[name] = round(monotonic() - before, 3)

    warning = None
    with TemporaryDirectory(prefix="pocket-web-voice-") as directory:
        capture, output = Path(directory) / "input.wav", Path(directory) / "reply.wav"
        try:
            measure("recording", backend.capture, capture, token, lambda: stage("listening"))
        except _AUDIO_FAILURES:
            raise VoiceInputError("마이크를 열거나 녹음하지 못했어요. 연결과 음성 설정을 확인해 주세요.") from None
        stage("transcribing")
        try:
            transcript = measure("asr", backend.transcribe, capture, token)
            if not isinstance(transcript, str) or not transcript.strip():
                raise VoiceError("Empty transcription")
            transcript = transcript.strip()
        except _AUDIO_FAILURES:
            raise VoiceInputError("음성을 글로 옮기지 못했어요. 마이크 가까이에서 다시 말해 주세요.") from None
        stage("thinking")
        reply, spoken = measure("dialogue", respond, transcript)

        def play():
            deadline = monotonic() + 3
            while not audio_lock.acquire(timeout=0.05):
                token.check()
                if monotonic() >= deadline:
                    raise VoiceError("Audio output is busy")
            try:
                measure("playback", backend.play, output, token, lambda: stage("speaking"))
            finally:
                audio_lock.release()

        if getattr(backend, "output_enabled", True):
            try:
                measure("tts", backend.synthesize, spoken, output, token)
            except _AUDIO_FAILURES:
                warning = "답변을 글로 표시했어요. 한국어 음성 합성 설정을 확인해 주세요."
            else:
                try:
                    if await_display is None or await_display():
                        play()
                    else:
                        warning = "답변은 대화 기록에 남겼어요. 화면 표시를 확인할 수 없어 음성을 건너뛰었어요."
                except _AUDIO_FAILURES:
                    warning = "답변을 글로 표시했어요. 스피커 연결과 소리 출력을 확인해 주세요."

    token.check()
    timings["total"] = round(monotonic() - started, 3)
    return VoiceTurn(transcript, reply, timings, warning)
