// Drive A5's byte-preserved creator export from the app, without changing its art.
import {createReferenceBridge} from './pocket-pi-bridge.js';

const FPS = 30;
const DEMO_FRAMES = 420;
const REST = 72; // Finished, front-facing pose at 2.4s.
const RANGES = new Map([
  ['blink', [84, 105]],
  ['hop', [224, 249]],
  ['turn', [132, 216]],
]);

function initialize() {
  const canvas = document.getElementById('reference-art');
  const stage = window.pocketReferenceStage;
  const character = document.querySelector('script[data-pocket-pi-character]').dataset.pocketPiCharacter;
  const bridge = createReferenceBridge(canvas, {character, onState: apply});
  let desired = null, key = null, start = 0, pausedAt = null;
  let frame = null, lastIndex = null, actionKey = null, completedAction = null;

  function occurrence(snapshot) {
    const named = snapshot.action;
    return named && snapshot.actionId != null ? named + ':' + snapshot.actionId : null;
  }
  function track(snapshot) {
    if (!snapshot.animation) return ['rest', REST, REST];
    if (snapshot.presentation === 'demo') return ['loop', 0, DEMO_FRAMES-1];
    if (snapshot.mood === 'idle' || snapshot.mood === 'touch') {
      const id = occurrence(snapshot);
      const range = RANGES.get(snapshot.action);
      if (id && range && id !== completedAction) return [id, ...range, id];
      if (snapshot.mood === 'touch' && !id && completedAction !== 'touch') {
        return ['touch', ...RANGES.get('blink'), 'touch'];
      }
    }
    if (snapshot.mood === 'idle') return ['loop', 0, DEMO_FRAMES-1];
    return ['rest', REST, REST];
  }
  function draw(index) {
    stage.renderFrame(index);
    lastIndex = index;
    bridge.rendered({animationTime:index / FPS});
  }
  function tick(now) {
    frame = null;
    if (!desired?.active || document.hidden) return;
    try {
      const [nextKey, first, last, action] = track(desired);
      if (key !== nextKey) {
        key = nextKey;
        start = now;
        actionKey = action ?? null;
      }
      const elapsedFrames = Math.floor((now-start)*FPS/1000);
      const index = key === 'loop'
        ? elapsedFrames % DEMO_FRAMES
        : Math.min(last, first + elapsedFrames);
      if (lastIndex !== index) draw(index);
      if (actionKey && index === last) {
        completedAction = actionKey;
        actionKey = null;
      }
      // Static poses draw once. A completed one-shot schedules its return.
      if (first !== last) frame = requestAnimationFrame(tick);
    } catch {
      pause();
      bridge.fail();
    }
  }

  function pause() {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    pausedAt ??= performance.now();
  }
  function resume() {
    if (!desired?.active || document.hidden || frame !== null) return;
    if (pausedAt !== null) {
      start += performance.now() - pausedAt;
      pausedAt = null;
    }
    frame = requestAnimationFrame(tick);
  }
  async function apply(snapshot) {
    if (!stage) throw Error('Original ASCII stage is unavailable');
    await stage.ready;
    const previous = desired;
    if (!previous) {
      if (stage.diagnostics().character !== character) {
        throw Error('Original ASCII stage selected a different character');
      }
      // Prepare the first requested pose even while Chromium is unmapped.
      // The bridge sends the readiness message only after this returns.
      stage.renderFrame(track(snapshot)[1]);
    }
    if (previous?.presentation !== snapshot.presentation ||
        previous?.animation !== snapshot.animation) key = null;
    if (snapshot.mood !== 'touch' && completedAction === 'touch') completedAction = null;
    if (actionKey && (!snapshot.animation || snapshot.mood !== 'idle' && snapshot.mood !== 'touch' ||
        (actionKey !== 'touch' && actionKey !== occurrence(snapshot)))) {
      completedAction = actionKey;
      actionKey = null;
    }
    desired = snapshot;
    // Refresh a static reading when app state changes, then leave it painted.
    if (previous?.mood !== snapshot.mood || previous?.inputEpoch !== snapshot.inputEpoch) lastIndex = null;
    if (snapshot.active) resume();
    else pause();
  }

  document.addEventListener('visibilitychange', () => document.hidden ? pause() : resume());
  window.addEventListener('pagehide', () => { pause(); bridge.close(); }, {once:true});
  bridge.start().catch(() => {});
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initialize, {once:true});
} else {
  initialize();
}
