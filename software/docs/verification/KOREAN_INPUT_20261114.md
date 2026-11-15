# Korean / English touchscreen input — 2026-11-14

Follow-up to `376720a14601468e6a47c8caaee73ad38f0fa8c3`, on
`feat/pi-device-validation-20261114`. Automatic CI remains disabled and no CI
run was started. A0 alone accessed/deployed to the Pi.

## Findings and correction

The Pi uses labwc/Wayland with Xwayland, Tk, and Raspberry Pi Squeekboard
1.43.1-1+rpt1. Its selected source was `kr`, but its installed layouts had no
Korean layout or composition engine. The Pi fork loads its layouts from
`/usr/share/misc/squeekboard/keyboards`; the user directory requires an explicit
`SQUEEKBOARD_KEYBOARDSDIR` override in this version.

Installed Debian `ibus` and `ibus-hangul` with dependencies (eight new packages,
no upgrades/removals). The app's desktop launch command now optionally enables
XIM with `--input-method ibus`. No GTK module was forced. IBus composes Latin
keysyms from a two-set Korean-labelled Squeekboard layout into Korean text.

An initial `Hangul` keysym button produced `i` in a raw Tk input test and `ㅑ`
through Hangul composition. The observed failure was below the composition
layer; its exact upstream cause was not established. The tested workaround
uses F12 for the `한/영` button and adds F12 to IBus Hangul's switch keys,
preserving the existing Hangul and Shift+Space bindings. Physical F12 now also
switches input mode in this configured session.

The first workaround switched input but kept Korean labels. The opt-in
`scripts/ibus_layout_panel.py` now receives the IBus `InputMode` property and
sets the source to `kr` when checked or `us` when unchecked. Both layouts have
the same `한/영` function. It does not replace an existing IBus panel, inspect
typed text or log property contents. It provides no candidate/preedit panel UI.
This is for the dedicated touchscreen session: it replaces the input-source
list with one source and leaves the last language selected when it exits.

## Device configuration and reproduction

Device root: `/home/pi/pocket-pi-validation-20261114`.
The existing settings, model, artwork and private API key were preserved.
No chat/API request, GPIO access, reboot or display-server change was needed.

- User layouts: `~/.local/share/squeekboard/keyboards/{kr,kr_wide,us,us_wide}.yaml`.
  Other installed layouts are linked through for fallback. Korean labels use
  Latin keysyms; English labels remain normal. The toggle uses `keysym: F12`.
- `~/.config/labwc/environment` retains its previous contents and adds
  `SQUEEKBOARD_KEYBOARDSDIR=/home/pi/.local/share/squeekboard/keyboards` and
  `XMODIFIERS=@im=ibus`.
- Both Pocket Pi desktop entries were regenerated with `--input-method ibus`.
- IBus Hangul: `initial-input-mode='hangul'`,
  `switch-keys='Hangul,Shift+space,F12'`. IBus general:
  `preload-engines=['hangul']`, `use-global-engine=true`.
  `use-system-keyboard-layout` remains its original `false` value.
- `~/.config/autostart/pocket-pi-ibus.desktop` has this Exec entry:

```ini
Exec=/usr/bin/ibus-daemon --daemonize --xim "--panel=/usr/bin/python3 /home/pi/pocket-pi-validation-20261114/software/scripts/ibus_layout_panel.py" --emoji-extension=disable
```

The active session has that panel running separately against the already
started IBus daemon. The autostart entry passed `desktop-file-validate`;
re-login/reboot persistence has **not** been exercised. The entry starts only
the input method, not Pocket Pi itself. The original Squeekboard process was
restarted with the explicit user layout directory; the display session remained
running. Restarting this keyboard briefly hides it.

To reproduce the four layout files from the same installed templates, use a
**new** output directory, then inspect before choosing it as the keyboard path:

```sh
python3 software/scripts/build_korean_keyboard.py \
  --source /usr/share/misc/squeekboard/keyboards \
  --output /tmp/pocket-pi-keyboards-new
```

This builder does not activate layouts or overwrite an existing directory.
It rejects incompatible template widths. Derived layout files retain the
installed Squeekboard templates' GPL-3+ license; they are generated on the Pi,
not bundled as third-party templates in this repository. The builder's output
matched all four deployed layouts, ignoring comments and blank lines.

Configuration backups on the Pi are `korean-input-before.json` and
`labwc-environment-before-korean` under the device root. The original switch
keys were `Hangul,Shift+space`; this value is recorded here because the initial
JSON snapshot predates that change. To undo this dedicated-session setup,
restore the saved input-source/IBus values and environment, restore the original
switch keys, remove only the Pocket Pi IBus autostart entry, and regenerate the
Pocket Pi desktop shortcut without `--input-method`. Keep existing user files
and unrelated input-method configuration. Session process changes should be
performed when the keyboard is not in use.

## Validation

- Mac: six targeted tests passed (four desktop installer, two property mapping).
- Pi: the same six tests passed. The earlier full-suite result belongs to the
  preceding report; the full suite was not rerun for this input-only follow-up.
- Tk XIM composition: fixed input `gksrmf ` became `한글 `.
  [Result](korean-input-20261114/korean-input-result.json).
- Real Squeekboard buttons, clicked through a Wayland virtual pointer into a
  separate Tk entry, produced `ㅂ q ㅂ ` through two toggles.
  [Result](korean-input-20261114/korean-toggle-result.json).
- After display synchronization, five actual button-input steps alternated
  `us/kr/us/kr/us` with `q/ㅂ/q/ㅂ/q`. The first harness incorrectly required
  Korean as the starting mode and marked the run failed; the session was already
  in English. [Original result](korean-input-20261114/korean-sync-initial-result.json)
  is preserved. Each step was checked against its actual source, with either
  initial language allowed, and all five matched.
  [Validation](korean-input-20261114/korean-sync-validation.json).
- Visually inspected compositor captures of only the isolated test window and
  keyboard: [English](korean-input-20261114/english.png),
  [Korean](korean-input-20261114/korean.png). No user conversation/key was captured.
- Layout reproduction: four matches; existing output directory refused.
  [Result](korean-input-20261114/korean-layout-rebuild-result.json).
- **Physical acceptance:** after reopening the app's screen keyboard and
  toggling `한/영`, the user confirmed: “자판 표시와 입력 모두 정상”.

A1's installer work used `gpt-6.1-sol` / medium. Repeated Squeekboard/IBus
integration failures were escalated to A3 with `gpt-6-astra` / high. Final local
independent panel/installer review used A4 with `gpt-6.1-terra` / high and found
no blocking defect; its dedicated-session configuration caveats are documented
above. A0 checked the subsequently added layout builder against deployed files.
The messaging tool accepted those model/effort settings; underlying engine
identity is not independently exposed. A2 had no new assignment in this fix.
