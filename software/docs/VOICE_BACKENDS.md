# Local voice backends

For the C920, Korean Piper voice, and desktop icon on the configured Pi, see the [Pi voice installation and measurements](../../docs/software_refresh/VOICE_ON_PI.md). The earlier text-only measurements below describe a separate setup.
No backend is downloaded, installed, started, or
paid for automatically. Python 3.11 standard library only; process management
requires Linux/POSIX with `waitid(WNOWAIT)` (the Raspberry Pi target is Linux).

## Contracts and setup

### ASR: whisper.cpp CLI

Install/build a trusted whisper.cpp release yourself and supply an existing
multilingual model file. English-only `.en` models are unsuitable for Korean.
`WhisperASR(executable, model, language="ko")` executes an argument list:

```
/path/to/whisper-cli -m /path/to/model.bin -f /path/to/input.wav -l ko -otxt -of /private/temp/transcript
```

`-otxt` requests a text file and `-of` supplies the output basename, so the
adapter reads `transcript.txt`, not console logging. The app contract deliberately
requires mono, 16-bit PCM WAV at 16 kHz, at most 120 seconds. Convert/capture audio
before calling it. ASR output is limited to 16 KiB UTF-8. An optional local
`voice.whisper_vad_model` enables Silero voice activity detection with the
whisper.cpp CLI. Empty and pathological repeated-character transcripts raise a
retry message before the dialogue model is called.

On Raspberry Pi OS, `audio.playback_device: "auto-hdmi"` checks the vc4 HDMI
cards for an audio-capable sink on each reply. An explicit ALSA device name
continues to select that device. When synthesis succeeds but HDMI playback
fails, the recognized question and generated answer remain visible in chat.

Official flag reference, checked 2026-10-21:
https://github.com/ggml-org/whisper.cpp/blob/master/examples/cli/README.md

### LLM: independently managed llama.cpp server

Run a locally installed server with an existing, suitably licensed GGUF model:

```
llama-server -m /path/to/model.gguf --host 127.0.0.1 --port 8080
```

Choose a model and supported chat template that actually handle Korean. The
adapter sends a non-streaming POST to
`http://127.0.0.1:8080/v1/chat/completions`, with `messages`, `model`, and
`max_tokens`. It reads `choices[0].message.content`. The default reply budget is
160 tokens. `LocalLLM(system_prompt="...")` configures the persona; change
`llm.system_prompt` only between requests, not while a request is running.
This endpoint shape is compatible with the OpenAI chat format but
there is no OpenAI API request, key, SDK, or cloud fallback.

Only numeric loopback HTTP addresses are accepted, including `[::1]`.
`localhost`, public/LAN addresses, user info, query strings, redirects, and
proxies are not used. The server must already be running, with models already
present: do not configure a model-router automatic download path. The configured
`model` must match your local server. A loopback address does not prove that an
independently configured server itself has no network access.

The adapter caps response bytes at 64 KiB and reply/input text at 16 KiB.
The `timeout` defaults to 20 seconds and is now an elapsed wall-clock budget,
including HTTP headers and response body, not a reset-on-each-byte inactivity
budget. A per-request watcher checks cancellation and the deadline every 20 ms
and shuts down the retained socket to interrupt blocked HTTP reads, including
`Connection: close` responses. Numeric-loopback connection establishment has a
separate maximum 250 ms timeout (or the shorter remaining request budget).
Cancellation/deadline cleanup joins the watcher and closes the connection before
returning. These are best-effort OS scheduling bounds, not hard real-time
promises. Cancellation wins if cancellation and deadline occur together.

Disconnecting the client does not guarantee that the independent model server
immediately stops generation or frees its model memory. Validate that behavior
with your chosen llama.cpp build. No new cloud endpoint, model download, or
background inference service is introduced.

Official endpoint and server reference, checked 2026-10-21:
https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md

### TTS: explicit, user-installed Korean voice

No Korean neural voice is bundled or implicitly selected. Configure a trusted
local executable or wrapper, an explicit Korean voice identifier, and an argument
list containing all three placeholders:

```
["/path/to/local-tts-wrapper", "--input", "{text_file}",
 "--output", "{output_wav}", "--voice", "{voice}"]
```

The wrapper must read UTF-8 text from `{text_file}`, use the specified locally
installed Korean voice/model, and write a complete PCM WAV to `{output_wav}`.
The wrapper must not use a cloud service or download models. This is a wrapper
contract, not a claim that any particular TTS engine supports these flags.
The general `CommandTTS` adapter accepts validated PCM WAV sample widths; the
companion app's volume/playback path specifically requires **16-bit PCM WAV**.
Configure an app TTS wrapper to produce 16-bit output. Other adapter callers
retain the existing general PCM contract.
`CommandTTS(command, voice="your-installed-korean-voice", language="ko")`
requires explicit configuration; a language tag cannot verify voice quality or
model provenance. Use a voice you are licensed/authorized to use, not an
unauthorized imitation of a real person's voice. Output is validated, then
atomically moved into place; failed generation does not replace existing output.
The destination directory must already exist.
Preflight and `CommandTTS` share placeholder validation: `{text_file:}`,
`{output_wav:}` and `{voice:}` are accepted as empty-format equivalents of the
plain placeholders. Nonempty format specifications, conversions, attribute
lookups and unknown fields are rejected before command execution.

