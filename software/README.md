# Pocket Pi Companion software MVP

A local-first Python runtime for Raspberry Pi 5 with an external HDMI display and optional breadboard peripherals. The older REV E/SPI backend is retained separately. Text chat defaults to a local provider. The optional OpenAI provider requires explicit selection and a separately stored API key. The HDMI profile starts with voice and peripherals disabled.

## HDMI quick start

Run the app from `software/` in the Pi's local graphical desktop session.
The product roster is **치이카와 (Chiikawa), 하치와레 (Hachiware), 우사기
(Usagi)**. An HDMI launch with the basic profile starts in the saved
display mode, or in 2D on a fresh settings file.

```sh
python -m pocket_pi.app --mode hdmi --config config/hdmi.json \
  --assets assets/private_characters --window-size 1280x800 --fullscreen
```

Open **캐릭터** to select a character and **설정 → 캐릭터 표시** to switch modes.

| Display | Source and requirements | What the stage shows |
|---|---|---|
| **2D** | Supported character folders under `--assets` | Local image and animation manifests. This mode works without Chromium. |
| **ASCII** | Verified creator archive installed with `--original-ascii-assets`, Linux Chromium, and an X11/XWayland desktop session | Original JavaScript renderer in the Tk stage. Idle plays the creator's loop. Favorites select `blink`, `hop` or `turn`. Conversation status stays in the app UI, and animation off holds the finished pose. |
| **3D** | Private `--three-d-assets` directory plus Chromium/X11 or XWayland | Local GLBs for Chiikawa, Hachiware and Usagi, with the clips available in each model. [3D clips and timing](docs/THREE_D_ANIMATION.md) |

The expanded stage handles the 1280×800, 960×720 and 800×600 layouts.
Smaller windows can also show original ASCII, with a **설정** button above
the compact stage. The original stage pauses and hides while a native
menu, chat, settings dialog or screen wipe is active. While preparing or
pausing, the app keeps the stage clear and shows a status notice. If the
original bundle is missing, invalid or fails to start, the app explains the
failure and uses the regular display for that character. The regular display
uses a compatible ASCII cache when available and otherwise shows 2D. An
unavailable 3D view falls back to 2D with a notice.

Use **반응 → 즐겨찾기 선택** to choose an original ASCII motion and
**즐겨찾기 재생** to play it once. The lowercase `f` shortcut plays the
saved favorite from the stage. When no supported favorite is saved, the
app chooses `blink`. From the stage, `Shift+Enter` opens the native quick
actions dialog. It accepts **즐겨찾기**, **화면 닦기** or **설정**. Use
**취소** to stop an active conversation. [Touch layout](docs/HDMI_TOUCH_UI_20261125.md)

[Current character, mode and motion matrix](docs/CHARACTER_MOTION_SUPPORT.md)

### Offline original ASCII installation

