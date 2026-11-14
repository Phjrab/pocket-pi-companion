# Pi environment inspection — 2026-11-14

Initial read-only SSH inspection; source baseline:
`c8cdae12f479c6019171fa18cdaa86a51e3207bc`.
Reviewed `HDMI_BREADBOARD.md` and `HDMI_BREADBOARD_REVIEW_20261114.md`.
No applicable AGENTS.md found in the checkout or its ancestor paths.

## Observed environment

- Debian GNU/Linux 13 (trixie), release 13.7; aarch64.
- Kernel: 6.18.50+rpt-rpi-2712.
- RAM 7.9 GiB total / 7.4 GiB available; swap 2 GiB unused at inspection.
- Root filesystem 57 GiB total / 48 GiB available.
- Python 3.13.5 at `/usr/bin/python3`.
- Initial system imports: Tk 8.6, Pillow 11.1.0. The completed venv now uses
  Pillow 12.3.0 including ImageTk; system packages were not replaced.
- Initially no Korean fonts. User-scoped Noto CJK was subsequently installed
  and Korean glyphs verified in actual GUI captures.
- ALSA playback: vc4-hdmi-0 and vc4-hdmi-1; no capture hardware listed.
- DRM HDMI-A-1 disconnected; HDMI-A-2 connected.
- pi-owned labwc PID 1342 and wf-panel-pi PID 1504 observed.
- Selected panel environment: DISPLAY=:0, WAYLAND_DISPLAY=wayland-0,
  XDG_RUNTIME_DIR=/run/user/1000, XAUTHORITY=/home/pi/.Xauthority.
- `/run/user/1000/wayland-0` and `/tmp/.X11-unix/X0` sockets exist.
- `grim` and `wlr-randr` installed. Completed captures are restricted to the
  app content region to exclude unrelated windows.
- No .git directories found under `/home/pi` through depth 3. This bounded
  search does not establish that no other checkout exists.

## Deployment and execution state

New directory: `/home/pi/pocket-pi-validation-20261114`; initial transfer used
`git archive` of the fixed baseline SHA, including original assets. A0 then
updated only this task's runtime files with the integrated revision. Archive
deployment has no .git metadata. Dedicated `software/.venv`, with no breadboard
extras. Shipped hdmi.json has empty peripherals and voice disabled.

## A0 deployment update (reported by A0; not rerun by A1)

A0 completed deployment after reviewing direct user authorization in its chat:
`/home/pi/pocket-pi-validation-20261114/software`, fixed c8cdae1 software archive
including original assets, without Git metadata. Dedicated venv uses
`--system-site-packages`; Pillow 12.3.0 installed via pip in that venv.
Baseline unittest: **97/97 passed**, as reported by A0.

A0 confirmed actual GUI access through DISPLAY=:0, screen 1280x800 with
Wayland/labwc. System package changes required a sudo password and were not
performed. A0 downloaded fonts-noto-cjk and installed only
`~/.local/share/fonts/NotoSansCJK-Regular.ttc`; fc-list confirmed it.

A0 identified QDtech MPI1001 USB 0484:5750, `/dev/input/event5`, mouse0,
ABS with direct input property. User reports HDMI touch only, no microphone,
keyboard or mouse. The user subsequently confirmed the physical screen and
character selection, settings navigation and fullscreen touch controls worked.

## Local acceptance harness

`software/scripts/check_hdmi_session.py` requires explicit --assets and a new
--output directory. It uses real App/TkDisplay with empty peripherals, disabled
voice and temporary Settings. It records live geometry, synthetic menu and
character input, F11/Escape, and close cleanup. Missing GUI fails with nonzero
exit and result JSON; it is not a headless substitute.

Optional --capture-grim restricts capture to the actual app root content region and
requires one unscaled, unrotated compositor output at origin plus app focus.
Capture failure fails the requested acceptance run. No desktop-wide fallback.

A1 performed local syntax and --help checks. A0 completed live native/compact
GUI checks (82 assertions), app-region screenshot inspection, full Pi suite
(139/139), and local LLM text-only checks. The actual UI remains running in the
local graphical session. User confirmation of the physical screen and three
finger-input flows was received on 2026-11-14. See [final integration evidence](PI_VALIDATION_20261114.md) for scope
and limitations.
