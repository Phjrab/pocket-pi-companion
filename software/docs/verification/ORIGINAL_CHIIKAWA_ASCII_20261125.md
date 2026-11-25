# Original Chiikawa ASCII · 2026-11-25

This document records the initial Chiikawa gate. [Three-character release and validation](ORIGINAL_ASCII_THREE_20261125.md).

The optional local ASCII stage runs the original creator ZIP from miya__dev. The reviewed ZIP SHA-256 is `fa2c7ace7fdfc8a1847dfca605a9ff921c4ad04bf343961c49619750394d1809`. Its Chiikawa index SHA-256 is `3b915a52de44358b72386b40adc281f95c15f9841336f4732df788338491a357`, identical to the downloaded public HTML. That HTML already contains the creator's drawing and character code. The private installation preserves the ZIP, README, index, drawing and character JS, template, and build script byte for byte.

Sources are the [creator archive](https://miya-prompts.pages.dev/ascii/ascii-meokjakgwi-code.zip), [creator download page](https://miya-prompts.pages.dev/ascii-chiikawa), and [Chiikawa web execution](https://miya-prompts.pages.dev/ascii/chiikawa.html). The archive README describes the work in Korean as unofficial fan production for noncommercial purposes and says the character rights belong to the original creator. The unmodified conditions remain in `README.txt` next to the asset. Redistribution and commercial permissions are unverified. Keep the ZIP, source files and captured images in the private asset and evidence directories. The app host can show attribution separately from the character canvas. The adapter title and accessibility label identify miya__dev.

## Acquiring and verifying local assets

The shared Mac directory `/Users/hajoonpark/robot dog/pocket-pi-reference-20261125/original` is already compatible. For a fresh installation, choose a new path outside the Git checkout.

```sh
PYTHONPATH=software python3 -m pocket_pi.original_ascii \
  --root /private/path/cache/reference --zip /private/path/ascii-meokjakgwi-code.zip
PYTHONPATH=software python3 -m pocket_pi.original_ascii \
  --root /private/path/cache/reference --verify
```

`--download` can be used in place of `--zip` to fetch the pinned archive. The loader compares each required member to the archive bytes on startup. Only Chiikawa has runtime routes. Hachiware and Usagi in the preserved ZIP remain outside the active stage.

## Host contract

- `pocket_pi.original_ascii.reference_routes(root)` accepts the directory that directly contains the ZIP, `README.txt` and `chiikawa/`. It returns token-relative routes in the format `{path: (mime, bytes)}`.
- Open `/<token>/reference-stage/index.html`. Its relative script is `stage.js`. The source iframe requests `/<token>/reference/chiikawa/index.html?export`. Accept the exact bare `export` query on that source route. Allow same-origin framing with `frame-src 'self'` on the wrapper and `frame-ancestors 'self'` on the original. The exact HTML needs inline script/style. The reviewed source can be served with `connect-src 'none'`. Keep the token-bound server on loopback.
- `await window.pocketReferenceStage.ready` resolves after frame 0 is copied into the stage canvas. The timeline starts paused. `renderFrame(i)` seeks to an integer in 0–419. Pause before making explicit seeks. `setPlaying(true/false)` runs or freezes the original 30 fps, 14-second timeline. Overdue source samples are skipped. `diagnostics()` returns readiness, frame counts, missed samples, startup time, source render duration, copy duration and render interval. A browser canvas acknowledgement does not establish physical output.
- The creator HTML is served exactly. Once the display iframe is loaded, the adapter replaces only its writable `paintHud` and `paintPanel` bindings with no-ops. `window.frame(i)` still calls the original drawing, pose, render, letter paint and glow. The adapter copies the original stage rectangle `x=0, y=80, w=1080, h=1152` at 1:1, then applies uniform CSS contain fit. The independent original keeps its normal HUD and code panel.

## Local browser verification

```sh
python3 software/scripts/check_original_ascii_stage.py \
  --root /private/path/cache/reference --chromium /path/to/chromium \
  --output /private/path/new-browser-evidence
```

The QA helper needs `websocket-client` and launches an isolated Chromium profile. Add `--headed` to show the QA browser in an active desktop session, including when the Pi headless renderer does not load the document. The helper starts a blank tab, navigates via CDP `Page.navigate`, and verifies the exact stage and iframe document URLs plus the original drawing/art script IDs and 420-frame export before comparing pixels. In the same browser tab it opens an independent copy of the original, waits for both font sets, and samples both 1080×1152 crops. The independent observer captures the source immediately before the original HUD starts. A second check also compares the region below the HUD against the final, unmodified export.

All 10 poses matched every RGBA pixel and their PNG SHA-256 values, including initial, forming, front, blink, side, rear, hop, landing, raised arms and expression. Chromium viewport was 960×633 at DPR 1. The 2.50-second playback installed 74 frames (29.59 fps), with zero overdue frame samples. First copied frame took 312.4 ms after the wrapper started. Across the sampled poses, the independent original draw median was 34.45 ms. The adapter spent 31.90 ms in the source draw and 0.35 ms in the copy (individual medians). The earlier approach that observed two draw calls each frame and still drew the original decorations had a 37.35 ms inclusive median in a separate short run. These were Mac browser measurements; Pi and monitor output need separate evidence.

[Pixel checks, PNG hashes and timing data](original-chiikawa-stage-mac-20261125.json). Private paired captures and the earlier comparison log are under `pocket-pi-reference-20261125/a5-stage-qa` in the shared workspace.
