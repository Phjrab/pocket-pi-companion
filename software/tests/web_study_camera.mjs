import {strict as assert} from "node:assert";
import {test} from "node:test";
import {setImmediate as settle} from "node:timers/promises";
import {createStudyCamera} from "../pocket_pi/web/static/study/camera.mjs";

test("Pi preview schedules from request start, backs off and discards late frames", async t => {
    let now = 0, pending, timer;
    const changes = [];
    const image = {removeAttribute() { delete this.src; }};
    t.mock.method(performance, "now", () => now);
    t.mock.method(globalThis, "setTimeout", (callback, delay) => {
        assert.equal(timer, undefined);
        timer = {callback, delay};
        return timer;
    });
    t.mock.method(globalThis, "fetch", () => new Promise(resolve => {
        assert.equal(pending, undefined, "only one frame in flight");
        pending = resolve;
    }));
    globalThis.Image = class { async decode() { now += 5; } };
    t.after(() => { delete globalThis.Image; });
    const camera = createStudyCamera({
        image, video: {}, status: {}, current: () => true, post: async () => {},
        onChange: (...args) => changes.push(args),
    });
    async function respond(status, duration) {
        assert.equal(timer, undefined);
        now += duration;
        pending({status, ok: true, blob: async () => new Blob()});
        pending = undefined;
        await settle();
    }
    function tick(delay) {
        assert.equal(timer.delay, delay);
        const {callback} = timer;
        timer = undefined;
        now += delay;
        void callback();
    }

    await camera.start("server", {generation: 1}, "test");
    await respond(200, 15);
    tick(30); // 50 ms minus fetch and decode
    await respond(200, 70);
    tick(0);
    assert.deepEqual(changes, [[true, false], [true, true]]);
    await respond(503, 20);
    assert.equal(image.hidden, true);
    tick(480);
    await respond(200, 10);
    assert.deepEqual(changes.slice(2), [[true, false], [true, true]]);
    tick(35);
    camera.stop();
    await respond(200, 10);
    assert.equal(image.src, undefined);
    assert.equal(timer, undefined);
});
