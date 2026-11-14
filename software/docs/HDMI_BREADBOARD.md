# HDMI + breadboard bring-up (2026-11-14)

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
Korean text needs a suitable font such as `fonts-noto-cjk`. The source checkout
must include the private character assets; missing originals are reported with
text, never replaced with invented character artwork. Voice is initially a
labelled demo, not working microphone/LLM/TTS inference.

`--mode hdmi` never creates the SPI LCD/IRQ/backlight driver. Empty `peripherals`
imports no GPIO/I2C libraries and does not require `--hardware-confirmed`.
Legacy `hardware` settings are deliberately not applied in HDMI mode.

- Initial window: `--window-size 1280x720`; content stays 4:3, letterboxed.
- F11 toggles fullscreen. Escape cancels the active interaction and exits fullscreen.
- Ctrl+Q or the window close button exits and cleans up app/peripheral resources.
- Existing keyboard/mouse controls still work. Pointer coordinates follow the
  actual viewport; black margins are not buttons.
- The internal canvas remains **320×240**, scaled for HDMI; this is not a new
  native-HD-resolution artwork/layout implementation.
- HDMI monitor brightness must be changed on the monitor. The menu displays
  `MONITOR CONTROL` and does not cycle the old SPI PWM brightness value.
- Simulated T/D/L keys remain test inputs, not sensor measurements.

## 2. SSH workflow for Codex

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
No sensor enabled means no flag is needed. `enabled` must be a JSON boolean.
Unknown keys, duplicate GPIO, reserved I2C pins and overlapping I2C addresses
are rejected before any hardware is opened.

Unavailable or failing **selected** devices produce a terminal warning and are
disabled for this run. Other devices and the display keep running. No fake
sensor values are inserted. Inspect startup logs and `BreadboardHardware.status`;
restart after correcting a device. Do not claim hardware success because a
window opened despite a warning. Amp starts off and is disabled on cancellation
and exit. HDMI audio/USB audio need no GPIO amp-enable entry. Actual audio driver
and ALSA device configuration are separate from this flag.

## Remaining device acceptance checklist

- [ ] Pi OS/architecture and local graphical session identified
- [ ] HDMI startup, resize/fullscreen and input visually confirmed
- [ ] Original assets loaded without missing-asset messages
- [ ] Actual microphone, speaker and volume tested
- [ ] ASR/LLM/Korean TTS installed and latency measured
- [ ] Each selected sensor's wiring and values verified separately
- [ ] Power, thermals, disconnection/restart and long-running behavior checked

These are unverified until performed on the real Pi. VM tests and mock devices
are not electrical, timing or hardware compatibility certification.
