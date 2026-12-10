import {strict as assert} from "node:assert";
import {test} from "node:test";
import {createOneEuro, createPointSmoother} from "../pocket_pi/web/static/hand/smoothing.mjs";

// Deterministic noise so the numbers are reproducible.
function noise(i) {
    const s = Math.sin(i * 12.9898) * 43758.5453;
    return (s - Math.floor(s) - .5) * 2;
}

test("a still hand's jitter is reduced several times", () => {
    const filter = createOneEuro();
    const raw = [], out = [];
    for (let i = 0; i < 300; i++) {
        const value = .5 + noise(i) * .004;
        raw.push(value);
        out.push(filter.filter(value, i * 33));
    }
    const sd = values => {
        const tail = values.slice(60), mean = tail.reduce((a, b) => a + b) / tail.length;
        return Math.sqrt(tail.reduce((a, b) => a + (b - mean) ** 2, 0) / tail.length);
    };
    assert.ok(sd(out) < sd(raw) / 2.5, `${sd(out)} vs ${sd(raw)}`);
});

test("a fast sweep lags by less than 20 ms of motion", () => {
    const filter = createOneEuro();
    let lag = 0;
    for (let i = 0; i <= 30; i++) {
        const value = i * .02; // 0.6 of the screen per second at 30 Hz
        lag = value - filter.filter(value, i * 33);
    }
    assert.ok(lag < .012, String(lag));
});

test("the first sample and a reset pass through unchanged", () => {
    const smoother = createPointSmoother();
    assert.deepEqual(smoother.filter({x: .2, y: .3}, 0), {x: .2, y: .3});
    smoother.filter({x: .8, y: .9}, 33);
    smoother.reset();
    assert.deepEqual(smoother.filter({x: .7, y: .1}, 66), {x: .7, y: .1});
});

test("the predictor extrapolates at most one result interval ahead and clamps to the screen", async () => {
    const {createCursorPredictor} = await import("../pocket_pi/web/static/hand/smoothing.mjs");
    const predictor = createCursorPredictor({maxAheadMs: 50});
    assert.equal(predictor.at(0), null);
    predictor.push({x: .5, y: .5}, 0);
    assert.deepEqual(predictor.at(20), {x: .5, y: .5});
    predictor.push({x: .52, y: .5}, 40);
    assert.deepEqual(predictor.at(40), {x: .52, y: .5});
    const half = predictor.at(60);
    assert.ok(Math.abs(half.x - .53) < 1e-9, String(half.x));
    const capped = predictor.at(500);
    assert.ok(Math.abs(capped.x - .54) < 1e-9, String(capped.x));
    predictor.push({x: .99, y: .5}, 80);
    assert.equal(predictor.at(120).x, 1);
    predictor.reset();
    assert.equal(predictor.at(130), null);
});
