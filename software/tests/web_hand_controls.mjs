import {strict as assert} from "node:assert";
import {test} from "node:test";
import {mountHandControls} from "../pocket_pi/web/static/hand/control.mjs";

const settle = () => new Promise(resolve => setImmediate(resolve));
const point = phase => ({phase, x: .25, y: .65});

class Element extends EventTarget {
    attributes = new Map();
    style = {};
    setAttribute(name, value) { this.attributes.set(name, value); }
    removeAttribute(name) { this.attributes.delete(name); }
    toggleAttribute(name, force = !this.attributes.has(name)) {
        if (force) this.setAttribute(name, ""); else this.removeAttribute(name);
        return Boolean(force);
    }
}

function makeCamera() {
    const track = new EventTarget();
    track.readyState = "live";
    track.stop = () => { track.readyState = "ended"; };
    return {track, stream: {getVideoTracks: () => [track], getTracks: () => [track]}};
}

function fixture() {
    const camera = makeCamera();
    const calls = [], options = [], frames = [];
    let now = 0, pendingFrame, closes = 0;
    let stage = {handDrag(...args) { calls.push(args); return true; }};
    const host = {
        navigator: {mediaDevices: {getUserMedia: async constraints => { options.push(constraints); return camera.stream; }}},
        performance: {now: () => now},
        setInterval, clearInterval, setTimeout, clearTimeout,
    };
    const [toggle, status, cursor, video] = Array.from({length: 4}, () => new Element());
    toggle.ownerDocument = {defaultView: host};
    cursor.hidden = true;
    video.readyState = 4;
    video.play = async () => {};
    video.pause = () => {};
    video.requestVideoFrameCallback = cb => { pendingFrame = cb; return cb; };
    video.cancelVideoFrameCallback = cb => { if (pendingFrame === cb) pendingFrame = null; };
    const pipeline = {
        tracker: {update: result => result},
        detector: {
            detect(_, time) { frames.push(time); return null; },
            close() { closes++; },
        },
    };
    const make = (load = async () => pipeline, menu) => mountHandControls({toggle, status, cursor, video, menu, getStage: () => stage}, load);
    return {make, host, toggle, status, cursor, video, camera, calls, options, pipeline, frames,
        setStage(value) { stage = value; },
        click() { toggle.dispatchEvent(new Event("click")); },
        frame(time, id) { now = time; pendingFrame?.(now, {presentedFrames: id}); return settle(); },
        closes: () => closes,
    };
}

test("opt-in reads each distinct video frame at up to 30 fps and releases on hand loss", async () => {
    const ui = fixture();
    const hand = ui.make();
    try {
        assert.deepEqual(ui.options, []);
        const results = [point("hover"), point("grab"), {...point("drag"), y: .55}, null];
        ui.pipeline.detector.detect = (_, time) => { ui.frames.push(time); return results.shift(); };
        ui.click();
        await settle();
        assert.deepEqual(ui.options, [{audio: false, video: {
            width: {ideal: 640, max: 640}, height: {ideal: 480, max: 480}, frameRate: {ideal: 30, max: 30},
        }}]);
        await ui.frame(100, 1);
        await ui.frame(133, 1); // A repeated frame is never processed twice.
        await ui.frame(166, 2);
        await ui.frame(200, 3);
        assert.equal(ui.cursor.style.left, "25%");
        assert.equal(ui.cursor.attributes.has("data-grabbed"), true);
        await ui.frame(233, 4);
        assert.equal(ui.cursor.hidden, true);
        assert.deepEqual(ui.frames, [100, 166, 200, 233]);
        assert.deepEqual(ui.calls.map(([phase]) => phase), ["grab", "drag", "release"]);
        ui.click();
        assert.equal(ui.camera.track.readyState, "ended");
        assert.equal(ui.video.srcObject, null);
        assert.equal(ui.closes(), 1);
        assert.deepEqual(ui.calls.at(-1), ["reset", .25, .55]);
        assert.match(ui.status.textContent, /원래 위치/);
    } finally { hand.stop(); }
});

test("repeated hover frames keep the cursor in the ungrabbed state", async () => {
    const ui = fixture();
    const hand = ui.make();
    try {
        ui.pipeline.detector.detect = () => point("hover");
        ui.click();
        await settle();
        for (const frame of [1, 2, 3]) {
            await ui.frame(frame * 100, frame);
            assert.equal(ui.cursor.hidden, false);
            assert.equal(ui.cursor.attributes.has("data-grabbed"), false);
        }
        assert.deepEqual(ui.calls, []);
    } finally { hand.stop(); }
});

