// Run against a disposable loopback Pocket Pi with the original character assets.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const [origin, palmPath, pinchPath, output] = process.argv.slice(2);
assert.ok(origin && palmPath && pinchPath && output, "Expected origin, open-palm photo, OK hand photo, output directory");
assert.equal(new URL(origin).hostname, "127.0.0.1");

async function check(page) {
    const photos = await Promise.all([palmPath, pinchPath].map(file => fs.readFile(file, "base64")));
    await page.goto(origin);
    await page.locator("#theme-choice").selectOption("attic");
    await page.locator("#character-stage [data-stage-status=ready]").first().waitFor();
    await page.evaluate(async photos => {
        const [open, closed] = await Promise.all(photos.map(async data => {
            const image = new Image();
            image.src = "data:image/jpeg;base64," + data;
            await image.decode();
            return image;
        }));
        const fixture = window.handCameraTest = {open: true, x: .50, y: .53};
        navigator.mediaDevices.getUserMedia = async options => {
            fixture.videoOnly = Boolean(options.video && options.audio === false);
            const canvas = document.createElement("canvas");
            canvas.width = 640;
            canvas.height = 480;
            const ctx = canvas.getContext("2d");
            function paint() {
                const x = 640 * (1 - fixture.x), y = 480 * fixture.y;
                ctx.fillStyle = "#dadada";
                ctx.fillRect(0, 0, 640, 480);
                // Align the wrist and knuckles in the two source photos so video tracking stays continuous.
                if (fixture.open) {
                    ctx.save();
                    ctx.translate(x - 63 + .483 * 196, y + 54 - .855 * 164);
                    ctx.scale(-1, 1);
                    ctx.drawImage(open, 0, 0, 196, 164);
                    ctx.restore();
                } else {
                    ctx.drawImage(closed, x - .47 * 560, y - .328 * 420, 560, 420);
                }
            }
            paint();
            fixture.timer = setInterval(paint, 85);
            const stream = canvas.captureStream(12);
            fixture.track = stream.getVideoTracks()[0];
            return stream;
        };
    }, photos);

    const pose = () => page.evaluate(() => {
        const frame = document.querySelector("#character-stage .pocket-render-layer iframe");
        const rect = frame.contentDocument.getElementById("reference-art").getBoundingClientRect();
        return {x: rect.x, y: rect.y};
    });
    const sample = (open, x, y) => page.evaluate(next => { Object.assign(window.handCameraTest, next); }, {open, x, y});
    const toggle = page.locator("#hand-toggle");
    const cursor = page.locator("#hand-cursor");
    const initial = await pose();
    await toggle.click();
    await cursor.waitFor({state: "visible", timeout: 20_000});
    assert.equal(await cursor.getAttribute("data-grabbed"), null);
    await sample(false, .50, .53);
    await page.locator("#hand-cursor[data-grabbed]").waitFor();
    for (let step = 1; step <= 6; step++) {
        const x = .50 + step * .017;
        await sample(false, x, .53 + step * .004);
        await page.waitForFunction(left => {
            const point = document.getElementById("hand-cursor");
            return point.hasAttribute("data-grabbed") && parseFloat(point.style.left) >= left;
        }, x * 100 - .65);
    }
    await sample(true, .60, .56);
    await page.waitForFunction(() => {
        const point = document.getElementById("hand-cursor");
        return !point.hidden && !point.hasAttribute("data-grabbed");
    });
    const released = await pose();
    assert.ok(released.x - initial.x > 50, "Pinching must move the character");
    await sample(true, .33, .54);
    await page.waitForFunction(() => {
        const point = document.getElementById("hand-cursor");
        return !point.hidden && parseFloat(point.style.left) < 42;
    });
    assert.deepEqual(await pose(), released, "An open hand must leave the character in place");
    await fs.mkdir(output, {recursive: true});
    await page.screenshot({path: path.join(output, "model-release.png")});
    await toggle.click();
    assert.equal(await page.evaluate(() => {
        clearInterval(window.handCameraTest.timer);
        return window.handCameraTest.videoOnly && window.handCameraTest.track.readyState === "ended";
    }), true);
    return {initial, released};
}

async function main() {
    const browser = await chromium.launch({args: ["--enable-unsafe-swiftshader"]});
    try {
        const page = await browser.newPage({viewport: {width: 1280, height: 800}});
        page.setDefaultTimeout(15_000);
        const unexpected = [], models = [];
        page.context().on("request", request => {
            const url = new URL(request.url());
            if (!["http:", "https:"].includes(url.protocol)) return;
            if (url.origin !== new URL(origin).origin ||
                (request.method() === "POST" && /^\/api\/(study|companion)\//.test(url.pathname))) unexpected.push(url.pathname);
            if (url.pathname.endsWith("hand_landmarker.task")) models.push(url.pathname);
        });
        const positions = await check(page);
        assert.deepEqual(unexpected, []);
        assert.ok(models.length > 0);
        const result = {browser: browser.version(), input: "two photos in a 640x480 canvas video stream",
            ...positions, modelRequests: models.length, unexpectedRequests: unexpected.length, cameraStopped: true};
        await fs.writeFile(path.join(output, "model-check.json"), JSON.stringify(result, null, 2) + "\n");
        console.log(result);
    } finally {
        await browser.close();
    }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
