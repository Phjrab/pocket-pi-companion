# VM validation report

Date:2026-10-21 UTC. Python3.12.14, Pillow12.3.0. Assistant VM only; no Raspberry Pi or robot was accessed.

## Executed successfully

- `python -m unittest discover -s tests -v`: **35 tests passed**, 2.753s. Full names/results in [test-output.txt](test-output.txt).
- `python -m pocket_pi.app --mode demo --settings /tmp/pocket-demo-settings.json --assets assets/private_characters --output docs/demo`:24state PNGs, settings PNG, contact sheet andanimated GIF (120 source frames,113 encoded frames after identical-frame coalescing) generated.
- `python -m compileall -q pocket_pi`: passed.
- Visually inspected contact sheet and settings image:320×240 render content readable, no main-layout overlaps; original-asset loader is now used; earlier substitute drawing screenshots are superseded.

Coverage includes state transitions, delayed reactions, settings type/range rejection, atomic-write failure preserving existing file, persistence, menu events, RGB565 byte order, mocked SPI command/frame transfer, pinmap constants, calibration validation, stale worker result rejection and playback-enable acknowledgement. Voice tests cover bounded submission, cancellation, child/descendant process cleanup, bounded output, WAV validation, local HTTP loopback restriction, mock HTTP requests and explicit command-based TTS contracts.

The GIF shows all three themes with whole-image bob/scale and original expression-frame selection, from100ms source frames (GIF coalesces identical frames). It is runtime render output, not an AI-generated illustration or physical-screen recording. Demos intentionally use English simulation labels; Noto CJK is selected when installed for real Korean responses.

## Not validated / not complete

- No real SPI LCD/touch/GPIO/sensor/I2S, Pi5 thermal/frame-rate or hardware cleanup electrical test.
- No full-duplex Pi5 audio overlay supplied or proven. Touch calibration requires measured panel values.
- No real ASR/LLM/TTS weights downloaded or run; Korean model/voice quality and latency are unknown. The default conversation is explicitly simulated.
- Desktop Tk event loop is implemented but no desktop-window capture was executed in this VM; tested render exports are headless.
- No phoneme lip sync, wake word, acoustic echo cancellation, live voice conversion, conversational memory, hot-plug recovery or autostart service.
- Remote HTTP providers are intentionally unsupported; HTTP cancellation remains bounded by socket timeout rather than instant abort.
- Original-source images animate via whole-image bob/scale and supplied frame selection, not invented facial landmarks. Earlier code-drawn substitutes were removed. Asset provenance/usage conditions must be retained.

This is an integration-ready MVP, not a finished production appliance or a hardware acceptance report.

## Independent-review fixes

Regression tests now cover multiline Korean/CRLF replies (normalized before text width measurement) and light sensor polls not overwriting touch/tilt reactions. Darkness text is emitted only on entering DARK. Local LLM model ID is configurable via voice.llm_model.

## Original-asset correction

35tests pass after replacing all substitute character drawings with original PNG/GIF/manifest frame loading. Regression tests cover original frame selection, state fallback and directory escape prevention. Current screenshots were regenerated with the selected original-source asset directory; the displayed command uses its intended private repository location.

Original-source preview regenerated using official Chiikawa/Usagi standing stills and two-frame car pose sprite sheets, plus two user-supplied Speaki still expressions. Full source originals remain byte-for-byte preserved outside the repository pending private visibility confirmation. Verified GIF timing regression included.

## Interactive emotion update (supersedes previous test count)

40tests passed (2.761s) after pointer gesture recognition, priority/decay/cancel behavior, reaction strength and emotion demo settings, persona mappings, and source GIF emotion selection. Added12 internet-source GIFs across3characters with provenance in assets/private_characters/EXPANDED_SOURCE_CREDITS.json. GIF sources are not represented as official or licensed for redistribution. Cached decoded frames are reduced to172×146 while original GIFs are preserved. Python3.11 f-string syntax compatibility was checked during review.

Reproduce24second demonstration: `PYTHONPATH=. python scripts/render_interactions.py`. Outputs docs/demo/interactive-emotions.gif and interactive-emotions.png. No physical gesture, sensor, audio or LLM validation was performed.

## Transparent APNG update (latest)

43tests passed in2.767s. Added APNG duration/disposal/alpha-background composite, default-poster exclusion, and bounded32MiB LRU eviction/rejection regressions.12transparent APNG files replace runtime GIF selections; all813source frames and timing were verified by asset preparation, with original GIFs preserved. Regenerated24second interactive-emotions.gif and contact sheet use transparent runtime frames. Actual Pi RAM/latency and hardware remain untested.

APNG runtime integration measurement: all12 real files loaded through Renderer with alpha extrema0..255. Cached frames stayed below32MiB (maximum32,896,904bytes), VM process peak RSS51,436KiB, initial loads0.063..0.798seconds. Details: apng-runtime-check.json. This is implementer validation, not a completed new independent review or a Pi benchmark.

## Interaction-first update

Added exact bounded ASR-transcript intent routing before LLM, character/cancellation checks, same-emotion anti-restart and gesture cooldown, and reaction-relative playback clock. Added transcript-injection tests (no microphone/model), unsafe/non-request negative cases, clean animation vs touch-lock separation, priority/expiry and clock regression. See `reaction-test-output.txt` and `INTERACTIONS.md`; demo in `demo/reactions/`. Original source assets unchanged.
