import {strict as assert} from "node:assert";
import {test} from "node:test";
import {createPinchTracker} from "../pocket_pi/web/static/hand/pinch.mjs";

function hand(ratio, {x = .5, y = .5, palm = .25} = {}) {
    const landmarks = Array.from({length: 21}, () => ({x, y}));
    const halfGap = palm * ratio / 2;
    landmarks[4] = {x: x - halfGap, y};
    landmarks[8] = {x: x + halfGap, y};
    landmarks[9] = {x, y: y - palm};
    return landmarks;
}

test("the fingertip midpoint is mirrored horizontally and clamped to the screen", () => {
    const tracker = createPinchTracker();
    const angled = hand(.5);
    angled[4] = {x: .125, y: .25};
    angled[8] = {x: .375, y: .5};
    assert.deepEqual(tracker.update(angled), {x: .75, y: .375, phase: "hover"});
    assert.deepEqual(tracker.update(hand(.5, {x: -.1, y: 1.03})), {x: 1, y: 1, phase: "hover"});
    assert.deepEqual(tracker.update(hand(.5, {x: 1.07, y: -.02})), {x: 0, y: 0, phase: "hover"});
});

test("a new hand must open before its first grab", () => {
    const tracker = createPinchTracker();
    for (const ratio of [.15, .33, .15, .5]) {
        assert.equal(tracker.update(hand(ratio)).phase, "hover");
    }
    assert.equal(tracker.update(hand(.15)).phase, "grab");
});

test("hysteresis keeps a pinch held between thresholds and releases only once", () => {
    const tracker = createPinchTracker();
    const ratios = [.5, .33, .20, .29, .39, .21, .45, .50, .18];
    assert.deepEqual(ratios.map(ratio => tracker.update(hand(ratio)).phase),
        ["hover", "hover", "grab", "drag", "drag", "drag", "release", "hover", "grab"]);
    assert.deepEqual(tracker.update(hand(.20, {x: .25, y: .375})), {x: .75, y: .375, phase: "drag"});
});

test("changing the hand's apparent size preserves pinch state transitions", () => {
    for (const palm of [.03, .12, .35]) {
        const tracker = createPinchTracker();
        const phases = [.60, .24, .30, .42].map(ratio => tracker.update(hand(ratio, {palm})).phase);
        assert.deepEqual(phases, ["hover", "grab", "drag", "release"]);
    }
});

test("loss and invalid samples drop a grab and disarm the next detected hand", () => {
    const nonfinite = hand(.15);
    nonfinite[8].x = Number.NaN;
    const invalidSamples = [null, undefined, [], hand(.15, {palm: 0}), nonfinite, {}];
    for (const sample of invalidSamples) {
        const tracker = createPinchTracker();
        tracker.update(hand(.5));
        assert.equal(tracker.update(hand(.15)).phase, "grab");
        assert.equal(tracker.update(sample), null);
        assert.equal(tracker.update(hand(.15)).phase, "hover");
        assert.equal(tracker.update(hand(.5)).phase, "hover");
        assert.equal(tracker.update(hand(.15)).phase, "grab");
    }
});

test("an explicit reset drops a drag without emitting a release", () => {
    const tracker = createPinchTracker();
    tracker.update(hand(.5));
    tracker.update(hand(.15));
    assert.equal(tracker.update(hand(.15)).phase, "drag");
    tracker.reset();
    assert.equal(tracker.update(hand(.15)).phase, "hover");
    assert.equal(tracker.update(hand(.5)).phase, "hover");
    assert.equal(tracker.update(hand(.15)).phase, "grab");
});
