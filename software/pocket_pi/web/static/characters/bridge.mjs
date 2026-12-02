// Browser host for the unchanged Pocket runtime. The parent owns the shared state.
import {referencePlacement} from "/static/characters/reference-placement.mjs";

const protocol = "pocket-pi-character";
const origin = window.location.origin;

function send(type, fields = {}) {
    if (window.parent !== window) window.parent.postMessage({protocol, type, ...fields}, origin);
}

if (document.body?.dataset.unavailable) send("unavailable");

export function createReferenceBridge(canvas, {character, onState, onClose}) {
    const lifecycle = new AbortController();
    const {signal} = lifecycle;
    const diagnostics = {character, ready: false, frames: 0, visible: false, frameTiming: null};
    window.pocketPiReference = diagnostics;
    let state, pending, placement, running = false, resolveStart, pointer = null;
    let previous, reportAt = -Infinity;
    const gaps = [];
    const starting = new Promise(resolve => { resolveStart = resolve; });

    function post(type, fields) {
        send(type, {character, generation: state?.generation, ...fields});
    }

    function cancelPointer() {
        const captured = pointer;
        pointer = null;
        if (captured !== null && canvas.hasPointerCapture(captured)) canvas.releasePointerCapture(captured);
    }

    function resetTiming() {
        previous = undefined;
        reportAt = -Infinity;
        gaps.length = 0;
        diagnostics.visible = false;
        diagnostics.frameTiming = null;
    }

    function close() {
        if (signal.aborted) return;
        cancelPointer();
        lifecycle.abort();
        placement?.close();
        delete window.pocketPiReferencePlacement;
        pending = null;
        diagnostics.ready = false;
        resetTiming();
        resolveStart();
        onClose();
    }

    function fail() {
        if (signal.aborted) return;
        diagnostics.error = "Original ASCII renderer stopped";
        post("error");
        close();
    }

    async function applyState() {
        if (running) return;
        running = true;
        try {
            while (pending && !signal.aborted) {
                const next = pending;
                pending = null;
                if (state?.inputEpoch !== next.inputEpoch || state?.active !== next.active) cancelPointer();
                if (state?.mood !== next.mood || state?.active !== next.active ||
                    state?.animation !== next.animation || state?.actionId !== next.actionId) resetTiming();
                state = next;
                document.documentElement.toggleAttribute("data-composite", next.composite === true);
                if (next.handPlacement && !placement) {
                    const stage = window.pocketReferenceStage;
                    await stage.ready;
                    if (signal.aborted) return;
                    const creator = document.querySelector("body > iframe")?.contentWindow;
                    placement = referencePlacement(canvas, creator, stage, character,
                        () => state.theme === "classic" || state.presentation === "demo", () => state.animation);
                    window.pocketPiReferencePlacement = placement;
                }
                await onState(state);
                if (signal.aborted) return;
                if (!diagnostics.ready) {
                    diagnostics.ready = true;
                    post("ready");
                    resolveStart();
                }
            }
        } catch {
            fail();
        } finally {
            running = false;
        }
    }

    window.addEventListener("message", event => {
        const data = event.data;
        if (event.source !== window.parent || event.source === window || event.origin !== origin ||
            data?.protocol !== protocol) return;
        if (data.type === "close") {
            close();
            return;
        }
        const next = data.snapshot;
        if (data.type !== "state" || next?.character !== character ||
            !Number.isSafeInteger(next.generation) || !Number.isSafeInteger(next.inputEpoch) ||
            (state && next.generation !== state.generation)) return;
        if (!next.active || state?.inputEpoch !== next.inputEpoch) cancelPointer();
        pending = next;
        void applyState();
    }, {signal});

    function artContains(event) {
        const box = canvas.getBoundingClientRect();
        const scale = Math.min(box.width / canvas.width, box.height / canvas.height);
        const width = canvas.width * scale, height = canvas.height * scale;
        const x = event.clientX - box.left - (box.width - width) / 2;
        const y = event.clientY - box.top - (box.height - height) / 2;
        return x >= 0 && y >= 0 && x < width && y < height;
    }

    canvas.style.touchAction = "none";
    canvas.addEventListener("pointerdown", event => {
        if (pointer !== null || !state?.active || !state.interactive || !diagnostics.ready ||
            document.hidden || !event.isPrimary || event.button !== 0 || !artContains(event)) return;
        pointer = event.pointerId;
        canvas.setPointerCapture(pointer);
    }, {signal});
    canvas.addEventListener("pointerup", event => {
        if (event.pointerId !== pointer) return;
        cancelPointer();
        if (artContains(event)) post("touch", {inputEpoch: state.inputEpoch});
    }, {signal});
    for (const name of ["pointercancel", "lostpointercapture"]) {
        canvas.addEventListener(name, event => {
            if (event.pointerId === pointer) cancelPointer();
        }, {signal});
    }
    window.addEventListener("blur", cancelPointer, {signal});
    window.addEventListener("pagehide", close, {signal});
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
            cancelPointer();
            resetTiming();
        }
    }, {signal});

    function rendered({animationTime}) {
        if (signal.aborted || !state?.active || document.hidden) return;
        const now = performance.now();
        if (previous !== undefined) {
            if (gaps.length === 120) gaps.shift();
            gaps.push(now - previous);
        }
        previous = now;
        Object.assign(diagnostics, {
            presentation: state.presentation, mood: state.mood, animation: state.animation,
            animationTime, renderSize: [canvas.width, canvas.height], visible: true,
            frames: diagnostics.frames + 1,
        });
        if (now - reportAt < 1000) return;
        const sorted = gaps.slice().sort((a, b) => a - b);
        const count = sorted.length;
        const rank = fraction => sorted[Math.ceil(count * fraction) - 1];
        diagnostics.frameTiming = count ? {count, p50Ms: rank(.5), p95Ms: rank(.95), maxMs: sorted.at(-1)} : null;
        reportAt = now;
        gaps.length = 0;
        post("diagnostics", {value: diagnostics});
    }

    return {start: () => starting, rendered, fail, close, get visible() { return diagnostics.visible; }};
}
