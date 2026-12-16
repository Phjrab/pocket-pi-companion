# Five-character 2D verification — 2026-11-15

Role: A5 (initially A2); local macOS only. Base `c8adf1bbd39683cd61f17f3ba3ea9f76a197d377`, branch `feat/a2-five-character-20261115`. Python 3.13.2, Pillow 12.1.0. No Pi access, CI, push, voice/persona/app changes, or source-art edits.

## Findings and changes

- All five native button callbacks select the intended character, persist settings, and restore the selected character in a newly constructed App. Tests cover usagi → chiikawa → speaki → hachiware → kurimanju, including sleep wake-up and selection lock during screen cleaning. Existing next/menu-cycle tests pass.
- The original single-column native panel had nine 56 px buttons with 8 px spacing. A real local Tk geometry probe at 1280×800 measured the final status label at y=622, actual height 30 versus requested height 38: its last line was clipped. At the supported 720 px minimum the available panel height is another 80 px smaller. Character choices now occupy two equal columns and three rows, saving 128 px while retaining the 56 px button height and all chat controls.
- Corrected the cleaning regression test's obsolete three-character wraparound assumption: next after speaki follows CHARACTERS and reaches hachiware. The test still requires cleaning cancellation and neutral emotion, and now checks that every other character lacks the cleaning asset mapping.
- Production change is limited to `software/pocket_pi/hdmi_ui.py`. No changes to state, settings, renderer, motions, app, voice, personas, source art, or source-rights metadata were necessary.

## Attached ZIP comparison

Compared `/Users/hajoonpark/Downloads/kurimanju-2d-patch-20261114.zip` directly as ZIP bytes, without running README commands. All 12 `software/` members exactly match `git show 97794e2:<path>`. Eleven also match the base HEAD; only hdmi_ui.py differs because the later chat UI was merged. The patch is already included and was not reapplied. ZIP README, preview, checksums and historical verification log are packaging evidence, not implementation changes.

## APNG and sleep results

Every decoded frame of all five web clips matches the runtime loader byte-for-byte at that frame's temporal midpoint. Source SHA-256, frame counts, total durations and loop wraparound pass; each clip contains more than one unique decoded frame.

| Character | Clip | Frames | Duration |
| --- | --- | ---: | ---: |
| Hachiware | web_flap.png | 20 | 2000 ms |
| Hachiware | web_flower.png | 9 | 1170 ms |
| Hachiware | web_bounce.png | 14 | 700 ms |
| Kurimanju | web_wave.png | 46 | 2330 ms |
| Kurimanju | web_happy.png | 23 | 2300 ms |

[Rendered web clips at 0 and 0.35 seconds](five-character-2d-20261115/web-clips-contact.png) show the actual runtime draw output. Original scenery remains, including Hachiware's cream/floral/white backgrounds and Kurimanju's room/table and yellow/phone backgrounds. These are not transparent cutouts. All five characters also render in the [selection contact sheet](five-character-2d-20261115/five-characters.png). Both sheets were visually inspected.

Automatic sleep enters `sleepy` and wakes on cancel. Hachiware's sleep/sleepy aliases reuse web_flower; Kurimanju has no sleep artwork and sleepy falls back to web_happy/idle. Pixel equality to existing idle art is tested at the same time. Neither is a newly drawn sleeping animation. Existing Hachiware Blender sleep remains an explicit alternative. Provenance and unverified private-use rights records remain unchanged; these verification images inherit the same private-use scope.

## Validation and limits

- [Targeted log](five-character-2d-20261115/targeted-tests.txt): 68/68 pass, covering native controls, five web clips, cleaning, APNG disposal/alpha, Hachiware/Kurimanju, character layout, motions, chat/menu and interactions.
- [Full local log](five-character-2d-20261115/mac-full-tests.txt): 223 tests, 217 pass, 6 errors, no assertion failures. All six errors are existing macOS `os.killpg` PermissionError in voice lifecycle tests. These files are outside A5 ownership. Running outside the sandbox removed extra socket restrictions seen in the first exploratory sandbox run.
- The initial real Tk probe established the old panel clipping. Subsequent real-window startup stalled inside tkinter.Tk and was bounded by a diagnostic timeout ([trace](five-character-2d-20261115/mac-tk-init-limit.txt)), including a minimal Tk-first retry. Therefore **post-fix physical/native button invocation, screenshots and measured panel fit are not claimed as passed**. Mock-widget tests exercise the actual bound callbacks and persistence; contact sheets are actual Pillow runtime renders, not GUI screenshots.
- [Native verification helper](five-character-2d-20261115/verify_native.py) is retained for a working local GUI session. It invokes all five actual Tk buttons at 1280×800 and 960×720, reconstructs App from saved settings, checks 56 px minimum touch height, character text fit and panel containment, verifies settings-page controls, and captures the native windows. It never starts chat, hardware, or audio. Run from repository root: `PYTHONPATH=software python3 docs/verification/five-character-2d-20261115/verify_native.py`.

Reproduce targeted suite:

```sh
PYTHONPATH=software:software/tests python3 -m unittest test_hdmi_native test_five_character_2d test_cleaning_asset test_apng test_hachiware test_kurimanju test_character_layout test_motions test_hdmi_chat test_hdmi_menu test_interactions
```

Full suite: `PYTHONPATH=software python3 -m unittest discover -s software/tests`.
