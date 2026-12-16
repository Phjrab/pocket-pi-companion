import {strict as assert} from "node:assert";
import {test} from "node:test";
import {clockText, lightMode, lightPercent} from "../pocket_pi/web/static/tools/focus-sensors.mjs";

test("focus clock floors elapsed seconds and keeps hours", () => {
    assert.equal(clockText(999), "00:00:00");
    assert.equal(clockText(1000), "00:00:01");
    assert.equal(clockText(3_661_100), "01:01:01");
});

test("light calibration clips the range and accepts either ADC direction", () => {
    assert.equal(lightPercent(600, 400, 800), 50);
    assert.equal(lightPercent(700, 900, 100), 25);
    assert.equal(lightPercent(999, 900, 100), 0);
    assert.equal(lightPercent(70, 900, 100), 100);
    for (const bad of [null, NaN, -1, 100.5, 1024, "400"]) {
        assert.equal(lightPercent(600, bad, 800), null);
    }
    assert.equal(lightPercent(600, 800, 800), null);
});

test("original light mode uses different entry and exit thresholds", () => {
    assert.equal(lightMode(27, null), "evening");
    assert.equal(lightMode(31, "evening"), "evening");
    assert.equal(lightMode(34, "evening"), "morning");
    assert.equal(lightMode(28, "morning"), "morning");
    assert.equal(lightMode(null, "evening"), null);
});
