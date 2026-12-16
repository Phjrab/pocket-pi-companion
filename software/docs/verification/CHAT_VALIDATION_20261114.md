# Local chat, OpenAI settings and desktop app — 2026-11-14

This follow-up starts at `fb1c2de7361b95c5aa9f5ad7dd6ebbaf74be554f` on
`feat/pi-device-validation-20261114`. Automatic CI remains disabled; no manual
CI run was requested or started. Earlier HDMI acceptance remains recorded in
[the preceding report](PI_VALIDATION_20261114.md).

## Implementation

- Sensor-free text conversation now uses the existing Pi Qwen3-1.7B Q4_K_M
  model through a launcher-owned, loopback-only llama.cpp server. No additional
  model download, audio device or GPIO access was needed.
- Native chat includes scrollable history, input, send, cancel and an explicit
  screen-keyboard control. Voice and text share one cancellable worker; late
  responses cannot update a different character or a cancelled conversation.
- AI settings select local/OpenAI, edit the model, register a masked API key,
  retain it when the field is blank, or delete it. OpenAI uses the user-selected
  `gpt-6.1-terra`, Responses API, `reasoning.effort=none`, `store=false`, verified
  TLS and a fixed OpenAI endpoint. No fallback silently changes providers.
- Provider changes cancel pending work and clear all character histories. Up to
  four turns per character live only in app memory; conversation files are not
  written. The launcher discards model-server request logs.
- Credentials live outside the checkout in the Pi user's private 0700 folder,
  with 0600 files. They are access restricted, not encrypted. The user entered
  their key through a hidden-input Mac dialog; an existing authenticated SSH
  connection transferred it through stdin, not command arguments or a file.
  No key value was printed, captured or committed.
- A user-level desktop/app-menu shortcut starts the existing model and app,
  shows loading/cancel/error UI, prevents duplicate launches with an advisory
  lock and stops its own model process on normal close/interrupt. Existing
  settings, original art and downloaded models are preserved. No service,
  reboot, display-server change or automatic startup was introduced.

Usage, paths and API documentation are in [LOCAL_CHAT.md](../LOCAL_CHAT.md).

## Review and real-device findings

A0 alone used SSH and performed deployment. A1 owned the launcher/installer,
A2 the UI, A3 the backend/provider store, and A4 independent review. They used
the existing user-visible sidebar chats and separate file ownership in the
shared integration checkout.

| Role | Requested model / effort in this follow-up |
| --- | --- |
| A1 | `gpt-6.1-sol` / medium |
| A2 | `gpt-6.1-sol` / high, then `gpt-6-astra` / high for repeated actual OSK layout failures |
| A3 | `gpt-6.1-sol` / high for credentials, cancellation and provider integration |
| A4 | `gpt-6.1-sol` / high for independent review |

The chat messaging tool accepted those explicit settings; underlying engine
identity is not independently exposed. App-wide defaults were not changed.
The app's own `gpt-6.1-terra` selection is separate from these coding agents.

Independent review found and resolved a compact-mode bug: enabling OpenAI
after startup initially failed to add a touch-accessible conversation entry.
The entry is now always registered and routes to AI settings when disabled.
Review also identified malformed negative geometry strings; placement now
clamps those coordinates before composing Tk geometry.

Two early GUI runs returned positive widget-bound assertions but failed visual
inspection: Squeekboard covered the ordinary Toplevel while the fullscreen
root remained 1280×800. Root dimensions and mapped widgets did not establish
visibility. These are not counted as GUI acceptance. Actual diagnostic results
showed that labwc maximization places the dialog at `(0,62,1280,338)` above the
keyboard; hiding the keyboard gives 1280×738 and unmaximizing restores the
original dialog. The fix uses that standard window-manager behavior while the
app's keyboard control is active, and restores previous geometry afterward.

The desktop installer initially rejected Raspberry Pi OS's 0775 Desktop. It
now accepts group-write only after verifying the group is private to the
current user; shared groups and world-writable destinations remain refused.
Existing Desktop permissions are not changed.

## Acceptance results

- Pi full suite: **192/192 passed**, no failures/errors/skips, 5.843 seconds.
  [Full log](chat-20261114/pi-tests.txt).
- Mac full suite: **186 passed, six errors out of 192**, no skips, 4.199
  seconds. The six `test_voice` subprocess tests still hit the same baseline
  `os.killpg` permission restriction, including with escalation; those tests
  pass on Pi. No test was weakened or skipped. [Full log](chat-20261114/mac-tests.txt).
- Real local-model chat + Tk: **24 checks passed**, including actual response
  (5.358 seconds for one fixed fixture), cancellation without late memory,
  temporary synthetic-key registration/removal, provider history clearing,
  four app-region captures, and owned server shutdown. OpenAI HTTP was mocked
  and asserted unused. [Results](chat-20261114/chat-gui/result.json).
- The final compositor captures were visually inspected: both
  [conversation](chat-20261114/chat-gui/chat-with-keyboard.png) and
  [AI settings](chat-20261114/chat-gui/settings-with-keyboard.png) occupy
  1280×338 at `(0,62)` above the OSK. Input and action buttons remain visible.
  Credential fields were empty in captures; the synthetic key lived only in a
  disposable store, separately from the user's registered key.
- Existing HDMI/native/compact regression: **84 checks passed**, seven app
  captures. Includes all settings pages, character choice, fullscreen,
  resizing, windowed mode and clean exit. [Results](chat-20261114/hdmi-gui/result.json).
- Both desktop entries passed `desktop-file-validate`. Launch through `gio`
  started one app and one owned model server; a second lock acquisition was
  rejected. [Launch result](chat-20261114/desktop-launch-result.json).
- **Physical user acceptance:** the user closed the app, double-touched the
  desktop Pocket Pi icon to reopen it, and confirmed that the OpenAI chat
  input and send button remained visible above the screen keyboard. The
  response was “재실행·입력란·전송 버튼 모두 정상”. This confirms those flows,
  not an actual OpenAI inference response or Korean OSK composition.
- All **99 runtime/test/config/original-asset files** matched the local SHA-256
  manifest on Pi, with zero mismatches. [Manifest](chat-20261114/runtime-manifest.json),
  [verification](chat-20261114/chat-runtime-verification.json).
- `compileall` and `git diff --check` passed. A4 independently rechecked the
  final GUI and installer changes: 16 chat UI plus four installer tests passed,
  with no remaining actionable blocker identified in that review.

The user's private key is registered on Pi and the saved provider/model is
OpenAI / `gpt-6.1-terra`. No agent-generated paid inference was sent. The desktop
entry points to the existing deployment and preserves `touch-settings.json`.

## Limits

- Actual OpenAI conversation is not inferred from key registration or mocked
  HTTP tests. No paid OpenAI inference was triggered by registration/testing.
- The Pi has no confirmed microphone, external speaker or wired sensors. Real
  voice and peripherals remain disabled; their hardware acceptance is pending.
- Physical desktop relaunch and keyboard/control visibility were confirmed as
  above. Korean screen-keyboard composition and actual OpenAI responses have
  not been claimed as tested.
- Local-model samples establish integration, not a Korean quality benchmark,
  p95 latency or a sustained thermal/load certification.
