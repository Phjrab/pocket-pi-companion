# Pocket Pi integration and device validation — 2026-11-14

## Scope and source

Started from the live remote `feat/hdmi-optional-hardware-20261114` at
`c8cdae12f479c6019171fa18cdaa86a51e3207bc`. It is one documentation commit ahead
of the supplied `5c170b4d6224fc4e0799f28d159cecbc262fbe43`; both were preserved.
Integration branch: `feat/pi-device-validation-20261114`. No main merge, reset,
force push, existing checkout deletion, or original artwork replacement.

The user subsequently requested a UI designed for the larger touchscreen.
Results below distinguish the earlier compact UI milestone from that revision.

## Orchestration

Four ordinary sidebar chats were created in the existing robot dog project.
A0 assigned work and collected results directly; the user did not need to relay
role prompts. One shared, newly cloned checkout was used with explicit file
ownership. A0 alone owns integration commits and publication.

| Role | Final requested model / effort | Work and ownership |
|---|---|---|
| A1 | `gpt-6.1-sol` / medium | Pi environment report and live GUI verification script; initial read-only inspection used `gpt-6-luna` / medium |
| A2 | `gpt-6.1-sol` / high | Display, menu/render UI and HDMI tests; medium before the larger GUI redesign |
| A3 | `gpt-6.1-sol` / medium | Voice adapters, configuration tests and voice/model documentation |
| A4 | `gpt-6.1-sol` / high | Peripheral safety, mock tests, hardware guide and independent review |

Creation initially inherited the app default, which the user identified as
Astra. Follow-up tools accepted the explicit model/effort changes above. The
tools do not separately expose inference-engine model identity; acceptance of
the configuration change is the available evidence, not an independent engine
audit. No app-wide default was changed. A0 kept its session configuration.

A1 initially held the sole Pi access lease. After its deployment approval
review could not establish the original user's authorization in that role chat,
A0 took back the lease and executed the already requested deployment from the
original user-authorized chat. A1 then worked only on local files. A2/A3/A4 never
accessed GPIO or deployed to the Pi.

## Real environment and preserved state

See [environment inspection](PI_ENVIRONMENT_20261114.md). A0 additionally read
the device identity: Raspberry Pi 5 Model B Rev 1.0. A spot check after the
first GUI acceptance was 47.2 C, `throttled=0x0`, about 7.3 GiB available RAM,
47 GiB available disk, and no used swap. This is not a sustained load test or
cooler verification.

The user's touch-only monitor is an active 1280×800 HDMI output. QDtech MPI1001
USB input is enumerated. Enumeration and generated Tk events do not establish
physical finger-input acceptance. No microphone, external speaker, breadboard
device or sensor was confirmed connected. GPIO/I2C and real voice stay disabled.

The new deployment is `/home/pi/pocket-pi-validation-20261114`; source archive
deployment has no `.git` directory. Existing user projects/settings/models were
not replaced. Its `software/.venv` reads existing system Tk and has its own
Pillow 12.3.0. The first system Pillow lacked ImageTk, so that environment error
was corrected in the venv. No system Python package was replaced.

The system font install could not run without sudo credentials. Instead,
`fonts-noto-cjk` was downloaded through the configured OS package repository,
extracted in the validation folder, and its regular TTC added without replacing
existing files to the user's font directory. The renderer recognizes this
user-scoped font. No reboot, display-server switch, SSH exposure, firewall
change, service installation or GPIO activation was performed.

The SSH host-key mismatch was reported. At the user's explicit instruction the
old entry was backed up and replaced. Password authentication used a local
hidden-input dialog and a private SSH control socket; no credential was written
to source, test output, or command arguments.

## Compact UI milestone (before larger-screen redesign)

- Fresh original baseline on Pi: **97/97 passed**, no skips; see
  [baseline log](pi-20261114/baseline-tests.txt).
- Integrated fixes on Pi: **132/132 passed**, no skips; see
  [pre-redesign log](pi-20261114/pre-wide-ui-tests.txt).
- The same 132 tests on this Mac: 126 passed, six errors from `os.killpg`
  permission restrictions, including after an elevated retry. The original
  baseline has those same six errors. This is not reported as a local full pass.
  None of the previous missing-original-image failures recurred.
- Live Tk in the existing Pi Wayland/Xwayland session: **13 checks passed**.
  Window size, 4:3 viewport, menu/character input, F11, full-screen dimensions,
  Escape, touch-menu WINDOWED/QUIT and resource cleanup were checked with
  synthetic events. [Result and app-region screenshots](pi-20261114/gui-check-2/result.json).
- A0 visually inspected compositor captures of the original characters.
  Captures cover only the app's canvas, not unrelated desktop windows.

Independent review caught and resolved a cross-row touch-release bug (WINDOWED
press followed by QUIT release) and mismatched TTS placeholder validation.
Other fixes include cancelled-drag state, menu hit areas, missing-frame text
fallback, strict voice opt-in before recording, TTS cancellation before output
publication, worker shutdown reporting, sensor address validation and best-effort
sensor stop before bus closure. Existing character memory semantics remain.

## Larger-screen revision and final acceptance

