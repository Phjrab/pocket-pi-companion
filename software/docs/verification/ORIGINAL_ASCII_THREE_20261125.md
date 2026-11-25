# Original ASCII release for three characters · 2026-11-25

The approved roster is Chiikawa, Hachiware and Usagi. Their creator exports run directly from the same reviewed miya__dev ZIP. The verified source hash for each character is recorded in [the Mac checks](original-ascii-three-mac-20261125.json). The archive's unchanged README sits beside the ZIP and extracted files. It describes unofficial noncommercial fan work and reserves character rights to the original creators. The release, creator files and captured frames belong in the private assets directory.

To upgrade a Chiikawa-only installation, create a separate release directory from the official archive and verify it before changing the launcher's original asset path. Keep the previous directory for rollback. An install into an existing directory fails without replacing it.

```sh
PYTHONPATH=software python3 -m pocket_pi.original_ascii \
  --root /private/cache/reference-three --zip /private/source/ascii-meokjakgwi-code.zip
PYTHONPATH=software python3 -m pocket_pi.original_ascii \
  --root /private/cache/reference-three --verify
```

The shared Mac release is `pocket-pi-reference-20261125/release-original-three-20261125`. Use that directory itself as `--original-ascii-assets`. `--character chiikawa` validates a legacy single-character installation. A regression test creates a legacy directory and user settings, installs the new release in a sibling directory and checks every original file and setting byte afterward.

The host calls `reference_routes(root, character=character)`. Its entry URL remains `/<token>/reference-stage/index.html`. The wrapper gets the fixed character from the route map and requests only `/<token>/reference/<character>/index.html?export`. The `pocketReferenceStage` API, 1080×1152 stage crop and uniform contain fit are unchanged. Chiikawa and Hachiware use 154×93 grids and 7×12 cells. Usagi keeps the creator's 180×111 grid and 6×10 cells. A7 host commit `dfbc3cb` was exercised with each selected character. The constructor, both wrapper markers, actual host CSP strings, export query restriction, route isolation and exact source HTML hash passed.

Each character passed 10 comparisons in the same Chromium instance and viewport as its independent original. All 30 RGBA comparisons and PNG hashes matched. The gold Usagi banner and both ears were visible in the captured stage. The checker validates both CSP headers, verifies the bytes returned over HTTP, and rejects wrong queries and unselected character routes. These are Mac browser checks. The earlier Chiikawa Pi app gate and the two new characters' Pi app acceptance are separate evidence.

```sh
python3 software/scripts/check_original_ascii_stage.py \
  --root /private/cache/reference-three --character usagi \
  --chromium /usr/bin/chromium --headed --output /private/evidence/usagi
```

Use a new output directory for each character. Detailed private PNG pairs and JSON are in `pocket-pi-reference-20261125/three-original-stage-qa-20261125`.

A second Mac Chrome 158 run on the three-character product candidate checked 13 poses per character, including frames 419, 0 and 1 in that order. In all 39 comparisons the character stage matched the independent creator export at each pixel and the encoded PNG hashes agreed. The check compares a 1080×1152 character area before HTML decorations at the same source frame. [Frame numbers, drawing differences and both PNG hashes](original-ascii-three-loop-20261125.json)

A scan of all 420 source frames for each character found zero glyph pixels and zero pixels of glow or shadow outside the stage crop on Mac Chrome 158. On some jumps a character reaches the upper limit of the creator's own letter grid. The app preserves the visible portion of those frames, including Usagi's ears and banner. [Per-character crop measurements](original-ascii-three-crop-20261125.jsonl)

Both platforms request the creator's font stack `"Cascadia Mono", Consolas, monospace`. The unmodified Chiikawa page on Mac Chrome 158 and Pi Chromium 156 gives different rasters at the same frame. At frame 72, 42.096% of pixels in the specified 1080×1130 area differed in at least one RGB channel. This cross-machine comparison includes font selection, rasterization and browser version differences. On each individual platform, matched original and adapted frames remain directly comparable. [Browser versions, crop coordinates and per-frame differences](original-ascii-mac-pi-20261125.json)
