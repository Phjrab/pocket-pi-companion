# 3D animation support

## Supplied clips

The November 25 review read the animation channels in the five GLBs from the
private Volume v3 archive (SHA-256
`de37f2e740422928b418bf5271f9d3211d56a0d6144c68818f920c29c1f5fc4d`).

| Model | GLB SHA-256 prefix | Available clips |
| --- | --- | --- |
| Chiikawa | `c152b9315aaf` | Idle, Listen, Talk, Sleep, Wave, Hop |
| Usagi | `79ac8c9a8a1f` | Idle, Listen, Talk, Sleep, Wave, Hop |
| Speaki | `4b8af702f3b4` | Idle, Listen, Talk, Sleep, Wave, Hop |
| Hachiware | `e135331f5a81` | Idle, Listen, Talk, Sleep, Wave, Hop |
| Kurimanju | `6db8505b3974` | Idle, Listen, Talk, Sleep, Wave, Hop |

Each listed clip has 28 channels and a maximum input time of about 3.042
seconds. Three.js loads and resolves the named clips from each actual GLB.
Talk is the supplied animation loop.

| App state or action | 3D behavior |
| --- | --- |
| Idle | Idle loop |
| Touch or pet | Idle fallback. The 2D emotion labels do not select body motion. |
| Listen | Listen loop |
| Think | Idle fallback, with the existing reduced render cadence |
| Speak / talk | Talk loop |
| Sleep | Sleep loop |
| Error | Idle fallback |
| Explicit wave / hop | Wave / Hop once, then Idle |
| Cancel / action expires | Return to the current state clip, normally Idle |
| Animation off | Idle at time zero, with active fades cleared |

Non-Idle requests with no matching clip resolve to Idle. A GLB without Idle
reports a loading error. Stateful clips crossfade over 180 ms during
animation. An interrupted fade uses the current weights, and returning
to a loop still fading out preserves its playback phase. A one-shot
can be interrupted by a new state, by cancellation, or by animation
being disabled. Each occurrence is consumed on start and cannot replay
from repeated polling or after its natural end.

## Desktop integration contract

`ThreeDView.poll(snapshot, width, height)` accepts `character`, `mood`,
`sleeping`, `animation`, `active` and `cleaning`. For a user-selected motion
it also accepts `action` (`wave` or `hop`) and `action_id` (a stable,
nonnegative numeric occurrence ID). Pass null for both when the action
is absent, cancelled or expired. Use a new ID for each accepted action,
including successive selections of the same action. At the November 25
baseline the app stores accepted favorites using `Companion.react`; its
`emotion_start` can supply the ID once the caller has identified the
reaction as an explicit selection. The desktop caller must distinguish
selection from automatic reactions and supply those fields. In particular,
do not forward `three_d_emotion(...)` output as an action. The legacy
`emotion` field is ignored, even when its value is `wave` or `hop`.

Python sends the policy result as `requestedClip` and its applicable
`actionId`. `window.pocketPi3D.requestedClip` is the request and
`window.pocketPi3D.clip` is the current destination clip resolved against
the GLB and playback state. During a crossfade outgoing actions can still
contribute to the pose. Python's existing diagnostic `clip` and
`animationTime` report the actual destination clip and its local seconds.
For example, after Wave finishes, the request may remain Wave until expiry
while the actual clip has already returned to Idle.

`view.diagnostics.get('frameTiming')` exposes per-report WebGL render
completion gaps in milliseconds. The dictionary has `count`, `p50Ms`,
`p95Ms` and `maxMs`; it is null when there are no samples and absent for
older viewers. The browser timestamps immediately after `renderer.render()`
returns. These are browser-observed intervals, with GPU presentation timing
outside the measurement. Reports are roughly one second apart and drain a
ring of up to 120 intervals. A hidden view, resize or model replacement
discards the pending ring and previous completion timestamp. A soak test
can read each new diagnostic once using its existing report timestamp,
record the count and percentiles per window, and take the largest window
maximum. Window percentiles cannot be averaged into a phase percentile.

## Verification

```sh
python3 software/scripts/three_d/inspect_glb.py /path/to/private-assets/*.glb
PYTHONPATH=software python3 -m unittest discover -s software/tests -p 'test_three_d.py'
node software/tests/test_three_d_animation.cjs
node software/tests/test_three_d_diagnostics.cjs
node software/tests/test_three_d_shortcuts.cjs
```

The local Chromium WebGL smoke used the actual five GLBs, a temporary
browser profile and the local viewer server. It reproduced touch → Wave
on the baseline and touch → Idle after the change, then verified explicit
Wave, automatic return to Idle without replay, Hop cancellation, Listen,
Think fallback, Talk, the time-zero static pose, animation resumption,
Sleep and loading all five characters. This exercise covers the adapter
and viewer protocol. The shared Tk action wiring and Pi display are
separate integration checks.
