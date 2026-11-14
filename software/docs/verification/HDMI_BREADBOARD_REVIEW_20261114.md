# HDMI / optional breadboard review — 2026-11-14

## Scope and baseline

Source baseline: main `b2bf1339b09e96b2cc6ea7061df423c43399d3f5`.
Work performed in a Linux x86_64 VM, not on the user's Raspberry Pi. Because
shell Git authentication was unavailable, source text was obtained through the
connected GitHub API at the pinned commit. Publication builds on the original
Git tree, preserving all original binary assets and historical hardware files.
Other existing local project work was left untouched.

## Changes

- Added `--mode hdmi` with optional breadboard hardware independent of display.
- Empty shipped `config/hdmi.json` touches no GPIO or I2C; legacy SPI mode retained.
- Resizable/fullscreen Tk frontend, 4:3 letterboxing, mapped pointer coordinates,
  edge-clamped drag release, explicit fullscreen exit and Ctrl+Q cleanup.
- Explicit opt-in buttons, amp-enable, ADXL345 and BH1750; validate before access.
  Missing/failing selected peripherals warn and disable only that component.
- HDMI brightness labelled MONITOR CONTROL rather than pretending to set a
  GPIO backlight. No monitor/DDC commands are sent.
- Added bring-up guide for real SSH/display sessions and gradual device checks.
- Existing local voice adapters, character assets and legacy SPI implementation
  remain unchanged. No GPIO auto-discovery, OS overlays, login or network changes.

## Verification

Python 3.12; Pillow **12.3.0** in an isolated venv (within declared >=10,<13).

- `python -m unittest discover -s tests -p test_hdmi.py -v`: **17 passed**.
  Covers empty-hardware import isolation, configuration rejection, confirmation
  gates, component startup/runtime faults, cleanup, mocked adapter transactions,
  letterbox/portrait geometry, pointer boundaries, frontend init failures,
  HDMI brightness semantics and legacy Pi confirmation.
- `python -m compileall -q pocket_pi tests`: passed.
- `python -m pocket_pi.app --help`: passed.
- `python -m pocket_pi.app --mode demo --settings /tmp/pi-demo-settings.json --output /tmp/pi-demo`:
  passed without GPIO or display. Missing private images intentionally yield
  text-only placeholders; this is not a character-asset visual acceptance test.
- `git diff --check`: passed.
- Independent read-only review addressed partial Tk initialization cleanup and
  the misleading HDMI brightness control.

Full suite: **97 run, 90 passed, 4 failures, 1 error, 2 skipped**.
The five failing cases are the same missing-private-asset cases reproduced on
unmodified text-only baseline (80 run, 73 passed, 4 failures, 1 error, 2 skipped):

- test_voice_motion.VoiceMotion.test_gesture_repeat_and_animation_clock (error)
- test_voice_motion.VoiceMotion.test_captured_character_asset_lookup
- test_voice_motion.VoiceMotion.test_injected_asr_routes_before_llm_without_touch_lock
- test_voice_motion.VoiceMotion.test_no_asset_cooldown_priority
- test_voice_motion.VoiceMotion.test_queue_duplicate_and_mismatch_preserve_reaction

Do not interpret the focused pass as a full-suite pass. The original binary
assets were not downloaded into this VM source snapshot; no asset checks were
weakened or skipped to obtain a green result.

## Unverified / acceptance still required

- Native Tk GUI visual execution: this VM has no active display server. An
  isolated Xorg dummy attempt failed to open local sockets. GUI geometry and
  cleanup are unit tested, not claimed as visually verified on a live desktop.
- Physical HDMI display/session, fullscreen/window manager and touch device.
- Pi 5 ARM64 GPIO/lgpio, I2C modules, wiring, amplifier electrical behavior.
- Real microphone/speaker, ASR/LLM/Korean TTS models and latency.
- Full-suite asset tests against the complete private checkout on the Pi.

No physical device deployment, model download or automatic boot service was
performed. Follow `docs/HDMI_BREADBOARD.md` for device acceptance.