An eSpeak NG setup, if separately configured by the user, is only a robotic
speech demonstration. It is not a character voice or a promise of Korean neural
TTS quality. No eSpeak preset is selected by this implementation.

## API and lifecycle

```
pipeline = VoicePipeline(asr, llm, tts)
worker = VoiceWorker(pipeline, max_pending=1)
future = worker.submit(input_wav, output_wav)
# Poll future.done() from the UI, then future.result().
worker.cancel_current()
worker.close()
```

`VoiceResult` has `transcript`, `reply`, and `wav_path`. `submit` never blocks:
`queue.Full` means the current bounded queue cannot accept more work. There is
one active request and at most `max_pending` waiting requests. `future.cancel()`
can cancel a queued request; `cancel_current()` signals the active request and
leaves queued work alone. `close()` cancels both and joins the thread. A timed-out
join raises `TimeoutError` rather than pretending shutdown succeeded. A running
cancelled request raises `concurrent.futures.CancelledError` from `result()`.

Subprocesses receive an argument array with no shell and run in their own POSIX
session. Cancellation, timeout, output overflow, and cleanup terminate the whole
process group with TERM then KILL. The group leader is observed with
`waitid(WNOWAIT)` and not reaped until group cleanup, preventing its PID from
being recycled before those signals are sent. Captured stdout/stderr is limited to 64 KiB.
Generated files are checked during execution and afterward (16 MiB WAV ceiling).
These are application limits, not an OS security sandbox: trusted subprocesses
can briefly overshoot between polls, create other files, or access the network.
Use OS-level disk quotas/network isolation if that enforcement is required.

Temporary transcript/text/synthesis files are deleted on exit. Final reply WAVs
remain at the caller's requested path; the caller owns deletion and audio
playback. Microphone capture, playback, face animation, and hardware drivers are outside
these adapters. LocalLLM accepts an optional bounded history snapshot; the app
owns its volatile per-character storage and lifecycle. See CONVERSATION_MEMORY.md. No transcript or reply is
logged by this module, and command-error messages do not expose process output.

## Verification

```
cd software
PYTHONPATH=. python -m unittest discover -s tests -p 'test_voice*.py' -v
```

Tests use fake backends plus harmless local Python subprocesses. Passing them
does not establish model accuracy, Korean voice quality, real-time speed, or
hardware behavior. Validate those on the actual device and chosen model builds.


### HTTP lifecycle regression checks (VM, no model required)

`tests/test_voice_http_lifecycle.py` starts ephemeral numeric-loopback HTTP
fixtures. It covers cancellation while waiting for headers, fixed-length and
EOF-framed bodies, trickling responses exceeding an elapsed deadline, worker
shutdown before TTS, pre-cancelled requests, and successful requests after an
error. It checks that watcher threads do not remain after completion.

Run just the model-free adapter suites (private character images not needed):

```sh
PYTHONPATH=. python -m unittest discover -s tests -p test_voice.py -v
PYTHONPATH=. python -m unittest discover -s tests -p test_voice_http_lifecycle.py -v
```

The broader `test_voice_motion.py` integration suite also needs the private
character pack. A text-only source snapshot cannot validate its image-dependent
paths. Loopback fixture latency is not Raspberry Pi inference latency.

A recorded x86_64 VM fixture run is in
`verification/voice-http-lifecycle-20261024.json`. It is a regression demonstration,
not a real-device or language-model benchmark. No hardware deployment was performed.

`LocalLLM(history=(("user", "previous question"), ("assistant", "previous reply")))`
accepts at most four complete alternating turns totaling 8,192 UTF-8 content
bytes. The adapter copies the snapshot and rejects malformed roles, odd-length
history, or oversized content before connecting. Omit history for stateless use.

### Staged acceptance without models or audio devices

1. Keep `voice.enabled` set to the JSON boolean `false` for the UI baseline.
   `--mode demo` exports simulated frames; interactive desktop/HDMI speech also
   remains a labelled simulation while voice is disabled. Neither demonstrates
   microphone capture, inference, or speaker playback.
2. Run `test_voice.py` for generated WAVs, mocked ASR/LLM/TTS, bounded worker
   submission and disposable subprocess cleanup. TTS cancellation during WAV
   validation must preserve an existing destination and remove temporary files.
3. Run `test_voice_http_lifecycle.py` for stalled/trickling loopback HTTP,
   cancellation and deadline cleanup. It starts no model server and sends only
   fixture text. The host must permit loopback binding and child-process signals;
   permission errors are test-environment failures, not passing checks.
