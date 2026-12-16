# Update: web 2D clips added (2026-11-14)

After the user explicitly approved personal private-project use, three public Tenor GIFs were downloaded, visually reviewed and converted into small APNGs. Source pages, media URLs, hashes, frame counts and license uncertainty are in `assets/private_characters/hachiware/WEB_SOURCES.json`. No paywall or access restriction was bypassed. Keep repository private. User approval does not establish the rights holder’s license. Do not redistribute/publicly release these assets without clearance.

Default Hachiware art is now original-style web animation: flower (idle/listen/think), flap (happy/touch/wave/speak), bounce (hop/tilt/surprised). These are three independent clips, not thirteen. Sleep/dark currently reuse flower, NOT a true sleep animation. They retain original backgrounds and credits; no background removal or invented frames. Earlier six Blender clips remain selectable through `blender_*` states. Real Pi playback remains untested.

The following is the historical first-pass record; its no-download statement is superseded by this update.

# Hachiware: fourth character (2026-11-14)

The user requested Hachiware alongside the existing three characters, both in
2D animation and in the separately prepared Blender model package.

## Included implementation
- Selectable Hachiware in state/menu/button cycling, persisted settings,
  favorites, separate RAM conversation history, HDMI labels and palette.
- Korean device-adaptation system prompt informed by the official description:
  https://www.chiikawaofficial.com/characters (kind-hearted, optimistic, encouraging).
  This is newly authored dialogue, not official lines or a character voice.
- Six new transparent **Blender-rendered 2D APNG** clips: idle, wave, hop,
  listen, talk, sleep. Each is 172×172, 12 frames, 250 ms/frame (3 s loop).
- Manifest aliases are explicit reuse: think→listen, happy/touch→wave,
  sleepy/dark→sleep, surprised/tilt→hop. These are NOT extra independent animations.
- Existing four-character selection cycles now use len(CHARACTERS), not 3.

Use the normal private-character asset root with `--mode hdmi`. These clips use
exactly the same PNG/APNG renderer as the existing characters; no 3D engine is
required for this 2D path. This is separate from real-time GLB rendering.

## Existing web animation search and limits
Search located examples including:
- https://tenor.com/view/chiikawa-hachiware-dance-dancing-anime-gif-13427215477776937274
- https://emoji.gg/emoji/77694-hachiware
The Tenor upload did not establish permission to bundle/re-distribute it in this
app. The emoji page is a third-party upload (its Original Source field is blank),
and is a static PNG, not the requested animation. A download button or generic
site permission does not establish the underlying rights holder's permission.
Neither file was downloaded or committed. Existing original-anime/sticker clips
are therefore **not added**. A rights-cleared/user-provided animation can replace
the manifest later without changing character selection code.

The supplied alternative was newly rendered from this project's user-requested
unofficial Blender toy-style model. It is not extracted from an anime or sticker
pack and must not be described as original/official animation or freely licensed
character IP. The character remains third-party IP; no broad redistribution or
commercial license is claimed. Blender source is delivered separately to the user.

## Verification
Tests exercise four-character cycling, menu selection, settings/favorites,
separate memory, full-text TTS for Hachiware, transparent APNG loading and changing
frames. Real Pi performance, physical HDMI, live LLM/TTS quality are deferred.

## Verified VM results
Five new tests passed; full suite 160 tests: 154 passed, 4 pre-existing image-dependent failures, 2 skipped. Base snapshot reproduced the same four failures. compileall and whitespace checks passed. Six clips rendered in Blender 4.3.2 Workbench and inspected in the app renderer. Real Pi remains untested.
