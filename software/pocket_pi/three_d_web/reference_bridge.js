// Companion integration lives here. The staged renderer owns the original draw loop.
const GAP_LIMIT = 120;
const POLL_MS = 200;
const SHORTCUTS = new Map([
  ['Escape', 'escape'], ['F11', 'fullscreen'], ['Enter', 'chat'], ['Tab', 'next'],
  [' ', 'listen'], ['m', 'menu'], ['f', 'favorite'], ['c', 'clean'],
  ['t', 'tilt_demo'], ['d', 'dark_demo'], ['l', 'light_demo'],
]);

export function createReferenceBridge(canvas, {character, onState, onClose} = {}) {
  const lifecycle = new AbortController();
  const signal = lifecycle.signal;
  const diagnostics = {ready:false, frames:0, frameTiming:null, visible:false};
  window.pocketPiReference = diagnostics;
  let state = null, stateSignature = '', timer = null, starting = null, polling = false, failing = false;
  let pointer = null, eventInFlight = false, firstReport = null;
  const events = [];
  const gaps = new Float64Array(GAP_LIMIT);
  let previous = null, count = 0, cursor = 0, reportAt = null;

  function request(route, payload) {
    const options = {signal, cache:'no-store', credentials:'omit'};
    if (payload !== undefined) {
      Object.assign(options, {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...payload, generation:state?.generation}),
      });
    }
    return fetch('./' + route, options).then(response => {
      if (!response.ok) throw Error('Companion ' + route + ' request failed (' + response.status + ')');
      return response;
    });
  }
  function resetTiming() {
    previous = reportAt = firstReport = null;
    count = cursor = 0;
    diagnostics.frameTiming = null;
    diagnostics.visible = false;
  }
  function close() {
    if (signal.aborted) return;
    clearTimeout(timer);
    closePointer();
    lifecycle.abort();
    events.length = 0;
    diagnostics.ready = false;
    resetTiming();
    window.removeEventListener('pagehide', close);
    onClose?.();
  }
  function fail() {
    if (signal.aborted || failing) return;
    failing = true;
    diagnostics.ready = false;
    diagnostics.error = 'Original ASCII renderer stopped';
    // Send the bounded status before aborting existing requests.
    request('status', {status:'error', message:diagnostics.error}).catch(() => {}).finally(close);
  }
  function closePointer() {
    const captured = pointer;
    pointer = null;
    if (captured !== null && canvas.hasPointerCapture(captured)) canvas.releasePointerCapture(captured);
  }
  async function refresh() {
    const next = await request('state').then(response => response.json());
    // The browser can launch before the first Tk poll.
    if (signal.aborted || next.character !== character || typeof next.generation !== 'string') return;
    if (state?.inputEpoch !== next.inputEpoch) {
      events.length = 0;
      closePointer();
      resetTiming();
    } else if (state?.mood !== next.mood || state?.animation !== next.animation ||
               state?.actionId !== next.actionId) {
      resetTiming();
    }
    const signature = JSON.stringify(next);
    state = next;
    if (signature !== stateSignature) {
      await onState?.(next);
      stateSignature = signature;
    }
    if (!diagnostics.ready && !signal.aborted) {
      await request('status', {status:'ready'});
      if (signal.aborted) return;
      diagnostics.ready = true;
      if (firstReport) {
        request('status', firstReport).catch(() => {});
        firstReport = null;
      }
    }
  }
  async function pollState() {
    if (signal.aborted || failing || polling) return;
    clearTimeout(timer);
    polling = true;
    try {
      await refresh();
    } catch (error) {
      fail();
      throw error;
    } finally {
      polling = false;
      if (!signal.aborted && !failing) timer = setTimeout(() => pollState().catch(() => {}), POLL_MS);
    }
  }
  function start() {
    if (!starting) starting = pollState();
    return starting;
  }

  async function sendEvents() {
    if (eventInFlight) return;
    eventInFlight = true;
    try {
      while (events.length && !signal.aborted) {
        const payload = events.shift();
        if (!state?.active || payload.epoch !== state.inputEpoch) continue;
        // 409 means the epoch changed since this input was captured.
        await request('event', payload).catch(() => {});
      }
    } finally {
      eventInFlight = false;
    }
  }
  function inputActive() {
    return diagnostics.ready && state?.active && !document.hidden && !signal.aborted;
  }
  function artBounds() {
    const box = canvas.getBoundingClientRect();
    if (!box.width || !box.height || !canvas.width || !canvas.height) return null;
    const scale = Math.min(box.width / canvas.width, box.height / canvas.height);
    const width = canvas.width * scale, height = canvas.height * scale;
    return {left:box.left + (box.width-width)/2, top:box.top + (box.height-height)/2, width, height};
  }
  function post(type, event) {
    if (!inputActive() && type !== 'cancel') return;
    if (signal.aborted || !state?.active || !diagnostics.ready) return;
    const payload = {type, epoch:state.inputEpoch};
    if (type.startsWith('pointer_')) {
      const box = artBounds();
      if (!box) return;
      payload.x = Math.max(0, Math.min(319, Math.floor((event.clientX-box.left)*320/box.width)));
      payload.y = Math.max(0, Math.min(239, Math.floor((event.clientY-box.top)*240/box.height)));
    }
    if (type === 'pointer_move' && events.at(-1)?.type === type) events.pop();
    if (events.length >= 32) {
      const move = events.findIndex(item => item.type === 'pointer_move');
      if (move !== -1) events.splice(move, 1);
      else {
        // A bounded queue must terminate the active gesture if it overflows.
        events.length = 0;
        events.push({type:'cancel', epoch:state.inputEpoch});
        closePointer();
        if (type.startsWith('pointer_')) { void sendEvents(); return; }
      }
    }
    events.push(payload);
    void sendEvents();
  }
  canvas.addEventListener('pointerdown', event => {
    if (!inputActive() || pointer !== null || !event.isPrimary || event.button !== 0) return;
    const box = artBounds();
    if (!box || event.clientX < box.left || event.clientX >= box.left + box.width ||
        event.clientY < box.top || event.clientY >= box.top + box.height) return;
    pointer = event.pointerId;
    canvas.setPointerCapture(pointer);
    post('pointer_down', event);
  }, {signal});
  canvas.addEventListener('pointermove', event => {
    if (event.pointerId === pointer) post('pointer_move', event);
  }, {signal});
  canvas.addEventListener('pointerup', event => {
    if (event.pointerId !== pointer) return;
    post('pointer_up', event);
    closePointer();
  }, {signal});
  function cancelPointer(event) {
    if (event.pointerId !== pointer) return;
    post('cancel', event);
    closePointer();
  }
  canvas.addEventListener('pointercancel', cancelPointer, {signal});
  canvas.addEventListener('lostpointercapture', cancelPointer, {signal});
  window.addEventListener('keydown', event => {
    if (!inputActive()) return;
    const type = event.ctrlKey && event.key.toLowerCase() === 'q' ? 'quit_app' :
      event.shiftKey && event.key === 'Enter' ? 'animation_request' : SHORTCUTS.get(event.key);
    if (type) {
      event.preventDefault();
      if (!event.repeat) post(type, event);
    }
  }, {signal});
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      if (pointer !== null) post('cancel');
      closePointer();
      resetTiming();
    } else if (starting) {
      pollState().catch(() => {});
    }
  }, {signal});
  window.addEventListener('pagehide', close, {once:true});

  // Call after the actual canvas draw. Intervals are draw-completion cadence.
  function rendered({animationTime} = {}) {
    const at = performance.now();
    if (signal.aborted || !state?.active || document.hidden ||
        !Number.isFinite(animationTime) || animationTime < 0) return;
    const size = [canvas.width, canvas.height];
    if (diagnostics.renderSize?.some((value, i) => value !== size[i])) resetTiming();
    if (previous !== null) {
      const gap = at - previous;
      if (gap >= 0 && gap <= 86400000) {
        gaps[cursor] = gap;
        cursor = (cursor + 1) % GAP_LIMIT;
        count = Math.min(count + 1, GAP_LIMIT);
      }
    }
    previous = at;
    const {character,presentation,mood,animation} = state;
    Object.assign(diagnostics, {
      character, presentation, mood, animation, animationTime, renderSize:size,
      visible:true, frames:diagnostics.frames + 1,
    });
    if (reportAt !== null && at - reportAt < 1000) return;
    const sorted = gaps.slice(0, count).sort();
    const rank = fraction => sorted[Math.ceil(count * fraction)-1];
    const frameTiming = count ? {count,p50Ms:rank(.5),p95Ms:rank(.95),maxMs:sorted[count-1]} : null;
    diagnostics.frameTiming = frameTiming;
    reportAt = at;
    count = cursor = 0;
    const payload = {status:'ready', diagnostics:{
      character, presentation, mood, animation, animationTime, renderSize:size,
      visible:true, frames:diagnostics.frames, frameTiming,
    }};
    if (diagnostics.ready) request('status', payload).catch(() => {});
    else firstReport = payload; // Readiness is acknowledged only after onState finishes.
  }

  return {start, rendered, fail, close, get visible() { return diagnostics.visible; }};
}