4. Run `test_conversation_memory.py` for mocked recording/playback and per-character
   context. Require successful playback before committing memory; cancellation,
   failed stages, character changes and late events must not commit a turn.
   This suite does not open a microphone or play audio.
5. Before enabling real speech, separately confirm an actual ALSA capture device
   and playback device. An HDMI playback device alone does not provide a microphone.
   If capture is absent, keep real speech disabled and report capture acceptance
   as blocked. Model selection, installation and device tests are separate steps.

From `software/`, the model-free checks above can be run together:

```sh
PYTHONPATH=.:tests python -B -m unittest test_voice test_voice_http_lifecycle test_conversation_memory -v
```

Further app-level fault injection should cover invalid voice configuration before
recording, cancellation at each stage (including audio-enable acknowledgement),
shutdown with a still-running worker, and the TTS/playback PCM format boundary.
Passing adapter tests alone does not establish those app-level behaviors.

### Configuration preflight integration

`validate_voice_config(voice, audio)` performs no I/O, does not mutate its inputs,
and returns a strict boolean indicating whether real voice is enabled. Empty
objects or `enabled: false` need no models. Any supplied `enabled` must be a JSON
boolean. Enabled configurations require nonempty whisper executable/model and TTS
voice strings, a JSON command array with the three supported placeholders, a
numeric-loopback endpoint, integer recording duration 1..15, and nonempty audio
device strings. Omitted endpoint/model/audio fields retain the app defaults.
Paths need not exist on the validation host; this does not validate installation,
capture availability, Korean quality, model licensing or wrapper network access.

App integration must call this before recording. In `App.voice_turn`, immediately
after obtaining `cfg` and inside its existing exception handler, replace the
truthiness test with:

```python
acfg = self.config.get('audio', {})
enabled = validate_voice_config(cfg, acfg)
if not enabled:
    # existing labelled demo branch
    ...
```

Import the function from `.voice`. Reuse `acfg` below and read recording duration
as `seconds = acfg.get('record_seconds', 5)` after successful validation. This
rejects strings and booleans rather than coercing them with `int()`. A second
call from `main`, immediately after JSON loading and before hardware/App creation,
can reject invalid configuration at startup through `p.error(str(exc))`.
Until the app call is integrated, the helper alone does not prevent recording.

Run its I/O-free checks with:

```sh
PYTHONPATH=.:tests python -B -m unittest test_voice_config -v
```

### Pi text-only model acceptance

With an already verified local llama-server executable and GGUF, run from
`software/` (the output directory must be new):

```sh
python -B scripts/check_local_llm.py \
  --server /absolute/path/llama-server \
  --model /absolute/path/Qwen3-1.7B-Q4_K_M.gguf \
  --output /absolute/path/new-text-acceptance
```

The script refuses an occupied `127.0.0.1:18080`, starts its own CPU server with
three generation and batch threads (`-t 3 -tb 3`), context 2048, one slot,
GPU layers zero and thinking disabled,
then waits at most 120 seconds for health readiness. It calls the real
`LocalLLM` adapter twice with the same fixed Korean prompt (initial/warm), a
20-second request budget and 96 output tokens. `result.json` contains replies,
elapsed times, request/server configuration, errors and Linux process RSS/high
water mark in KiB where available; `server.log` contains server output. Prompt
cache reuse may affect the warm measurement. Success means both requests
completed and cleanup succeeded; a human must still assess Korean quality.

The script closes its server with TERM, waits up to five seconds, then uses KILL
and another bounded wait if needed. Failures produce a nonzero exit and JSON
when the new output directory can be created. It installs nothing, downloads no
models, starts no service and opens no microphone/speaker. The application can
keep `voice.enabled=false`. The first readiness includes model loading; this is
a text-only diagnostic, not a measured speech round-trip acceptance.

On 2026-11-14, A0 ran this script on the Debian 13 aarch64 Pi 8GB with the
existing UI running. The verified official b12375 ARM64 binary (MIT) and
Qwen3-1.7B Q4_K_M GGUF (Apache-2.0) completed two actual adapter requests:
readiness 4.629761 s; initial 4.705039 s; warm 4.688073 s. The request budget was
20 s, output cap 96 tokens, and no history was sent. Server peak RSS was
2,398,160 KiB, final RSS 2,376,512 KiB; these exclude UI/OS memory. Shutdown used
TERM with exit code 0, and no service was registered. The UI kept voice disabled.

See [raw result](verification/pi-20261114/llm-text-1/result.json),
[server log](verification/pi-20261114/llm-text-1/server.log), and
[model provenance, hashes and measurement limits](LOCAL_LLM_RECOMMENDATIONS.md).
The first reply was awkward Korean; successful API requests do not establish
language-quality acceptance. Two repeated-prompt samples do not establish p95,
TTFT or general throughput. Microphone capture, ASR, Korean TTS, playback and
end-to-end speech remain unverified; the device has no microphone/speaker.