Runtime implementation commit: `b4c4529` (the following report commit contains
documentation/evidence only). The final native UI uses a 1280×800 layout with a
large original-character scene, native Korean header/caption, character-accent
colors and 56-pixel controls. Character choice, favorite animation, clearly
labelled voice demo, cancellation, settings, fullscreen and exit are accessible
without a keyboard. Settings use three pages; below 960×720 the compact 4:3 UI
remains available. No new artwork or hardware-enabling UI was introduced.

- Final Pi suite: **139/139 passed**, zero failures/errors/skips, 5.269 s.
  [Full log](pi-20261114/final-tests.txt).
- Final Mac suite: **133 passed, six environment errors out of 139**, zero
  skips. The six process-signal permission errors are unchanged from baseline;
  all of those tests pass on the real Pi. [Full log](pi-20261114/mac-tests.txt).
- Live native/compact GUI: **82 assertions passed**, with seven app-region
  captures. Checks cover native geometry, button bounds/minimum height/font,
  all settings pages, character selection, fullscreen, compact resize,
  WINDOWED/QUIT and callback-error-aware shutdown.
  [Result](pi-20261114/gui-wide-2/result.json),
  [native home](pi-20261114/gui-wide-2/fullscreen-native.png),
  [settings](pi-20261114/gui-wide-2/native-settings-0.png).
- A0 visually inspected native home and settings captures for readable Korean,
  full controls, and original assets. The GUI is running in the existing local
  HDMI session with real voice and peripherals disabled.
- `compileall`, CLI help checks and `git diff --check` passed. A4 independently
  rechecked the cross-row touch and TTS fixes and found the native-button Space
  double-action bug; that fix was independently reverified using Tk's actual
  Tcl button binding. Safe global keys remain available.
- All **87 runtime/code/test/original-asset files** in the committed manifest
  matched SHA-256 on the deployed Pi, with zero mismatches.
  [Manifest](pi-20261114/runtime-manifest.json) and
  [device verification](pi-20261114/runtime-verification.json).

GitHub Actions was added for Python 3.11 and 3.13. The
[actual run on the code commit](https://github.com/Phjrab/pocket-pi-companion/actions/runs/43572091331)
failed **before any step started**: GitHub's annotation says recent account
payments failed or the spending limit must be increased. There were no runner
logs or test results. CI is blocked, not passed; the Pi results above are
independent. Account billing/limits were not changed.

The user subsequently chose local and Pi validation as the completion criteria
and requested that automatic CI be turned off. Push and pull-request triggers
were removed; the workflow is manual-only (`workflow_dispatch`). Routine work
does not require CI or account billing changes. Run it manually only if the
user requests it again.

The first large-UI GUI run failed because the visible OS keyboard reserved
screen area, reducing even a fullscreen root to 1280×338. Inspection showed
`sm.puri.OSK0.Visible=true`. A0 used the exposed `SetVisible(false)` method to
fold that keyboard temporarily; no display-server or keyboard settings were
changed. The original geometry checks were retained and passed afterward.

Native automated checks use synthetic Tk events and widget invocations, not
physical finger input. On 2026-11-14 the user separately confirmed that the
physical HDMI screen and all three finger-input flows worked: character
selection, settings open/next/close, and fullscreen switching. This completes
the physical display/touch acceptance for those flows. It does not establish
audio, sensor, long-duration or physical disconnect acceptance.

At the user's subsequent request to show the screen again, A0 confirmed HDMI
remained enabled at 1280×800 and restarted the exited app in fullscreen using
the saved user settings. No monitor mode, display server or boot setting changed.

## Local LLM text-only acceptance

The official llama.cpp ARM64 CPU release `b12375` (source
`9d25e0014c4b4b316873c01f4938c0e3c687287d`, MIT) ran on Debian 13 without added
system libraries. Its 18,963,094-byte archive matched SHA-256
`122ae6ea1a24d713ca9a3e9094fcc1c766e6547373a7356f97668f24310daf13`.
The ggml-org Qwen3-1.7B Q4_K_M distribution, Apache-2.0, revision
`daeb8e2d528a760970442092f6bf1e55c3b659eb`, is 1,282,439,264 bytes and matched
`d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5`.
The binaries and model are only in the new Pi validation folder, not Git.

With the UI running, CPU threads/batch threads 3, context 2048, one slot,
non-thinking mode and output budget 96, the actual `LocalLLM` adapter returned
two fixed Korean fixture responses in **4.705 s / 4.688 s**. Server readiness
took 4.630 s. Peak server-process RSS was 2,398,160 KiB (about 2.29 GiB).
The first answer was linguistically awkward. These two samples establish a
working local text path, not Korean-quality acceptance, percentile latency,
long conversations or an audio round trip.

The server listened only on `127.0.0.1:18080`, with web UI disabled; it exited
with code 0 after TERM in the harness cleanup. No inference service was left
running, and the companion's `voice.enabled` remains false.
[Measured result](pi-20261114/llm-text-1/result.json) and
[server log](pi-20261114/llm-text-1/server.log) contain only fixed test text.

## Remaining equipment-dependent work

Real microphone → ASR → LLM → Korean TTS → speaker latency/quality is not
validated. The LLM-only measurement above does not validate microphone capture,
ASR, Korean TTS, playback or full voice latency. No paid API or external voice
upload was introduced.
Sensor behavior is mock-validated only, with no electrical certification.
Long-running thermal/power behavior and physical disconnect recovery remain
unverified. The next device steps require an actual microphone/playback path
and a confirmed parts/wiring inventory; unconfirmed devices remain disabled.
