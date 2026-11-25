# Chiikawa volumetric ASCII · 2026-11-25

The existing HDMI ASCII mode plays an optional Chiikawa Volume v3 layer from the private ASCII cache. The layer uses the supplied rig, materials and morph targets. The cache has a 135×90 dark glyph grid. The old index and its white 90×54 clips remain available for other characters, for a Chiikawa action authored only in that index, and when the volume layer is unavailable.

The master is `chiikawa.glb` from `pocket_companions_volume_v3_five.zip`, SHA-256 `c152b9315aafc682dbfab7d3e8cc442fb2ce64ff4d34d81474536dd3a472bd71`. The compiler checks that exact asset. It renders 8,100 triangles, 4,580 vertices including UV splits, nine bones, and the existing Blink, Talk and Smile morphs. Mesh normals determine a left-facing light with three tonal bands. Depth seams separate the shoulders, head and feet. The first idle pose sets the orthographic camera, scene center and floor. The camera never refits per frame. The turn rotates the mesh 360° about the vertical axis over three seconds. The hop uses the original rig translation. Source model and generated renderings belong in the private project.

The [reference scene](https://miya-prompts.pages.dev/ascii/chiikawa.html) has a 154×93 grid, dark stage, directional shading, front-only facial marks and a fixed floor. We compared its captured front, blink, side, rear and hop with the supplied GLB at the same display scale. The GLB retains its separate round ears, round eyes, cocoa mouth, pink cheeks, smaller hands and feet, and rounder silhouette. Front rendered eye highlights and mouth survive the 270px reduction. Blink closes the eyes without moving the measured footprint. Cheek markings disappear in the rear view. The local mesh bounds end at y=243 of 270px for front, blink, touch, side and rear. The hop sample ends at y=227, a 16px lift. The reference's floor is row 85 of 93 and hop ends at row 75. The authored hop is shallower than the reference. The volume layer shares its background color with the scene so the square raster has no exposed border. [Same-scale stage and tone revision](chiikawa-ascii-20261125/stage-tone-comparison.png)

[Same-scene GLB, live ASCII, baked ASCII and HDMI frame comparisons](chiikawa-ascii-20261125/pose-comparison.png) · [12-second live/baked comparison](chiikawa-ascii-20261125/live-vs-baked.gif) · [Measured pose bounds and timings](chiikawa-ascii-20261125/measurement.json)

## Prepare and load

Run from the checkout root using a local monospaced font and the offline `numpy` extra already defined in the Python package. Extract the authorized GLB to a private location outside the cache directory.

```sh
PYTHONPATH=software python3 -m pocket_pi.ascii_prepare \
  --chiikawa-glb /private/path/chiikawa.glb \
  --font /private/path/monospace.ttf \
  --output /private/path/ascii-cache
```

The command writes a `chiikawa-volume-*` directory and publishes `chiikawa-volume.json` in the chosen root. It leaves `index.json` in place. Start the HDMI app with `--ascii-cache /private/path/ascii-cache`, select Chiikawa, and select ASCII. A running renderer reads indices once, so restart it after installing the cache. The app needs Pillow and the baked PNGs at runtime. A prebuilt private cache archive for Pi QA is in the shared Mac workspace. Extract it into the existing cache directory to add the overlay, preserving `index.json`.

## Integration contract

- `Renderer.supported_ascii_motions(character)` initializes the same cache used by `draw` and returns `AsciiCache.supported_motions(character)`. It is for favorite selection and playback. A named action is listed if its validated clip has all frame paths on disk. The result also includes procedural presets if legacy idle has all its files. PNG corruption is checked as frames decode. `has_idle()` checks the index only.
- `AsciiCache.sample()` returns the image, whether the renderer should apply the procedural offset, and whether the sample came from the volume layer. Explicit volume and legacy clips precede mood and idle fallbacks. A known procedural action with no authored clip reuses legacy idle plus `motion_offset`, including when volume idle exists. Volume clips already contain their movement and use a fixed floor. For Chiikawa, `motion_tiny_hop` maps to GLB Hop and `motion_peek` maps to a full turn. Normal touch maps to the Wave clip and the idle clip includes the authored blink.
- Existing HDMI ASCII calls already pass `output_size`. To get higher-detail 2D, `display.py` passes the fitted viewport dimensions to `App.frame` in native scene mode, and `app.py` forwards them to `Renderer.draw`. The renderer otherwise draws its 320×240 logical frame. Source images can decode above 172×146 up to the drawing area and byte budget. The standalone `sprite()` API retains its preview cap. [2D comparison and actual bounds](chiikawa-ascii-20261125/2d-decode-comparison.png)

## Verification

The local QA script compares every sampled RGB pixel at 16 fps across idle, explicit blink, touch, hop, turn, listen, speak and sleep. The build and live renderer use the same GLB, camera, animation time and font. For a fair lookup, playback samples the midpoint of each baked interval. The checker also renders the real `App.frame` at 768×576. A 960×720 local Tk window installed a 588×441 `PhotoImage` with an exact RGB match to `App.frame`. [PhotoImage](chiikawa-ascii-20261125/tk-photo-960x720.png) · [Tk result](chiikawa-ascii-20261125/tk-smoke.txt). The recording is sampled at 8 fps.

```sh
PYTHONPATH=software python3 software/scripts/check_chiikawa_ascii.py \
  --model /private/path/chiikawa.glb --font /private/path/monospace.ttf \
  --cache /private/path/ascii-cache --output /private/path/evidence
```

All 384 live/baked samples matched. The cache contains 253 unique PNGs (15,675,934 bytes). Mac medians were 37.327 ms for live mesh plus glyphs, 1.980 ms for an uncached PNG, and 9.338 ms for the app frame at 768×576. [Full measurements including p95](chiikawa-ascii-20261125/measurement.json)

Mac suite with the actual GLB fixture ran 264 tests. 258 passed and six existing voice tests errored because macOS denied `os.killpg`.

Pi acceptance still needs a visible 960×720 and 1280×800 comparison of face contrast, terminal texture, tile-edge blending, and playability under normal touch. Capture delivered frame cadence and app CPU for the same scene and settings. These local timings measure Python operations and do not predict the Pi display cadence.

## On-device Tk and dialogue latency

Run from the integrated checkout that contains `soak_local_dialogue.py`, with the product app closed and the Pi desktop session active. Provide the same font file used to build that cache and an available loopback port for the soak backend. The harness checks the actual font bytes against the cache index before it starts the model. It uses one owned server for both trials and creates fresh app settings and conversation memory for each mode.

```sh
python3 software/scripts/check_chiikawa_stage_latency.py \
  --cache /private/path/ascii-cache \
  --font /usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf \
  --model-glb /private/path/chiikawa.glb \
  --server /private/path/llama-server --model /private/path/model.gguf \
  --size 1280 800 --output /private/path/chiikawa-stage-latency
```

The output directory must be new. `summary.json` records model readiness, first Canvas image install, first mapped Tk `after_idle` acknowledgement, source initialization, viewport, frame intervals by idle/dialogue/hop/turn phase, and the app reply and native chat widget times. `events.jsonl` has the phase timestamps. `resources-live.jsonl` and `resources-baked.jsonl` contain Linux app and model CPU/RSS, host CPU, temperature and throttle samples. Compare CPU windows marked `same_phase_as_previous`. `first_token_s` is unset because the product request uses a non-streaming response. A mapped Tk acknowledgement measures delivery to Tk. Physical scanout and visual acceptance require a separate capture.

The live path runs the same mesh and glyph conversion on the same 16 fps sample grid as the bake. Both use the product compositor, sizing, event loop and chat widget. Use `--order baked-first` in another run to check order effects. The second trial can inherit warm filesystem pages, Python allocator memory and server prompt caches. First-frame timings include each trial's provider initialization and are separate from steady-state samples.
