import {strict as assert} from "node:assert";
import {test} from "node:test";
import {ambientReadings, mountAmbient} from "../pocket_pi/web/static/ui/ambient.mjs";

const sample = (type, fields) => ({state: "ready", source: "hardware", type, age_ms: 0, ...fields});
const live = (band, lightAge = 0, climateAge = 0) => ({mode: "live", readings: {
    light_relative: sample("light_relative", {light_band: band, calibrated_percent: 29, age_ms: lightAge, data: {percent: 99}}),
    climate: sample("climate", {age_ms: climateAge, data: {temperature_c: 23.4, humidity_percent: 52}}),
}});

test("only live, ready, fresh hardware samples supply home measurements", () => {
    const now = 1000;
    const project = status => ambientReadings(status, now, 100);
    assert.deepEqual(project(live("dark")), {
        light: {level: "dark", expires: 2900}, climate: {temperature: 23.4, humidity: 52, expires: 12900},
    });
    for (const mode of ["fake", "replay", "none"]) {
        assert.deepEqual(project({...live("dark"), mode}), {light: null, climate: null});
    }
    assert.deepEqual(project({...live("dark"), error: "service stopped"}), {light: null, climate: null});
    const uncalibrated = live("dark");
    delete uncalibrated.readings.light_relative.calibrated_percent;
    uncalibrated.readings.climate.source = "replay";
    assert.deepEqual(project(uncalibrated), {light: null, climate: null});
    const stale = live("dark", 1500, 1500);
    stale.readings.light_relative.state = "stale";
    stale.readings.climate.state = "unavailable";
    assert.deepEqual(project(stale), {light: null, climate: null});
    assert.equal(project(live("dark", 1900)).light, null);
    assert.equal(project(live("dark", 0, 11900)).climate, null);
    const invalid = live("normal");
    invalid.readings.light_relative.calibrated_percent = 101;
    invalid.readings.climate.data.humidity_percent = 101;
    assert.deepEqual(project(invalid), {light: null, climate: null});
});

test("brightness displays the server band and waits if it is absent", () => {
    for (const band of ["dark", "normal", "bright"]) {
        assert.equal(ambientReadings(live(band), 0, 0).light.level, band);
    }
    for (const band of [null, undefined, "day"]) {
        assert.equal(ambientReadings(live(band), 0, 0).light, null);
    }
});

test("home and renderer fall back independently when hardware samples expire", () => {
    const fields = {light: {}, temperature: {}, humidity: {}};
    const dataset = {};
    const events = [];
    let now = 0, alarm;
    const host = {
        performance: {now: () => now},
        setTimeout(fn, delay) { alarm = {fn, at: now + delay}; return alarm; },
        clearTimeout(timer) { if (alarm === timer) alarm = undefined; },
        CustomEvent: class { constructor(type, {detail}) { Object.assign(this, {type, detail}); } },
        dispatchEvent(event) { events.push({...event, initial: dataset.ambient}); },
    };
    const ambient = mountAmbient({
        ownerDocument: {defaultView: host, documentElement: {dataset}},
        querySelector: (selector) => fields[selector.slice("[data-environment-".length, -1)],
    });
    const advance = (milliseconds) => {
        now += milliseconds;
        if (alarm?.at <= now) alarm.fn();
    };
    const texts = () => Object.values(fields).map(field => field.textContent);
    ambient.update(live("dark", 1900, 11700));
    assert.deepEqual(texts(), ["어두움", "23.4 °C", "52%"]);
    assert.equal(dataset.ambient, "dark");
    ambient.update(live("dark", 1900, 11700));
    assert.equal(events.length, 1);
    advance(100);
    assert.deepEqual(texts(), ["—", "23.4 °C", "52%"]);
    assert.equal(dataset.ambient, undefined);
    advance(200);
    assert.deepEqual(texts(), ["—", "—", "—"]);
    ambient.update(live("bright"));
    ambient.update(null);
    assert.deepEqual(texts(), ["—", "—", "—"]);
    assert.deepEqual(events, [
        {type: "pocket-pi:ambient", detail: {level: "dark"}, initial: "dark"},
        {type: "pocket-pi:ambient", detail: {level: null}, initial: undefined},
        {type: "pocket-pi:ambient", detail: {level: "bright"}, initial: "bright"},
        {type: "pocket-pi:ambient", detail: {level: null}, initial: undefined},
    ]);
});
