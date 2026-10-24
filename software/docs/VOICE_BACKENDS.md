# Local voice backends

This is an initial integration layer, not a bundled speech model or a tested
Raspberry Pi performance claim. No backend is downloaded, installed, started, or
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
before calling it. ASR output is limited to 16 KiB UTF-8.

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
`CommandTTS(command, voice="your-installed-korean-voice", language="ko")`
requires explicit configuration; a language tag cannot verify voice quality or
model provenance. Use a voice you are licensed/authorized to use, not an
unauthorized imitation of a real person's voice. Output is validated, then
atomically moved into place; failed generation does not replace existing output.
The destination directory must already exist.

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