Copy the reviewed `ascii-meokjakgwi-code.zip` to the device. Set
`ORIGINAL_ZIP` to the local file and `ORIGINAL_ASCII` to a new private
directory, then run the installer from `software/`.
[miya__dev's release page](https://miya-prompts.pages.dev/ascii-chiikawa)

```sh
python -m pocket_pi.original_ascii --root "$ORIGINAL_ASCII" --zip "$ORIGINAL_ZIP"
python -m pocket_pi.original_ascii --root "$ORIGINAL_ASCII" --verify
```

The installer checks the pinned archive and page hashes, preserves the ZIP,
`README.txt`, `drawing.js` artwork data and renderer source, and records file
hashes in `manifest.json`. It installs all three characters by default. An
existing install is left intact. To move from the earlier Chiikawa-only
install, use a new directory and point the launcher at it after verification.

The app executes the installed creator source on loopback and needs no
internet connection for playback. Keep the original notice and the credit
to **miya__dev** with the archive. The notice describes unofficial fan-made
work for noncommercial use, with character rights held by the original
creators. Keep the archive, extracted art and captures in private storage.
[Host and rendering details](docs/ORIGINAL_ASCII_HOST.md) ·
[Source verification](docs/verification/ORIGINAL_ASCII_THREE_20261125.md)

### Launch with original ASCII, optional 3D and local text chat

Use the same verified directory for `ORIGINAL_ASCII`. If using 3D, set
`ASSETS_3D` to a private directory with the following files.

```text
chiikawa.glb
hachiware.glb
usagi.glb
viewer/vendor/three.module.js
viewer/vendor/GLTFLoader.js
viewer/vendor/BufferGeometryUtils.js
```

Use the basic HDMI profile to open the stage without a model server.

```sh
python -m pocket_pi.app --mode hdmi --config config/hdmi.json \
  --assets assets/private_characters --original-ascii-assets "$ORIGINAL_ASCII" \
  --three-d-assets "$ASSETS_3D" --window-size 1280x800 --fullscreen
```

If a compatible loopback model server is already running, use
`config/hdmi-local-chat.json` in the command above. To start and stop a local
llama.cpp server with the app, point `LLAMA_SERVER` at the local executable
and `GGUF` at the installed model.

```sh
python scripts/run_local_chat.py --server "$LLAMA_SERVER" --model "$GGUF" \
  --config config/hdmi-local-chat.json --assets assets/private_characters \
  --settings ~/.config/pocket-pi/settings.json \
  --original-ascii-assets "$ORIGINAL_ASCII" --three-d-assets "$ASSETS_3D" \
  --window-size 1280x800 --fullscreen
```

Omit `--three-d-assets` if you only plan to use 2D and ASCII. The cached
ASCII fallback uses its standard directory unless you supply
`--ascii-cache /path/to/private-cache`. The local chat profile has voice
and peripheral access disabled. [Text chat and launcher details](docs/LOCAL_CHAT.md) ·
[HDMI and optional hardware](docs/HDMI_BREADBOARD.md)

For an existing Pi installation, the opt-in `--side-by-side` flag on
`scripts/install_desktop_entry.py` creates **Pocket Pi (후보)** with a separate
launcher and icon. Pass the new release's asset paths and a separate copy of
the existing settings file with `--settings`. On that Pi, open **Pocket Pi
(후보)**, select **캐릭터**, then choose **ASCII** in **설정**.

On the existing Pi Korean touchscreen setup, pass `--input-method ibus` to
the installer. The shortcut can restart the configured Pocket Pi IBus panel
when the daemon has exited and restore the user's Hangul engine selection.
The launcher recognizes the existing Pocket Pi autostart entry and uses the
panel script shipped with the candidate. An active input method keeps its
current engine. [Korean input and Pi verification](docs/verification/THREE_ORIGINAL_FINAL_20261126.md)

## Quick start (desktop or VM)

Python 3.11+ and Pillow are required. From this directory:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -e .
python -m pocket_pi.app --mode demo --output demo-output
python -m pocket_pi.app --mode desktop
python -m unittest discover -s tests -v
```

Desktop requires Tk (`python3-tk` on Debian). Install `fonts-noto-cjk` for Korean text. Demo export needs neither a display server nor GPIO. Dependencies are version-ranged, not a reproducible lock; see test report for versions actually tested.

Keys: Space starts a five-second dialogue capture (or explicitly labelled simulation), Tab switches character, M opens settings/advances row, Space changes selected value, Escape cancels/closes. T simulates tilt; D/L simulate dark/light. Click the top bar for settings. Settings include character, volume, brightness, animation, dialogue, pixel mode, reaction intensity and an emotion demo. See [INTERACTIONS.md](docs/INTERACTIONS.md) for tap/doubletap/hold/pet gestures. Mouse/touch selects and changes a row. On hardware MENU advances, PTT changes, BACK closes; brightness and volume cycle 0..100 in ten-point steps.

Settings are validated at `~/.config/pocket-pi/settings.json` and saved
atomically when you update them. If an older file selects one of the retired
characters, the app loads Chiikawa and ignores only the retired characters'
favorites. Favorites for the three supported characters and unrelated settings
stay intact. Reading the file leaves it in place. Use `--settings` for another
path. Malformed files report an error. No chat history or audio recordings are persisted by this application. Temporary WAVs are removed after each turn. Only one turn runs at a time; cancel invalidates old result messages. Cancellation invalidates late replies and interrupts the owned local HTTP call. Shutdown waits up to three seconds for the worker. An incomplete model response is rejected before display, memory or speech.

## Characters and animation

The three 2D characters use source images or existing animation clips.
Hachiware's web clips can retain their source background. Missing art
gets a text notice. The renderer preserves the source aspect ratio and can
apply whole-image motion. The original ASCII stage and the 3D stage use
their own sources and supported motions.

`config/personas.json` is an editable example. Use `--personas config/personas.json` after editing; installed defaults are packaged in `pocket_pi/config/`. Tone, reaction text and system prompts are project interpretations, not canon. Source images do not establish personality facts.

Use `--assets /path/to/private-skins`. After the repository is confirmed private and the source asset pack is included at `assets/private_characters`, run `python -m pocket_pi.app --mode desktop --assets assets/private_characters` (or add the same option to demo/Pi mode). This path is not silently auto-loaded, keeping asset use explicit. Each character directory accepts `idle.png`, `touch.png`, etc., or GIFs. States: idle, listen, think, speak, touch, tilt, dark, error. Missing states fall back to idle. Optional `animation.json` defines original frame sequences:

```json
{"states":{"idle":{"frames":["original-1.png"],"frame_ms":250},"touch":{"frames":["original-2.png"],"frame_ms":250}}}
```

Frames are selected without altering faces. GIF frame delays are preserved with a20ms minimum. Limits:240 GIF frames,40million decoded source pixels per file (HDMI scene frames are sized for the viewport within the byte budget, and the compact preview has a 172×146 cap); manifest sequences permit120entries,64KiB manifest. Every source asset must have recorded provenance and usage conditions. Publicly viewable does not mean openly licensed; a private repository or personal use does not itself grant redistribution rights. Keep originals and credits together, preserve original bytes and do not commit assets publicly. Use only material allowed for the intended use. No image downloading is performed by the app.

## Real local dialogue

Read [VOICE_BACKENDS.md](docs/VOICE_BACKENDS.md). The shipped config has voice disabled and honestly shows a simulated conversation. Enabling voice requires installed whisper.cpp, a locally stored model, a running loopback llama.cpp server, an explicitly configured TTS command/voice and working ALSA audio. No model is bundled or downloaded automatically. Set voice.llm_model to the model identifier accepted by your local server (default local). Korean TTS must be installed and separately verified; no Korean voice quality/performance claim is made.

The app records bounded 16 kHz mono WAV input with arecord, transcribes, generates a response, synthesizes a WAV and plays it using aplay. It applies persisted volume as actual 16-bit PCM gain, not just a UI icon. Amp enable is acknowledged by the main loop before playback and disabled on cancellation/exit. Recording is fixed duration, not VAD or hold-to-talk. Audio input/output device names are configurable. See adapter docs for cancellation limitations.

## Legacy SPI/REV E hardware bring-up

Read [HARDWARE.md](docs/HARDWARE.md) first. `pip install -e '.[pi]'` installs optional interfaces. Do not start Pi mode on unverified wiring. Only after electrical/pinmap/power checks:

```sh
pocket-pi --mode pi --config config/example.json --hardware-confirmed
```

`--hardware-confirmed` is an operator acknowledgement, not certification. This release does not modify OS boot configuration, install overlays or enable services. No autostart unit is installed. Use Ctrl+C to stop. ADC, I2S, SPI and physical sensor timing still require verification with the connected parts. The HDMI candidate's [Pi measurements](docs/verification/THREE_ORIGINAL_FINAL_20261126.md) cover renderer timing, temperature, memory and local text generation.

## Evidence

The [three-character Pi report](docs/verification/THREE_ORIGINAL_FINAL_20261126.md)
records the tested product revision, local model timings and resource use. The
[baseline and rollback instructions](docs/verification/THREE_ORIGINAL_PI_20261125.md)
identify the previous installation and its desktop shortcut.
The [three-character original ASCII report](docs/verification/ORIGINAL_ASCII_THREE_20261125.md)
records the source identity and local browser comparisons. The
[November 25 stage report](docs/verification/STAGE_ACCEPTANCE_20261125.md)
records device results by tested commit, including the earlier Chiikawa
app check. The [November 15 five-character report](docs/verification/FIVE_CHARACTER_INTEGRATION_20261115.md),
the [previous GLB-to-ASCII comparison](docs/verification/CHIIKAWA_ASCII_20261125.md),
and the [November 14 VM report](docs/verification/HDMI_BREADBOARD_REVIEW_20261114.md)
describe historical versions. CI runs by manual dispatch.


[TEST_REPORT.md](docs/TEST_REPORT.md), [state previews](docs/demo/contact-sheet.png), [settings](docs/demo/settings.png), [animation](docs/demo/animation.gif). Previews are actual rendered runtime output, not photographs of a physical board.

Six reviewed APNG cutouts are listed in the active legacy 2D asset index. Original GIFs remain archived unchanged; CUTOUT_MANIFEST.json records provenance/transforms. Pillow preserves APNG alpha, duration, blend/disposal and excludes a separate default poster. Decoded-frame LRU cache is limited to32MiB; source image decoding and Python/Pillow overhead are additional, so this is not a total-process RAM limit. First loads/evicted reloads can pause the UI.


### Short conversation memory

Successful local voice turns now retain up to four turns / 8 KiB of UTF-8 content per character in RAM only. SETTINGS → CLEAR_MEMORY clears the current character and cancels its pending dialogue. See [CONVERSATION_MEMORY.md](docs/CONVERSATION_MEMORY.md) for privacy, byte limits, and VM tests. See the dated device report for measured recall and latency by model.

### Prepare an optional ASCII fallback cache

For the fallback path, compile the supported local 2D images and their
manifest timings into ASCII frames. Prepare the cache where NumPy and a
suitable DejaVu Sans Mono font are installed, then point the app at the
resulting directory.

```sh
python -m pocket_pi.ascii_prepare --assets /path/to/local/authorized/art \
  --output ~/.cache/pocket-pi/.ascii-cache \
  --font /usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf
```

Preparation reports each character's available and unavailable states and
returns nonzero if any character could not be compiled for idle. Keep the
result private and out of source control (the default example names the
directory `.ascii-cache`). A rerun writes an independent generation and
publishes its index atomically; old generations are not automatically removed.
The preparation command and app use `~/.cache/pocket-pi/.ascii-cache` by
default. Use `--ascii-cache` to choose another directory and restart after
regeneration. The fallback reads cached frames and retains the source delays.
No NumPy is needed for playback.
