# Local voice HTTP lifecycle: VM verification

Baseline: `479e91955b7f7d2fa31b00d558a03cdaf6e24d0f` (private main, read through connected GitHub on 2026-10-24).

## Change

LocalLLM now interrupts blocked HTTP reads on cancellation, enforces an elapsed
request deadline even if bytes trickle in, and closes the response as well as
its connection. It retains the socket for `Connection: close` responses and
joins its per-request watcher before releasing resources. Connection setup is
bounded to at most 250 ms; no cloud endpoint or model installation was added.

This benefits Cancel, character changes, and worker shutdown through their
existing cancellation token. It does not assert that the model server cancels
its computation when the client disconnects.

## Executed

- Existing voice adapter tests: 17/17 passed.
- New real loopback HTTP fixture tests: 6/6 passed, covering header/body/chunked
  stalls, EOF-framed responses, cancellation cleanup, slow trickle deadline,
  pre-cancelled requests, connection failure, recovery, worker shutdown, and
  not invoking TTS after cancellation.
- `compileall` for software/pocket_pi and software/tests: passed.
- `git diff --check`: passed.
- Independent review found an HTTPResponse socket retention issue in the first
  version. Explicit response closure plus a retained-response regression test
  corrected it before this report.

Fixture measurements are in `voice-http-lifecycle-20261024.json`: cancellation
returned approximately 20 ms after the cancel signal in this x86_64 VM;
180 ms trickle deadline returned after 182 ms. These are one-run regression
observations, not guaranteed real-time bounds or Raspberry Pi performance.

## Full-suite limits (not a full pass)

This workspace materializes only repository text files. Private image/CAD
binaries are not downloaded or modified. On the original source, the existing
suite ran 64 tests with 4 failures, 1 error, and 2 skips. With this patch, the full
suite ran 70 tests with the same 4 failures, 1 error, and 2 skips. All five issues
are in test_voice_motion and depend on absent private character images:

- test_captured_character_asset_lookup
- test_injected_asr_routes_before_llm_without_touch_lock
- test_no_asset_cooldown_priority
- test_queue_duplicate_and_mismatch_preserve_reaction
- test_gesture_repeat_and_animation_clock (missing speaki/happy.png)

No added test fails. Actual microphone capture, Korean ASR quality, local LLM
inference, TTS quality, I2S playback, GPIO/display operation, and Pi latency remain
unvalidated. No hardware was contacted or deployed to. No model was downloaded.

## Reproduce targeted checks

From software/:

```sh
PYTHONPATH=. python -m unittest discover -s tests -p test_voice.py -v
PYTHONPATH=. python -m unittest discover -s tests -p test_voice_http_lifecycle.py -v
```
