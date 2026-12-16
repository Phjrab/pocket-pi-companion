import assert from "node:assert/strict";
import {test} from "node:test";
import {handConfig, handConfigFrom} from "../pocket_pi/web/static/hand/config.mjs";
import {createGestureTracker, fingerPose} from "../pocket_pi/web/static/hand/gestures.mjs";
import {createRpsGame, rpsResult} from "../pocket_pi/web/static/hand/game.mjs";

function hand(pose, {x = .5, y = .6, size = .1} = {}) {
    const points = Array.from({length: 21}, () => ({x, y}));
    points[9] = {x, y: y - size};
    points[3] = {x: x - size * .5, y: y - size * .3};
    points[4] = {x: x - size * .6, y: y - size * (pose === "thumbs_up" ? 1.2 : .4)};
    const fingers = {palm: 15, point: 1, scissors: 3}[pose] ?? 0;
    for (const [index, tip] of [8, 12, 16, 20].entries()) {
        const fingerX = x + (index - 1) * size * .22;
        points[tip - 2] = {x: fingerX, y: y - size * 1.5};
        points[tip] = {x: fingerX, y: y - size * (fingers & (1 << index) ? 2 : 1.15)};
    }
    return points;
}

function sample(tracker, pose, at, options = {}) {
    const {x, y, size, phase = "hover", ...context} = options;
    const points = hand(pose, {x, y, size});
    return tracker.update(points, {x: .5, y: .6, phase}, at, {onStage: true, ...context});
}

test("finger poses discriminate pointing, thumb, V, fist and palm at different scales", () => {
    for (const size of [.045, .1, .2]) {
        for (const pose of ["point", "thumbs_up", "scissors", "fist", "palm"]) {
            assert.equal(fingerPose(hand(pose, {size}), size), pose);
        }
    }
});

test("wave takes three actual wrist reversals within the window", () => {
    const trace = [.45, .50, .43, .50, .43];
    for (const step of [100, 260]) {
        const tracker = createGestureTracker();
        const events = trace.map((x, i) => sample(tracker, "palm", i * step, {x}));
        assert.deepEqual(events, [null, null, null, null, {kind: "wave"}]);
    }
    const stale = createGestureTracker();
    const times = [0, 250, 500, 750, 1000, 1250, 1500, 1750, 2000];
    const x = [.45, .50, .43, .43, .43, .43, .43, .50, .43];
    assert.ok(times.every((at, index) => sample(stale, "palm", at, {x: x[index]}) === null));
    const menu = createGestureTracker();
    assert.ok(trace.every((x, i) => !sample(menu, "palm", i * 100, {x, onStage: false})));
});

test("poke uses the raw index tip and needs 300 ms over the same target; three react differently", () => {
    const tracker = createGestureTracker();
    assert.equal(sample(tracker, "point", 0, {hits: () => false}), null);
    let seen;
    const hits = (x, y) => { seen = [x, y]; return true; };
    for (const start of [100, 1000, 2000]) {
        sample(tracker, "point", start, {hits});
        assert.equal(sample(tracker, "point", start + 150, {hits}), null);
        assert.equal(sample(tracker, "point", start + 299, {hits}), null);
        assert.deepEqual(sample(tracker, "point", start + 300, {hits}),
                         {kind: "poke", repeated: start === 2000});
        assert.equal(sample(tracker, "point", start + 330, {hits}), null);
        sample(tracker, "fist", start + 350);
    }
    assert.ok(Math.abs(seen[0] - .522) < 1e-8 && Math.abs(seen[1] - .4) < 1e-8);
    const moving = createGestureTracker();
    sample(moving, "point", 0, {hits});
    assert.equal(sample(moving, "point", 300, {x: .6, hits}), null);
});

test("thumb and V fire once per hold; the game instead consumes scissors as its own pose", () => {
    for (const [shape, kind] of [["thumbs_up", "thumbs_up"], ["scissors", "v_sign"]]) {
        const tracker = createGestureTracker();
        assert.equal(sample(tracker, shape, 0), null);
        assert.equal(sample(tracker, shape, 179), null);
        assert.deepEqual(sample(tracker, shape, 180), {kind});
        assert.equal(sample(tracker, shape, 260), null);
        assert.equal(sample(tracker, shape, 410, {game: true}), null);
        assert.equal(tracker.gamePose, shape === "scissors" ? "scissors" : null);
    }
});

