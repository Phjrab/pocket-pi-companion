# Original ASCII browser host contract

The host attaches one private local Chromium renderer to the real Tk canvas.
`ThreeDView` retains its GLB assets, diagnostics and animation protocol.
`ReferenceView` uses the same X11 parent verification and owned-process cleanup
with separate asset validation, snapshots, input epochs and diagnostics.

## Staging

A5 installs the reviewed private ZIP and its exact original files.
`pocket_pi.original_ascii.reference_routes(root, character=character)` verifies the staged bytes
and defines the local renderer routes. The browser starts at
`reference-stage/index.html`. The host attaches a local runtime script to
A5's wrapper and provides `pocket-pi-bridge.js` next to it.
The unchanged creator page is loaded in a same-origin iframe from
`../reference/<character>/index.html?export`. This exact GET export query is
allowed for the current character's reviewed creator page only. The export page has its own content
policy and no network endpoints. The renderer and bridge must use relative URLs.
The HTTP server listens on 127.0.0.1, uses a private session token, and validates
Host and POST Origin.

## Tk caller

Construct `ReferenceView(canvas, asset_root, on_event, character=character)` and call `start()` once,
then call `poll(snapshot, width, height)` on each Tk update. Call `close()`
before leaving original ASCII, changing the active host, or destroying Tk.
Keep a single browser host object for the selected mode. Wait for
`shutdown_complete` on a closed host before starting another Chromium host.
A2 owns native
menu, chat, keyboard, selection and fallback logic.

The snapshot contains the fixed character for that view (`chiikawa`, `hachiware` or `usagi`),
`presentation='companion'` or `'demo'`, and the existing
`mood`, `sleeping`, `animation`, `active` and `cleaning` flags.
For a named action, pass `action` and a numeric `action_id` that changes for
each accepted action. Supported action identifiers are `blink`, `touch`,
`wave`, `hop`, and `turn`. Clear both on cancellation or expiry.
The host presents mood as idle/touch/listen/think/talk/sleep/error.
Readiness, input, errors and diagnostics carry a generation unique to the
view. Hidden or re-presented windows get a new input epoch.
Do not feed message text or credentials into the bridge.

Use `active=False` while showing a native overlay or during cleaning.
The host unmaps the browser until the native overlay closes. It only delivers
current-epoch pointer and keyboard events on Tk's thread. The callback uses
the same event names and 320×240 pointer coordinates as the GLB view.
On character change, close the previous reference host and construct a new
one with the new character after `shutdown_complete`. A host holds exactly one
reviewed source page for its lifetime.

## Render adapter

```js
import {createReferenceBridge} from './pocket-pi-bridge.js';
const bridge = createReferenceBridge(canvas, {character, onState: next => applyState(next)});
await bridge.start();
// After the original renderer draws a displayed frame:
bridge.rendered({animationTime: seconds});
```

`onState` runs when a normalized snapshot changes. The bridge sends readiness
after receiving the first state and after `onState` returns. Initial state
handling must be able to finish while the window is hidden. The app runtime drives the original creator export at its 30 fps source
cadence. Demo plays all 420 frames independently of conversation state.
Companion Idle also plays the original 14-second loop. Touch can replay the
original blink segment and explicit blink, hop and turn use their original
ranges. The runtime holds the finished front pose for listen, think, talk,
sleep and error, with those meanings carried in the existing app status UI.
Animation off paints the finished pose once and stops scheduling frames.
The runtime pauses while inactive and while the page is hidden.
The bridge handles page shutdown, letterbox hit testing and pointer cancellation.

`ReferenceView.diagnostics` reports character, presentation, mood, rendered
frames, current animation time in seconds, animation/visibility flags, canvas
backing dimensions, and the last bounded one-second report at `frameTiming`.
The timing value is null until samples exist, then contains count, p50Ms, p95Ms,
and maxMs. A held pose has no ongoing render intervals. Times are consecutive original draw-completion intervals observed in
the browser. A resize of the backing canvas or a pause resets the previous
completion timestamp. GPU presentation times require a separate measurement.
Do not aggregate per-window percentiles into a phase percentile.
