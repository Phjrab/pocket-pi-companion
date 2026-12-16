# HDMI + breadboard bring-up (2026-11-14)

The current app supports Chiikawa, Hachiware and Usagi. See the
[software quick start](../README.md#hdmi-quick-start) for the 2D, original
ASCII and 3D launch paths. The
[2026-11-15 five-character report](verification/FIVE_CHARACTER_INTEGRATION_20261115.md)
and [earlier 3D integration report](verification/APP_3D_SWITCH_20261115.md)
record the older builds tested at that time. The standalone 3D benchmark
measures its own viewer separately from the Tk application.

For original ASCII, verify the creator ZIP offline and pass the installed
directory as `--original-ascii-assets`. For 3D, pass the three reviewed GLBs
and `viewer/vendor` directory as `--three-d-assets`. Both optional browser
stages require Linux Chromium and X11/XWayland. The shipped local-chat profile
uses a bounded 90-second timeout. The app reads custom profiles as supplied.

Current target: Raspberry Pi 5, Raspberry Pi OS 64-bit, external HDMI display,
no custom PCB. Actual OS release, session, RAM, audio and owned sensors must be
inspected on the device. The existing REV E/SPI design remains historical and
`--mode pi` remains a separate legacy backend, not the HDMI entry point.

## 1. Start with no GPIO or sensors

From `software/`, in a Pi **local graphical desktop session**:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
python -m pocket_pi.app --mode hdmi --config config/hdmi.json \
  --assets assets/private_characters --fullscreen
```

Python 3.11+, Tk (`python3-tk` on Debian/Pi OS), and Pillow are required.
Check both `import tkinter` and `from PIL import ImageTk`: a distribution's
minimal Pillow package can omit the Tk bridge even when Tk itself is installed.
Install the complete Pillow wheel in the project venv instead of replacing
system Python packages.
Korean text needs a suitable font such as `fonts-noto-cjk`. The source checkout
must include the private character assets; missing originals are reported with
text, never replaced with invented character artwork. Voice is initially a
labelled demo, not working microphone/LLM/TTS inference.
The renderer also checks `~/.local/share/fonts/NotoSansCJK-Regular.ttc`, allowing
a user-scoped Noto CJK installation when system package installation is unavailable.

`--mode hdmi` never creates the SPI LCD/IRQ/backlight driver. Empty `peripherals`
imports no GPIO/I2C libraries and does not require `--hardware-confirmed`.
Legacy `hardware` settings are deliberately not applied in HDMI mode.

- Initial window example: `--window-size 1280x800`. The scene preserves the artwork's aspect ratio.
- F11 toggles fullscreen. Escape cancels the active interaction and exits fullscreen.
- Ctrl+Q or the window close button exits and cleans up app/peripheral resources.
- Existing keyboard/mouse controls still work. Pointer coordinates follow the
  actual viewport; black margins are not buttons.
- Compact mode uses a 320×240 logical scene. The expanded layout places native
  Tk controls around the available display area.
- HDMI monitor brightness must be changed on the monitor. The menu displays
  `MONITOR CONTROL` and does not cycle the old SPI PWM brightness value.
- Simulated T/D/L keys remain test inputs, not sensor measurements.

### Large touchscreen layout

On a window of at least 640×540, the expanded layout places native Korean
text and touch controls around the scene. Select characters and display modes
through the bottom controls and the settings drawer. Smaller windows use
the compact layout. Native text inputs retain their keyboard actions.

On a touch-only Pi, check whether the OS keyboard is occupying the work area
before judging window sizes. Folding the keyboard can restore the full area;
do not switch display servers or change monitor modes to work around it.

### Text conversation and desktop app

For actual text conversation without a microphone, use the
[local chat / OpenAI / desktop launcher guide](LOCAL_CHAT.md). The opt-in
`config/hdmi-local-chat.json` keeps audio and peripherals disabled. The launcher
starts an existing local model and the app together; a desktop shortcut is
available. AI settings select local inference or OpenAI and manage a private
API key. The user-selected OpenAI default is `gpt-6.1-terra`; saving a key does
not send a request. See [the device acceptance report](verification/CHAT_VALIDATION_20261114.md)
for actual results and remaining hardware limits.

The artwork stays original; native text/buttons are sharper than scaling the
old bitmap UI, but cached artwork resolution still limits character detail.

## 2. SSH workflow for Codex

Project validation policy: use local code checks and actual Pi verification as
the completion criteria. GitHub Actions push/pull-request execution is disabled
at the user's request; the retained workflow is manual-only and is not required
for routine completion. Do not trigger it unless the user requests CI again.
Keep code-test results, graphical-session checks and physical touch/audio/sensor
acceptance separate, and report environment errors or unverified hardware honestly.

1. Identify the machine running Codex and confirm it can reach the Pi. A private
   LAN IP is not generally reachable from a cloud worker. Do not expose SSH to
   the public Internet, disable host checking, change firewall/VPN settings or
   copy private keys just to bypass connectivity.
2. Use the user's confirmed host and account. Check the existing checkout,
   `git status`, OS/architecture, Python, disk, GUI session and audio devices.
   Preserve local changes and untracked device-specific configuration. Do not
   reset/clean the checkout or assume the default `pi` username.
3. Run unit tests and `--mode demo` through SSH first. SSH is a terminal;
   successful process startup is **not proof of physical HDMI output**.
4. For the GUI, use the active local graphical login session and its actual
   display/authentication environment. Do not assume DISPLAY=:0, X11 forwarding,
   Xauthority location, or that this installation uses X11 instead of Wayland.
   Do not use `xhost +`, run the GUI as root or switch the display server.
   If the correct session cannot be selected safely, ask the user to run the
   launch command in the Pi's local terminal.
5. Ask the user to confirm the actual HDMI screen, keyboard/mouse input and
   fullscreen exit. Then verify capture/playback and local voice models using
   [VOICE_BACKENDS.md](VOICE_BACKENDS.md). Model latency remains device-specific.

Reference: [Pi remote access](https://www.raspberrypi.com/documentation/computers/remote-access.html)
and [configuration](https://www.raspberrypi.com/documentation/computers/configuration.html).
No boot settings or automatic login/services are changed by this release.

## 3. Add only confirmed breadboard devices

Available adapters are currently buttons, an optional amplifier enable pin,
ADXL345 tilt and BH1750 light. They are **not** drivers for every kit sensor.
Do not auto-detect by energising unknown pins or copy the example into unverified
wiring. Check 3.3 V GPIO compatibility, power, common ground and pin numbering
with the actual modules first. GPIO configuration uses BCM numbers, not physical
header positions. Analog-only modules need suitable conversion hardware.

After confirming ownership/wiring, copy `config/hdmi.json` to a local config and
add only the desired entry. Examples below show configuration syntax, not a
claim that these pins match the user's breadboard:

```json
"peripherals": {
  "buttons": {"enabled": true, "pins": {"ptt": 5, "back": 6, "menu": 16}},
  "amp": {"enabled": false, "pin": 22},
  "adxl345": {"enabled": false, "bus": 1, "address": 83},
  "bh1750": {"enabled": false, "bus": 1, "address": 35}
}
```

Install `pip install -e '.[breadboard]'` only when using these interfaces, and
launch with `--mode hdmi --config /path/to/local.json --hardware-confirmed`.
The flag acknowledges prior electrical checks; it does not prove safe wiring.
With no peripherals enabled, no flag is needed. `enabled` must be a JSON boolean.
Unknown keys, duplicate GPIO, reserved GPIO 2/3 and overlapping I2C addresses
are rejected before any hardware is opened. Supported 7-bit addresses are
ADXL345 `0x53`/`0x1D` (JSON decimal `83`/`29`) and BH1750 `0x23`/`0x5C`
(`35`/`92`); other addresses are rejected, including otherwise valid I2C
addresses. These checks do not identify an unknown module at a supported
address. ADXL345 also checks its device ID before sending configuration writes;
BH1750 has no equivalent identity check in this adapter.

The default sensor bus is `1`. The GPIO conflict check reserves BCM 2/3 whenever
an I2C sensor is selected; it does not discover bus-to-pin mappings, active
overlays, or pins used by other applications. A different accepted `bus` number
does not establish that its pins are conflict-free. Verify the actual bus,
overlay and SDA/SCL wiring before enabling it; the app does not change overlays.

Unavailable or failing **selected** devices produce a terminal warning and are
disabled for this run. Other devices and the display keep running. No fake
sensor values are inserted. Inspect startup logs and `BreadboardHardware.status`;
restart after correcting a device. Do not claim hardware success because a
window opened despite a warning. Amp starts off and is disabled on cancellation
and exit. HDMI audio/USB audio need no GPIO amp-enable entry. Actual audio driver
and ALSA device configuration are separate from this flag.

On initialization failure, runtime failure or normal shutdown, a sensor that
may have entered measurement mode receives a best-effort stop command before
its bus handle is closed: ADXL345 standby or BH1750 power down. An ADXL345 ID
mismatch receives no writes. If stopping fails, a `shutdown unconfirmed`
warning is emitted and cleanup continues for other resources. Closing the host
bus handle is not a physical power disconnect, and these commands cannot
guarantee that a disconnected or failed module has stopped measuring.

Sensor reads and stop commands are synchronous. An exception disables the
affected component, but a slow or blocked I2C transaction can delay the GUI,
cancel input and shutdown until the call returns. There is no app-level I2C
deadline or worker isolation in this version. Mock error-isolation tests do not
prove responsiveness during a physical bus fault.

### Sensor expansion order

1. Establish sensor-free HDMI/input and the actual audio path first.
2. Confirm owned parts, module voltage compatibility and wiring. Add buttons
   only if needed; use an amp-enable entry only for a confirmed enable circuit.
3. Enable and verify one supported sensor at a time. Check its address, reported
   tilt/light values, disconnection behavior and restart before combining devices.
4. Before adding other sensor models, provide their explicit protocol/voltage
   requirements, initialization and shutdown contract, bus/pin allocation and
   mocked fault cases. Analog-only sensors need a separately chosen ADC.
   Investigate bounded I2C execution before relying on GUI cancellation during
   bus faults. Additional drivers and wiring remain future work.

Protocol references: [ADXL345 data sheet](https://www.analog.com/media/en/technical-documentation/data-sheets/adxl345.pdf)
and [Linux BH1750 driver](https://github.com/torvalds/linux/blob/master/drivers/iio/light/bh1750.c).

## Device acceptance checklist (2026-11-14)

- [x] Pi OS/architecture and local graphical session identified
- [x] Live HDMI-session startup, resize/fullscreen and synthetic input checked
- [x] Original assets visually confirmed in app-region captures
- [x] User confirms physical screen and character/settings/fullscreen finger input
- [ ] Actual microphone, speaker and volume tested
- [x] Local LLM text-only path measured (two samples, not quality acceptance)
- [ ] ASR/Korean TTS and complete voice round-trip latency measured
- [ ] Each selected sensor's wiring and values verified separately
- [ ] Power, thermals, disconnection/restart and long-running behavior checked

Unchecked items remain unverified. VM tests and mock devices are not electrical,
timing or hardware compatibility certification.

For the dated device-specific results, environment limitations and screenshots,
see [the Pi integration report](verification/PI_VALIDATION_20261114.md).
An HDMI video connection alone does not establish a working touch interface;
check the monitor's input connection and actual touch events separately.