test("high five takes 40 percent growth in 300 ms and wins over a coincident wave", () => {
    const tracker = createGestureTracker();
    for (const [i, x] of [.45, .50, .43, .50].entries()) {
        assert.equal(sample(tracker, "palm", i * 75, {x}), null);
    }
    assert.deepEqual(sample(tracker, "palm", 300, {x: .43, size: .141}), {kind: "high_five"});
    assert.equal(sample(tracker, "palm", 400, {size: .141}), null);
    const slow = createGestureTracker();
    sample(slow, "palm", 0);
    assert.equal(sample(slow, "palm", 301, {size: .141}), null);
});

test("shake needs an active grab; release uses recent signed wrist velocity, not the pinch midpoint", () => {
    const tracker = createGestureTracker();
    for (const axis of ["x", "y"]) {
        for (const [i, value] of [.45, .50, .44, .5, .44, .5].entries()) {
            const result = sample(tracker, "fist", i * 110, {[axis]: value, phase: "drag", grabbed: true});
            assert.deepEqual(result, i === 5 ? {kind: "shake_while_grabbed"} : null);
        }
        tracker.reset();
    }
    for (const [time, x] of [[0, .65], [40, .57], [80, .49]]) {
        assert.equal(sample(tracker, "palm", time, {x, phase: "drag", grabbed: true}), null);
    }
    const thrown = sample(tracker, "palm", 120, {x: .41, phase: "release", grabbed: true});
    assert.equal(thrown.kind, "throw");
    assert.ok(Math.abs(thrown.vx - 2) < 1e-8 && thrown.vy === 0);
    assert.equal(sample(tracker, "palm", 160, {x: .34, phase: "release", grabbed: false}), null);
    sample(tracker, "palm", 200, {x: .4, phase: "drag", grabbed: true});
    assert.equal(sample(tracker, "palm", 240, {x: .4, phase: "release", grabbed: true}), null);
});

test("return requires measured absence over two seconds, never a fresh start or explicit reset", () => {
    const tracker = createGestureTracker();
    assert.equal(sample(tracker, "palm", 0), null);
    tracker.update(null, null, 20);
    assert.equal(sample(tracker, "palm", 2020), null);
    tracker.update(null, null, 2050);
    assert.deepEqual(sample(tracker, "palm", 4051), {kind: "hand_return", x: .5, y: .6});
    tracker.update(null, null, 4100);
    tracker.reset();
    assert.equal(sample(tracker, "palm", 7000), null);
    assert.equal(handConfigFrom("?handcfg=waveTurns:9").waveTurns, 3);
    assert.equal(handConfigFrom("?handdebug=1&handcfg=waveTurns:9").waveTurns, 9);
});

test("RPS runs 3-2-1, scores every outcome, and retries if the last pose is stale or absent", () => {
    let now = 0, pending, pick = 0;
    const ticks = [], messages = [], results = [];
    const host = {
        performance: {now: () => now},
        setTimeout(run) { pending = run; return 1; },
        clearTimeout() { pending = null; },
    };
    const game = createRpsGame(host, handConfig, {
        ready: () => true, random: () => pick, describe: message => messages.push(message),
        tick: count => ticks.push(count), result: (...args) => results.push(args),
    });
    function round(pose, at, random) {
        const start = now;
        pick = random;
        assert.ok(game.start());
        assert.equal(game.start(), false);
        for (const elapsed of [1000, 2000, 3000]) {
            now = start + elapsed;
            if (elapsed === 3000) game.sample(pose, start + at);
            pending();
        }
    }
    round("palm", 2900, 0);
    round("palm", 2900, .99);
    round("palm", 2900, .5);
    round("palm", 2600, 0);
    round(null, 2900, 0);
    assert.deepEqual(ticks, Array.from({length: 5}, () => [3, 2, 1]).flat());
    assert.deepEqual(results, [
        ["win", {user: 1, character: 0, draws: 0}],
        ["loss", {user: 1, character: 1, draws: 0}],
        ["draw", {user: 1, character: 1, draws: 1}],
    ]);
    assert.match(messages.at(-1), /다시/);
    assert.equal(rpsResult("scissors", "palm"), "win");
    assert.equal(rpsResult("fist", "scissors"), "win");
    assert.equal(rpsResult("thumbs_up", "fist"), "retry");
});
