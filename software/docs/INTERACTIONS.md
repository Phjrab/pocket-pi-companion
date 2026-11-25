# Touch, reactions and screen wiping

Chiikawa, Hachiware and Usagi respond to gestures on the character stage.
The table shows the default reaction names. Each display mode decides which
art or clips it can use for those reactions.

| Input | Chiikawa | Hachiware | Usagi |
| --- | --- | --- | --- |
| Tap | `happy` | `happy` | `happy` |
| Double tap | `surprised` | `wave` | `excited` |
| Pet (drag at least 35 stage pixels) | `happy` | `happy` | `happy` |
| Hold at least 650 ms, then release | `calm` | `listen` | `calm` |
| Tilt past 25° | `surprised` | `surprised` | `surprised` |
| Enter darkness below 10 lux | `sleepy` | `sleepy` | `sleepy` |

A single tap waits about 320 ms for a possible double tap. Each accepted gesture
has a one-second cooldown. Reaction intensity fades over four seconds. Repeating
an active reaction at the same priority leaves its end time in place. Double
taps, holds and pets take priority over sensor reactions. Dialogue and error
states can interrupt a reaction. Physical tilt and light events require
configured peripherals. The Tk keys `t`, `d` and `l` simulate those inputs.

## Display modes and favorites

- **2D** uses the character's available images, APNGs and motion presets.
  Some states reuse the idle art.
- **Original ASCII** plays the creator's idle loop. A tap reuses its blink
  segment. Listen, think, speak and sleep hold the front-facing pose.
  The selectable favorites are `blink`, `hop` and `turn`.
- **3D** has dedicated `Listen`, `Talk` and `Sleep` loops. Think and touch
  use `Idle`. The selectable favorites are `wave` and `hop`.

Use **즐겨찾기 선택** to select a motion and **즐겨찾기 재생** or Tk's
`f` key to play it. See the mode-by-mode table for available art, reused
poses and dedicated clips. [Character motion support](CHARACTER_MOTION_SUPPORT.md)

## Screen wiping

Choose **화면 닦기 · 15초** in settings or press `c` on the Tk stage.
You can also enter **화면 닦기** in the `Shift+Enter` quick actions dialog,
which also accepts **즐겨찾기** and **설정**. Screen wiping cancels pending
dialogue and locks normal touch input for 15 seconds. Cancel with **취소**
where shown, Escape or the hardware BACK button. The selected character display
resumes when the countdown ends or you cancel. Spoken and chat messages stay on
the dialogue path.

## Dialogue controls

On the Tk stage, Enter opens text chat when configured and opens quick actions
otherwise. Space starts the local voice path or runs the labelled voice demo
when voice is disabled. Listening follows the start of recording, thinking
covers transcription and reply preparation, and speaking follows the start of
playback at nonzero volume. Text chat can show thinking and displays the reply
in its dialogue window. [Voice setup](VOICE_BACKENDS.md) ·
[Personas and dialogue routing](CHARACTER_PERSONAS.md)

## Historical preview

The 2026-10-22 build at `479e919` recorded the retired character-specific
cleaning animation using an injected transcript. [Software preview](demo/reactions/preview.gif) ·
[Recorded timeline](demo/reactions/timeline.json)
