import {strict as assert} from "node:assert";
import {test} from "node:test";
import {createHandStats} from "../pocket_pi/web/static/hand/stats.mjs";

test("summary reports p50/p95 per stage and the effective rate over the window", () => {
    const stats = createHandStats({size: 120, now: () => 0});
    for (let i = 0; i < 200; i++) {
        const frame = i * 100;
        stats.frame();
        stats.record({frame, send: frame + 5, result: frame + 45, apply: frame + 50 + (i % 10), infer: 30});
    }
    stats.drop();
    const s = stats.summary();
    assert.equal(s.samples, 120);
    assert.deepEqual(s.wait, {p50: 5, p95: 5});
    assert.deepEqual(s.worker, {p50: 40, p95: 40});
    assert.deepEqual(s.infer, {p50: 30, p95: 30});
    assert.deepEqual(s.total, {p50: 54, p95: 59});
    assert.ok(Math.abs(s.hz - 10) < .2, s.hz);
    assert.ok(s.gap.p50 >= 90 && s.gap.p95 <= 110, JSON.stringify(s.gap));
    assert.equal(s.handRate, 1);
    assert.equal(s.videoFrames, 200);
    assert.equal(s.skippedFrames, 1);
});

test("incomplete samples are ignored and reset clears the window", () => {
    const stats = createHandStats();
    stats.record({frame: 0, send: NaN, result: 4, apply: 5});
    assert.equal(stats.summary().samples, 0);
    assert.equal(stats.summary().hz, null);
    stats.record({frame: 0, send: 1, result: 4, apply: 5, infer: NaN});
    assert.equal(stats.summary().infer.p50, null);
    stats.reset();
    assert.equal(stats.summary().samples, 0);
});
