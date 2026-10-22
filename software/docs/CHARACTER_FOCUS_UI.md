# Character-first screen and small utilities

The default320×240 view contains the character and a small menu icon only. Character name, source labels, filenames, emotion/debug labels and keyboard footer are removed. Brief subtitles appear only during listening/thinking/speaking/errors. Credits and licensing files remain untouched.

Each animation uses the union of alpha bounds across every decoded frame, then fits that fixed rectangle proportionally within the screen. No frame-by-frame auto-zoom or facial redraw. This preserves moving ears/hands/props within the original image; content already cropped in the source cannot be reconstructed. A3px whole-image bob remains; the old scale pulse is removed. The bounded cache still downsamples frames before display, so magnification can reveal source/cache softness. Original APNG bytes, RGB and timing are not edited.

Settings have two pages (8rows maximum). Tap the top-right arrow to change page, title-left to close; side MENU advances across pages, PTT changes a value, BACK cancels. Existing keyboard M/Space/Escape remain.

- Automatic character sleep:0(off),30,60,120(default),300seconds without explicit input. Sensor polls do not count as interaction. Active dialogue/error/menu/cleaning prevents automatic sleep. Explicit input wakes; the first touch and its release are consumed without triggering a second action. This is character state only, not OS suspend or shutdown; brightness/power are unchanged.
- Favorites: cycle only existing manifest motions, store separately for each character, then quick-play from settings or keyboard F. Missing saved assets safely fall back to idle/another existing motion. No available asset leaves the app running without inventing a motion.
- Screen cleaning:C or settings starts15seconds of touch blocking, with visible countdown. BACK/Escape cancels at any time; timeout automatically exits. No motion download or model is needed. A verified cleaning source motion is used only when present in that character's manifest.

No real Pi/Tk window/model validation is claimed. Tests are VM/headless. Source provenance is stored in private asset manifests, not painted on the character screen.

Validation:53VM tests pass (2.686s), including fixed animation union bounds, no default source text, caption retention, first-contact wake consumption, dialogue sleep exclusion, cleaning timeout/cancel, favorite persistence/missing assets and settings rejection. Reproduce previews with `PYTHONPATH=. python scripts/render_character_focus.py`; files are under docs/demo/character-focus/.

Independent-review corrections: second-page empty menu rows no longer activate screen cleaning; BACK also clears the cleaning emotion. Multi-file PNG sequences share a centered canvas and a sequence-wide union, not per-file scaling.
