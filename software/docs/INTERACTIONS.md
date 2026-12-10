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

## Web camera gestures

Turn on **손동작** to use the camera on the home stage. All gesture decisions,
menu hits and drag positions use raw landmarks. Only the drawn cursor uses One
Euro filtering. The stage mirrors screen X once. Movement thresholds are
fractions of the stage or ratios of palm length. Time windows use camera frame
timestamps in milliseconds. The recognizer drops motion history after a
350 ms sample gap and resets it on panel changes. [Web hand settings](../pocket_pi/web/static/hand/config.mjs)

| Gesture | Detection | Reaction | Settings |
| --- | --- | --- | --- |
| Wave | Open palm, at least 3 wrist X reversals within 1.2 s, each leg at least 3.5% of the width | Happy, with a wake pose first when sleepy | `waveWindowMs`, `waveTurns`, `waveTravel` |
| Poke | Only the index finger extends. Its tip stays above the character within a 2.5% radius for 300 ms | Curious. The third poke in 5 s and subsequent pokes in that window give frustrated, or shy for Chiikawa | `pokeHoldMs`, `pokeRadius`, `pokeRepeatWindowMs`, `pokeRepeatCount` |
| Thumbs up | Four fingers curled, thumb extended and pointed upward for 180 ms | Proud, short buzzer cue and 300 ms LED pulse | `poseHoldMs`, `fingerCurlRatio`, `thumbExtendRatio`, `thumbUpAlignment`, `effectCooldownMs` |
| V sign / scissors | Index and middle fingers extended, ring and little fingers curled for 180 ms | Playful on the stage. Scissors during rock-paper-scissors | `poseHoldMs`, `fingerExtendRatio`, `fingerCurlRatio` |
| Shake a grabbed character | At least 4 wrist reversals on a single axis within 1 s during a grab, each leg at least 2.8% of that axis | Worried, while retaining the grab | `shakeWindowMs`, `shakeTurns`, `shakeTravel` |
| Throw | On release, the wrist averaged at least 1.65 stage lengths/s over the most recent 100 ms of available samples | Glide decelerates inside the stage or snow globe. Surprised after stopping, playful for Usagi | `throwWindowMs`, `throwSpeed`, `throwSlideMs`, `throwStopSpeed` |
| High five | Open palm. Wrist-to-middle-knuckle distance grows by at least 40% within 300 ms | Excited, short buzzer cue and 300 ms LED pulse | `highFiveWindowMs`, `highFiveGrowth`, `effectCooldownMs` |
| Hand returns | A previously visible hand returns after more than 2 s of observed absence | Curious, with a glance toward the cursor on the Pocket stage | `handReturnMs` |

| Priority | When gestures overlap |
| --- | --- |
| Game round | Samples fist, palm or scissors and takes priority over stage gestures and menu pinches until the round ends. |
| Menu or active grab | An armed control consumes its pinch. An existing grab keeps drag/shake until release, which may throw. Tracking loss releases without throwing. |
| Fist then open palm | Existing spread surprise takes priority over opening-palm reactions. |
| High five, then wave | An enlarging palm takes priority over a simultaneous wave. |
| Poke, thumb, V and hand return | A completed reaction takes priority over petting. Point, thumb and V poses suspend petting. |
| Petting | Uses the existing hold or stroke decision for the remaining open-hand input. |

Only idle, sleeping or touch activity accepts reactions. The existing melodies,
tree events and self-test have priority over hand tones. The browser spaces
thumbs-up and high-five requests at least 1.2 s apart. The server independently
enforces its 300 ms pulse interval. Hand cues use the configured buzzer and LED.
Turning off hand tracking releases the camera and resets the character position.
Use `?handdebug=1&handcfg=key:value` for temporary tuning.

Open **메뉴 → 가위바위보** for a three-second round. Hold rock, paper or scissors at
the end of 3–2–1. The latest sample must be within 350 ms of the deadline. The
character chooses at random. A missing or stale pose prompts a retry and
earns no points. The character reacts sad or disappointed to a loss, proud
to a win, and surprised to a draw. The browser keeps the cumulative score
while the page is open. On configured hardware, the buzzer plays the countdown
and the OLED shows the score for five seconds after a scored round.

### Pi hand and output check

Run the deployed web candidate with its existing Desk Mate profile and verified
original export directory. Use the existing Chrome session and C920. Record
which of ten attempts per gesture are recognized, which other gesture is
detected by mistake, and how long the response takes. Include off-target pinches,
slow and fast release, and rocking the wrist without changing direction enough
to count. Check one scored game and one no-hand retry. Verify the three buzzer
beats, five-second OLED score and LED pulses. Repeat a high five while a track
is playing and confirm the track continues. Check that opening a panel or
turning off the camera cancels the round. For troubleshooting, turn off
**손동작** and reload. To roll back the deployment, restore the previous
validated web package through the existing integration runbook.
When the normal web service is stopped, the same configured profile can be
used for a foreground candidate run. Run the collector separately while the
candidate is up. [Web runbook](../../docs/desk_mate_integration/RUNBOOK.md)

```sh
pocket-pi-web --devices live --device-profile "$HOME/desk-wiring.json" \
  --originals-root "$POCKET_ORIGINALS_ROOT" --port 8802
```

```sh
cd software
node scripts/collect_hand_latency.cjs http://127.0.0.1:8802 /tmp/pocket-hand-latency.json \
  --real-camera --executable /usr/bin/chromium --seconds 30
```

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
