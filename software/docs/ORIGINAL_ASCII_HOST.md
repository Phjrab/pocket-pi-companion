# Original ASCII browser host contract

The host attaches one private local Chromium renderer to the real Tk canvas.
`ThreeDView` retains its GLB assets, diagnostics and animation protocol.
`ReferenceView` uses the same X11 parent verification and owned-process cleanup
with separate asset validation, snapshots, input epochs and diagnostics.

## Prepare the offline assets

Install the reviewed `ascii-meokjakgwi-code.zip` from a local copy into a
new private directory. Run the installer from `software/`.
[miya__dev's release page](https://miya-prompts.pages.dev/ascii-chiikawa)

```sh
python -m pocket_pi.original_ascii --root "$ORIGINAL_ASCII" --zip "$ORIGINAL_ZIP"
python -m pocket_pi.original_ascii --root "$ORIGINAL_ASCII" --verify
```

The default install contains Chiikawa, Hachiware and Usagi. The installer
keeps the ZIP and exact originals together with the creator's `README.txt`
and a generated hash manifest. For a Chiikawa-only install, verify with
`--verify --character chiikawa`. To upgrade it, install all three in a new
directory and change the launch argument to the verified directory. The
archive credits **miya__dev** and describes unofficial noncommercial fan
work. Keep the archive and the unchanged notice together in private storage.
[Three-character source and browser checks](verification/ORIGINAL_ASCII_THREE_20261125.md)

Pass the verified directory itself as
`--original-ascii-assets "$ORIGINAL_ASCII"` to the app or the local chat
launcher. Select one of the three characters and **ASCII** in the expanded
desktop/HDMI stage. This needs Linux Chromium and X11/XWayland.
[App launch examples](../README.md#launch-with-original-ascii-optional-3d-and-local-text-chat)

## Local serving

`pocket_pi.original_ascii.reference_routes(root, character=character)`
verifies the selected files and builds the local routes. The host starts
Chromium at `reference-stage/index.html` and attaches the local runtime
and bridge to the app wrapper. That wrapper loads the unchanged creator
page in a same-origin iframe at `../reference/<character>/index.html?export`.
Only that character's reviewed page accepts the exact `?export` GET query.
The export has a separate content policy with outbound connections blocked.
The renderer and bridge use relative URLs. The HTTP server listens on
127.0.0.1 and checks the session token, Host and POST Origin.

## Tk caller

Construct `ReferenceView(canvas, asset_root, on_event, character=character)`.
Call `start()` once and `poll(snapshot, width, height)` on each Tk update.
Call `close()`
before leaving original ASCII, changing the active host, or destroying Tk.
Keep a single browser host object for the selected mode. Wait for
`shutdown_complete` on a closed host before starting another Chromium host.
Tk owns native menus, chat, keyboard focus, selection and fallback behavior.

The snapshot contains the fixed character for that view (`chiikawa`, `hachiware` or `usagi`),
`presentation='companion'` or `'demo'`, and the existing
`mood`, `sleeping`, `animation`, `active` and `cleaning` flags.
For a named action, pass `action` and a numeric `action_id` that changes for
each accepted action. The wire accepts `blink`, `touch`, `wave`, `hop`,
and `turn`. The runtime has named source segments for `blink`, `hop` and
`turn`. The current product UI offers the original loop in ASCII mode.
Clear both fields on cancellation or expiry.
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
handling must be able to finish while the window is hidden. The app runtime
uses the creator export's 30 fps timeline and skips frames when rendering
falls behind. Demo plays all 420 frames independently of conversation state.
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
and maxMs. A held pose has no ongoing render intervals. Times are consecutive
original draw-completion intervals observed in the browser. A resize of the backing canvas or a pause resets the previous
completion timestamp. GPU presentation times require a separate measurement.
Do not aggregate per-window percentiles into a phase percentile.