test("a video stream that resolves after leaving home is stopped without touching a later run", async () => {
    const ui = fixture();
    const hand = ui.make();
    try {
        let allow;
        ui.host.navigator.mediaDevices.getUserMedia = () => new Promise(resolve => { allow = resolve; });
        ui.click();
        const stale = makeCamera();
        const stage = {handDrag() { return true; }};
        ui.setStage(null);
        hand.sync();
        assert.equal(ui.toggle.disabled, true);
        assert.equal(ui.toggle.attributes.get("aria-pressed"), "false");
        ui.setStage(stage);
        hand.sync();
        const allowStale = allow;
        ui.click();
        allow(ui.camera.stream);
        await settle();
        allowStale(stale.stream);
        await settle();
        assert.equal(stale.track.readyState, "ended");
        assert.equal(ui.camera.track.readyState, "live");
        assert.equal(ui.video.srcObject, ui.camera.stream);
    } finally { hand.stop(); }
});

test("closing during setup or inference makes late results harmless", async () => {
    const setup = fixture();
    let loaded, signal;
    const hand = setup.make(lifetime => new Promise(resolve => { loaded = resolve; signal = lifetime; }));
    setup.click();
    await settle();
    assert.equal(signal.aborted, false);
    setup.setStage(null);
    hand.sync();
    assert.equal(signal.aborted, true);
    assert.equal(setup.camera.track.readyState, "ended");
    loaded(setup.pipeline);
    await settle();
    assert.equal(setup.closes(), 1);

    const ui = fixture();
    const running = ui.make();
    let detected;
    ui.pipeline.detector.detect = () => new Promise(resolve => { detected = resolve; });
    ui.click();
    await settle();
    await ui.frame(100, 1);
    const devices = ui.host.navigator.mediaDevices;
    const events = new EventTarget();
    devices.addEventListener = events.addEventListener.bind(events);
    devices.removeEventListener = events.removeEventListener.bind(events);
    devices.getUserMedia = async () => { throw new DOMException("Absent", "NotFoundError"); };
    ui.camera.track.dispatchEvent(new Event("ended"));
    detected(point("grab"));
    await settle();
    assert.equal(ui.toggle.attributes.get("aria-pressed"), "true");
    assert.equal(ui.cursor.hidden, true);
    assert.deepEqual(ui.calls, []);
    assert.match(ui.status.textContent, /기다리는/);
    const replacement = makeCamera();
    devices.getUserMedia = async () => replacement.stream;
    events.dispatchEvent(new Event("devicechange"));
    await settle();
    assert.equal(ui.video.srcObject, replacement.stream);
    running.stop();
});

test("worker initialization receives immediate cancellation when the toggle is turned off", async () => {
    const ui = fixture();
    let cancelled = false;
    const hand = ui.make(signal => new Promise((resolve, reject) => {
        signal.addEventListener("abort", () => { cancelled = true; reject(signal.reason); }, {once: true});
    }));
    try {
        ui.click();
        await settle();
        ui.click();
        assert.equal(cancelled, true);
        assert.equal(ui.camera.track.readyState, "ended");
        await settle();
        assert.equal(ui.status.textContent, "손동작을 껐어요.");
    } finally { hand.stop(); }
});

test("one async worker inference is in flight and close may reject it with AbortError", async () => {
    const ui = fixture();
    const hand = ui.make();
    try {
        let finish, cancel;
        const calls = [];
        ui.pipeline.detector.detect = (_, time) => new Promise((resolve, reject) => {
            calls.push(time);
            finish = resolve;
            cancel = reject;
        });
        ui.pipeline.detector.close = () => cancel(new DOMException("Detector closed", "AbortError"));
        ui.click();
        await settle();
        await ui.frame(100, 1);
        await ui.frame(200, 2);
        await ui.frame(300, 3);
        assert.deepEqual(calls, [100]);
        finish(point("hover"));
        await settle();
        // Only the newest waiting frame runs, right after the previous result.
        assert.deepEqual(calls, [100, 300]);
        finish(point("hover"));
        await settle();
        await ui.frame(400, 4);
        assert.deepEqual(calls, [100, 300, 400]);
        ui.click();
        await settle();
        assert.equal(ui.cursor.hidden, true);
        assert.equal(ui.status.textContent, "손동작을 껐어요.");
        assert.deepEqual(ui.calls, []);
    } finally { hand.stop(); }
});

test("magnetic cursor stays centered while a pinch confirms the original button once", async () => {
    const ui = fixture(), activated = [], button = {};
    const phases = ["hover", "hover", "grab", "drag", null];
    const hand = ui.make(undefined, {
        locate: p => ({button, armed: true, onStage: false, x: p.x, cursor: {x: .6, y: .4}}),
        activate: (control, x) => activated.push([control, x]), reset() {}, clear() {},
    });
    try {
        ui.pipeline.detector.detect = () => {
            const phase = phases.shift();
            return phase && point(phase);
        };
        ui.click();
        await settle();
        await ui.frame(100, 1);
        await ui.frame(150, 2);
        assert.equal(ui.cursor.style.left, "60%");
        assert.equal(ui.cursor.style.top, "40%");
        assert.deepEqual(activated, []);
        await ui.frame(200, 3);
        await ui.frame(250, 4);
        assert.deepEqual(activated, [[button, .25]]);
        await ui.frame(300, 5);
        assert.ok(ui.cursor.hidden);
    } finally { hand.stop(); }
});
