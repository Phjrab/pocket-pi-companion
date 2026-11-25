# Pocket Pi Companion software MVP

A local-first Python runtime for Raspberry Pi 5 with an external HDMI display and optional breadboard peripherals. The older REV E/SPI backend is retained separately. Text chat defaults to a local provider. The optional OpenAI provider requires explicit selection and a separately stored API key. The HDMI profile starts with voice and peripherals disabled.

## HDMI + breadboard (current direction)

Start with `python -m pocket_pi.app --mode hdmi --config config/hdmi.json --assets assets/private_characters --fullscreen` in the Pi local desktop. No GPIO/I2C is accessed by default. See [HDMI_BREADBOARD.md](docs/HDMI_BREADBOARD.md) for SSH/session handling, optional sensors, safe activation and unverified device checks. This is not an auto-deployment to the Pi.

### Launch the character stage

From the `software/` directory, a prepared cache can be selected explicitly. Use the reviewed Volume v3 model and viewer directory already on the private device.

```sh
python -m pocket_pi.app --mode hdmi --config config/hdmi-local-chat.json \
  --assets assets/private_characters --ascii-cache "$ASCII_CACHE" \
  --three-d-assets "$ASSETS_3D" --window-size 1280x800 --fullscreen
```

This command connects to a local model server when one is running. To start and stop an owned llama.cpp server together with the app, use the desktop shortcut or the following launcher. The four path variables are absolute paths to your prepared cache, GLB/viewer directory, llama-server binary, and GGUF respectively.

```sh
python scripts/run_local_chat.py --server "$LLAMA_SERVER" --model "$GGUF" \
  --config config/hdmi-local-chat.json --assets assets/private_characters \
  --settings ~/.config/pocket-pi/settings.json --ascii-cache "$ASCII_CACHE" \
  --three-d-assets "$ASSETS_3D" --window-size 1280x800 --fullscreen
```

Use 대화, 반응, 캐릭터 and 설정 at the foot of the stage. Display mode, fullscreen, diagnostics and exit are available in settings. Tap 취소 to stop an active conversation. The touch target layout adapts to 1280×800, 960×720 and 800×600. Character memories are separate and live in RAM. Favorites are stored per character and visual mode. See the [touch layout](docs/HDMI_TOUCH_UI_20261125.md) and [device verification](docs/verification/STAGE_ACCEPTANCE_20261125.md).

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

Settings are validated and atomically replaced at `~/.config/pocket-pi/settings.json`. Malformed files fail visibly instead of silently resetting preferences. Use `--settings` for another path. No chat history or audio recordings are persisted by this application. Temporary WAVs are removed after each turn. Only one turn runs at a time; cancel invalidates old result messages. Cancellation invalidates late replies and interrupts the owned local HTTP call. Shutdown waits up to three seconds for the worker. An incomplete model response is rejected before display, memory or speech.

## Characters and animation

The five 2D characters use source images or existing animation clips. Hachiware and Kurimanju retain background artwork in their web clips. Their sleep labels reuse other clips. **The earlier code-drawn substitute characters have been removed at the user's request.** Missing assets show a text-only missing-asset screen, never a substitute likeness. Runtime preserves original aspect ratio and applies whole-image bobbing/scale changes. Expressions come only from provided original frames. No invented eyes/mouth are drawn over the original, and no phoneme lip-sync is claimed.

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

`--hardware-confirmed` is an operator acknowledgement, not certification. This release does not modify OS boot configuration, install overlays or enable services. No autostart unit is installed. Use Ctrl+C to stop. ADC, I2S, SPI, sensor timing, thermals, actual frame rate and model latency require real Pi validation.

## Evidence

The [November 25 acceptance report](docs/verification/STAGE_ACCEPTANCE_20261125.md) identifies each tested commit, environment, model and measurement. The [November 14 VM report](docs/verification/HDMI_BREADBOARD_REVIEW_20261114.md) covers its earlier snapshot. CI runs by manual dispatch. Acceptance uses local and Pi results.


[TEST_REPORT.md](docs/TEST_REPORT.md), [state previews](docs/demo/contact-sheet.png), [settings](docs/demo/settings.png), [animation](docs/demo/animation.gif). Previews are actual rendered runtime output, not photographs of a physical board.

Transparent animation update:12APNG cutouts now replace GIFs in runtime emotion manifests. Original GIFs remain archived unchanged; CUTOUT_MANIFEST.json records provenance/transforms. Pillow preserves APNG alpha, duration, blend/disposal and excludes a separate default poster. Decoded-frame LRU cache is limited to32MiB; source image decoding and Python/Pillow overhead are additional, so this is not a total-process RAM limit. First loads/evicted reloads can pause the UI.


### Short conversation memory

Successful local voice turns now retain up to four turns / 8 KiB of UTF-8 content per character in RAM only. SETTINGS → CLEAR_MEMORY clears the current character and cancels its pending dialogue. See [CONVERSATION_MEMORY.md](docs/CONVERSATION_MEMORY.md) for privacy, byte limits, and VM tests. See the dated device report for measured recall and latency by model.

### Automatic ASCII display (desktop / HDMI)

The optional ASCII mode converts your local 2D sources to colored 90×54 ASCII using
glyph shapes, not hand-drawn replacements. It reads each registered character's
existing local manifest (or conventional mood filenames), respects composited
GIF/APNG frames and their per-frame duration, and reuses aliases. For split
still-frame sequences it uses the manifest interval. Run preparation in a
workspace with an authorized copy of the existing art, not in a Pi display loop.
Use the same original media you already have permission to use; no download,
art redistribution, or affected asset replacement is attempted by this feature.

From this directory, in the preparation environment where NumPy and
DejaVuSansMono are already available:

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
The preparation command and app use `~/.cache/pocket-pi/.ascii-cache` by default, so
the standard launcher needs no extra argument. If you choose another output
location, pass its path to the app via `--ascii-cache`. Restart the app after
regenerating the cache, and use a pre-ASCII settings backup or choose 2D
before reverting to an older app. The display menu cycles **2D → ASCII → 3D → 2D**.
The default stays 2D. Nothing converts at playback; the app decodes only
requested cached frames with a bounded image cache. Missing or broken cache
entries fall back to 2D with a clear label (not simulated ASCII). Existing
2D/3D art and favorite preferences are not replaced; screen cleaning keeps
its original 2D overlay. The clip timeline retains source delays, but the
existing 50 ms desktop refresh can skip shorter source frames. No NumPy is
needed on the playback machine.

### Volumetric ASCII for Chiikawa

Prepare the additional cache from the authorized Chiikawa GLB and use the *same* font for live/baked comparisons. The companion plays the prepared frames with Pillow. The other four characters continue using the 90×54 conversion. [Preparation and measurements](docs/verification/CHIIKAWA_ASCII_20261125.md) · [Action and fallback table](docs/verification/ACTION_ASSET_INTEGRATED_REVIEW_20261125.md)
