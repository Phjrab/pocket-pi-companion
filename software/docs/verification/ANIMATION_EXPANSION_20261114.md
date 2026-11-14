# Animation expansion: first procedural pass (2026-11-14)

Base: `feat/pi-device-validation-20261114` at `fb1c2de7361b95c5aa9f5ad7dd6ebbaf74be554f`.
This branch does not deploy to the Pi or change the concurrent Codex branch.

## What is implemented

18 **whole-sprite choreography presets**, six per character. Existing transparent
idle artwork is reused at runtime; no new original drawing frames or facial
expressions were created. Authored manifest expressions of the same name take
precedence. Existing expression APNGs, voice and touch mappings remain intact.

- Usagi: `motion_hop`, `motion_dash`, `motion_dance`, `motion_peek`,
  `motion_cheer`, `motion_sway`.
- Chiikawa: `motion_tiny_hop`, `motion_shy_sway`, `motion_startle`, `motion_nod`,
  `motion_peek`, `motion_drowsy`.
- Speaki: `motion_greeting`, `motion_patrol`, `motion_proud`, `motion_check`,
  `motion_rest`, `motion_ready`.

Names describe whole-image movement: `nod` is vertical displacement, not an
independently animated head; `dash` is lateral movement, not a running pose.
Each is selectable through SETTINGS → favorite_select → favorite_play, provided
that character's idle asset is present. Existing settings persistence is reused.
Idle rotates three character-specific movements in 12-second slots (8 seconds
quiet + 4 seconds gesture). This is disabled during authored emotion, sleep,
voice and error states. The animation-off setting freezes the runtime clock.
Large idle sprites retain their scale; their travel is clamped to available
space. Explicit presets reserve movement room and therefore can be smaller.

## Still needs real artwork / later work

Ear flicks, blinks, blushing, closing eyes, raising independent arms, turning
around, broom/mop tools and cleaning-tool storage require suitable consistent
new source frames. Those ideas are not represented as completed animations.
Existing Speaki cleaning APNG is retained, not relabeled as a new mopping clip.
No battery sensor / battery status animation is invented for this powered Pi.
No new sound, external API, sensor activation or generated character art.

## Validation

- New 7 unit tests pass: catalog, bounds/loop envelope, idle sequence, state
  isolation, render movement/containment, missing assets and authored priority.
- 146 total: 140 pass, 4 fail, 2 skip in this text snapshot. The same four
  asset-dependent failures reproduce at the unmodified base (139 total).
- compileall passes. Preview rendering used actual existing idle images from
  the pinned repository and was visually inspected; no new image files replace
  repository art.
- Physical HDMI, real Pi frame rate, full APNG inventory and touch hardware were
  not tested. Follow up on Pi before merging/deploying. Automatic CI was disabled
  by the base branch; this change does not re-enable it.
