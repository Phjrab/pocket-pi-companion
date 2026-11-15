# Independent local 3D benchmark

This tool measures a standalone WebGL viewer, not the Pocket Pi application or a completed 3D app mode. It has no dialogue API, GPIO, voice or LLM integration. Pi access and real Pi measurements belong to A0.

## Run

From the repository root, with Python 3.11+ and an already reviewed private extraction of the supplied Volume v3 ZIP:

```sh
python3 software/scripts/three_d/serve_benchmark.py \
  --asset-root /private/tmp/a4-volume-v3-inspection --port 8765
```

On the **same machine**, open `http://127.0.0.1:8765/` in Chromium. A0 must substitute the actual private staging directory on the Pi. Set the browser viewport to 1280×800 before starting; the report records both window and actual canvas sizes. The UI occupies part of that viewport. The renderer uses DPR 1 (records OS DPR separately), no AA, no shadows, one model at a time and low-power preference. Stop the server with Ctrl+C.

Required asset-root layout:

```text
chiikawa.glb  usagi.glb  speaki.glb  hachiware.glb  kurimanju.glb
viewer/vendor/three.module.js
viewer/vendor/GLTFLoader.js
viewer/vendor/BufferGeometryUtils.js
```

Assets and vendor code stay outside Git. The server snapshots only these eight explicit files plus its own HTML/JS and a generated hash manifest. No directory listing or filesystem URL translation exists. Extra ZIP files, Blender/Python sources, home directories and keys are not served. Escaping symlinks are rejected; localhost Host/Origin checks and a same-origin connection policy apply. No HTTP endpoint receives or saves results. Startup requires all assets and fails if any are missing or exceed 64 MiB. The existing private asset provenance/license conditions still apply; this tool does not grant redistribution permission. It downloads nothing and does not execute ZIP scripts.

## Playback and QA

Select any of the five characters and a supplied clip (expected: Idle/Wave/Hop/Listen/Talk/Sleep). Drag to inspect rotation. Move each Blink/Talk/Smile slider from 0 to 1 to check morphs. Slider use stops clip animation; selecting a clip resets all morph weights and resumes animation. To replay the same clip after slider use, select another clip and then select the desired clip. Morph deformation and animation appearance require a human visual check; names alone do not establish quality. Root rotation uses a separate pivot so animation tracks do not own the inspection rotation.

Click **5종 Idle 자동 측정** to run all five sequentially. Each model loads, warms up for 3 seconds, then collects rAF intervals for 15 seconds. Total is about 90 seconds plus load time. The first callback of each measurement establishes the timestamp and contributes no interval. Average FPS is interval count divided by the sum of collected intervals; p50/p95/p99 use nearest-rank percentiles. Long-frame counts include intervals over 33.333… ms and 50 ms. rAF timing measures browser presentation cadence, not GPU execution time; clip animation delta is capped at 100 ms for visual stability, while recorded frame intervals are uncapped.

Hiding the document, resizing the viewport/canvas, changing character/clip/morph, rotating, cancelling, losing the WebGL context or encountering a render/load error invalidates the run. Controls are disabled during a run; synthetic change events still invalidate it. Completed earlier samples can remain in a partial result, but the **top-level status must be `complete` and all five samples present** before treating the batch as valid. Reload after WebGL context/render failure. Cancel during an in-flight GLB fetch takes effect after that bounded local load resolves; any superseded load is disposed instead of displayed.

Each sample includes asset SHA, selected clip, frame statistics, actual elapsed time, last/max render calls and triangles, renderer resource counts, GPU vendor/renderer (unmasked values can be unavailable), viewport/canvas size, DPR and visibility. `renderer.info.memory` counts geometries/textures; it is **not GPU bytes or process RSS**. Browser/OS/driver/temperature/power/LLM settings must be recorded by A0 separately. A fresh model is loaded for each sample; decoded model residency is limited to the current model plus an in-flight replacement. Geometries/materials/textures/mixers are disposed on replacement, stale completion and page exit.

## CDP handoff

No CDP port is opened by this tool. A0 controls Chromium/CDP separately. Useful expressions:

```js
window.benchmarkReady === true
window.startBenchmark() // Promise, or use void window.startBenchmark() and poll
window.benchmarkResults.status // ready | running | complete | invalid
JSON.stringify(window.benchmarkResults)
document.getElementById('results').textContent
```

The optional Node 22+ `run_cdp_benchmark.mjs NEW_OUTPUT_DIRECTORY` connects only
to an existing `127.0.0.1:19222` SSH tunnel and the dedicated page at
`http://127.0.0.1:18082/`. It waits for a new document after reload, requires
natural visibility/focus and 1280×800 viewport, and saves the completed run,
page-request list and screenshots outside the timed interval. A controlled
browser profile without user credentials is required. It does not start or
close the browser. `check_cdp_models.mjs NEW_OUTPUT_DIRECTORY` subsequently
captures two fixed samples of each clip and morph 0/1; those images require
pixel/visual interpretation and are not an additional FPS run.

Wait for `benchmarkReady` before starting. `startBenchmark()` resolves to the result object after completion or invalidation; a concurrent start rejects. The initial readiness flag stays false if model initialization fails. Errors during module/WebGL initialization can also be read from the browser console. The JSON download button provides manual export. Server `/manifest.json` records all five model hashes, vendor hashes and the benchmark JS hash so A0 can tie measurements to exact input bytes; record the Git SHA separately.

## Local checks performed

Python server tests cover exact routes, immutable startup snapshots, symlink escapes, path traversal/unknown paths, query rejection, hostile Host and cross-origin requests. Actual supplied staging loads into the eleven-route map and all five SHA values match the prior inventory. Python AST and Node module syntax checks pass. A mocked Three.js/DOM/rAF harness checks the five-model sequence, first-interval exclusion, statistics and hidden/resize/clip/morph invalidation; it does not execute actual Three.js or a browser. These are local code/server checks; browser playback, visual QA, batch execution and Pi FPS are not claimed as tested here.

```sh
python3 -m unittest discover -s software/scripts/three_d -p 'test_serve_benchmark.py' -v
node --input-type=module --check < software/scripts/three_d/benchmark.js
node software/scripts/three_d/test_benchmark_state.cjs
```

### Layout regression check

Results/status use fixed grid rows and internal scrolling so growing JSON does not add a page scrollbar or resize the canvas. This changes the canvas dimensions from the earlier viewer; compare runs only when the recorded render sizes match. Actual viewport changes still invalidate an active measurement.

```sh
python3 software/scripts/three_d/test_benchmark_layout.py '/path/to/chromium'
```

The check runs an isolated headless browser profile with a generated local HTML fixture and no model/vendor code. On the local Mac, an actual 1280×800 viewport reproduced the old result growth changing canvas width 1280→1265; the fixed layout held 1280×566. Browser window decorations differ by platform, so the test reports the actual viewport and verifies stable canvas/document bounds rather than assuming a particular canvas size. This is layout QA, not a Pi performance measurement.
