import {strict as assert} from "node:assert";
import {test} from "node:test";
import {STEPS, evaluate, progress} from "../pocket_pi/web/static/selftest/steps.mjs";

const step = id => STEPS.find(item => item.id === id);
const ready = {state: "ready", reason: ""};
const base = (extra = {}) => ({
    hardware: {adc: ready, keypad: ready, dht11: ready, joystick_button: ready, question_button: ready,
        buzzer: ready, led: ready, oled: {state: "disabled", reason: ""}},
    seen: {keys: [], buttons: [], light: null, axes: {}}, light_raw: 500, joystick: {raw_x: 512, raw_y: 512},
    climate: {fresh: false, age_ms: null}, ...extra,
});

test("devices missing from the profile are DISABLED, not failures", () => {
    assert.deepEqual(evaluate(step("oled"), base()), {status: "DISABLED", detail: "프로필에 없음"});
    const noLdr = base({light_raw: null});
    assert.equal(evaluate(step("ldr"), noLdr).status, "DISABLED");
});

test("LDR passes on a 300 raw swing", () => {
    assert.equal(evaluate(step("ldr"), base({seen: {light: {min: 400, max: 650, delta: 250}}})), null);
    assert.equal(evaluate(step("ldr"), base({seen: {light: {min: 300, max: 650, delta: 350}}})).status, "PASS");
});

test("keypad needs all 16 keys and joystick needs both ends of each wired axis", () => {
    assert.equal(evaluate(step("keypad"), base({seen: {keys: [...Array(15).keys()]}})), null);
    assert.equal(evaluate(step("keypad"), base({seen: {keys: [...Array(16).keys()]}})).status, "PASS");
    const half = base({seen: {axes: {x: {min: 0, max: 1023}, y: {min: 400, max: 1023}}}});
    assert.equal(evaluate(step("joystick"), half), null);
    assert.match(progress(step("joystick"), half), /y: 400–1023/);
    const yOnly = base({joystick: {raw_x: null, raw_y: 512}, seen: {axes: {y: {min: 2, max: 1020}}}});
    assert.equal(evaluate(step("joystick"), yOnly).status, "PASS");
});

test("buttons and DHT11 freshness", () => {
    assert.equal(evaluate(step("question_button"), base({seen: {buttons: ["joystick_button"]}})), null);
    assert.equal(evaluate(step("joystick_button"), base({seen: {buttons: ["joystick_button"]}})).status, "PASS");
    const climate = {fresh: true, age_ms: 3000, data: {temperature_c: 22, humidity_percent: 40}};
    assert.match(evaluate(step("dht11"), base({climate})).detail, /22°C 40%/);
});
