// Use a disposable loopback app, or pass a loopback origin and output directory.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const {withHandServer} = require("./fixtures/hand_server.cjs");
const args = process.argv.slice(2);
assert.ok([1, 2, 4].includes(args.length),
    "Pass OUTPUT_DIR, LOOPBACK_ORIGIN OUTPUT_DIR, or legacy LOOPBACK_ORIGIN PALM PINCH OUTPUT_DIR");
const output = args.at(-1);
const legacy = args.length === 4;
const original = legacy || process.env.POCKET_HAND_TEST_ORIGINAL === "1";
const photos = legacy ? args.slice(1, 3) : ["hand-palm.jpg", "hand-pinch.jpg"]
    .map(file => path.join(__dirname, "fixtures", file));

async function check(page, origin) {
    const images = await Promise.all(photos.map(async file => {
        const mime = path.extname(file).toLowerCase() === ".png" ? "image/png" : "image/jpeg";
        return `data:${mime};base64,${await fs.readFile(file, "base64")}`;
    }));
    await page.goto(origin, {waitUntil: "domcontentloaded"});
    const selected = original ? "chiikawa" : "robot";
    const choice = page.locator("#character-choice");
    if (await choice.inputValue() !== selected) await choice.selectOption(selected);
    await page.locator("#theme-choice").selectOption(original ? "attic" : "neutral");
    const frame = page.frameLocator(`#character-stage iframe[data-character="${selected}"]`);
    const actor = frame.locator(original ? "#reference-art" : "#companion");
    const layer = original ? ".pocket-render-layer" : ".desk-render-layer";
    await page.locator(`#character-stage :is(${layer}, ${layer} *)[data-stage-status=ready]`).first().waitFor();
    await actor.waitFor();
    let target = {x: .50, y: .53};
    if (!original) {
        // Frame metadata can be ready before the first character paint.
        const start = await page.waitForFunction(() => {
            const frame = document.querySelector('#character-stage iframe[data-character="robot"]');
            const placement = frame?.contentWindow?.pocketPiExhibitPlacement;
            if (!placement) return null;
            const stage = frame.closest(".pocket-shared-stage").getBoundingClientRect();
            const box = frame.getBoundingClientRect();
            if (!stage.width || !stage.height) return null;
            // Pick a point well inside the rendered actor, allowing for small model jitter.
            for (const x of [.5, .47, .53, .44, .56]) {
                for (const y of [.59, .62, .56, .65, .53, .68, .50, .71, .47]) {
                    const px = stage.left + x * stage.width - box.left;
                    const py = stage.top + y * stage.height - box.top;
                    if ([[0, 0], [-10, 0], [10, 0], [0, -10], [0, 10]].every(([dx, dy]) =>
                        placement.hit("robot", px + dx, py + dy))) return {x, y};
                }
            }
            return null;
        }, undefined, {polling: 100});
        target = await start.jsonValue();
        await start.dispose();
    }
    await page.evaluate(async ({photos, target, legacy}) => {
        const [open, closed] = await Promise.all(photos.map(async data => {
            const image = new Image();
            image.src = data;
            await image.decode();
            return image;
        }));
        const fixture = window.handCameraTest = {open: true, ...target};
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
                // Keep the modeled wrist at the same position during the photo swap.
                // The closed photo's thumb/index midpoint is at (159, 135).
                if (legacy && fixture.open) {
                    ctx.save();
                    ctx.translate(x - 63 + .483 * 196, y + 54 - .855 * 164);
                    ctx.scale(-1, 1);
                    ctx.drawImage(open, 0, 0, 196, 164);
                    ctx.restore();
                } else if (legacy) ctx.drawImage(closed, x - .47 * 560, y - .328 * 420, 560, 420);
                else if (fixture.open) ctx.drawImage(open, x - 189, y - 139);
                else ctx.drawImage(closed, x - 159, y - 135);
            }
            paint();
            const stream = canvas.captureStream(0);
            fixture.track = stream.getVideoTracks()[0];
            function tick() {
                paint();
                fixture.track.requestFrame();
            }
            fixture.timer = setInterval(tick, 65);
            tick();
            return stream;
        };
    }, {photos: images, target, legacy});

    const pose = () => actor.evaluate(node => {
        const rect = node.getBoundingClientRect();
        return {x: rect.x, y: rect.y};
    });
    const sample = (open, x, y) => page.evaluate(next => { Object.assign(window.handCameraTest, next); }, {open, x, y});
    const toggle = page.locator("#hand-toggle");
    const cursor = page.locator("#hand-cursor");
    const cursorX = () => cursor.evaluate(node => parseFloat(node.style.left));
    const initial = await pose();
    await toggle.click();
    await cursor.waitFor({state: "visible", timeout: 20_000});
    assert.equal(await cursor.getAttribute("data-grabbed"), null);
    await sample(false, target.x, target.y);
    await page.locator("#hand-cursor[data-grabbed]").waitFor();
    const grabbed = await pose();
    const grabbedX = await cursorX();
    for (let step = 1; step <= 6; step++) {
        const travel = step * .017;
        await sample(false, target.x + travel, target.y + step * .004);
        // Landmark estimates and smoothing vary by browser. Measure the drag
        // against the cursor that actually acquired this grab.
        const expectedX = grabbedX + travel * 100 * .75;
        try {
            await page.waitForFunction(left => {
                const point = document.getElementById("hand-cursor");
                return point.hasAttribute("data-grabbed") && parseFloat(point.style.left) >= left;
            }, expectedX);
        } catch (error) {
            throw new Error(`Drag step ${step}: grabbed at ${grabbedX}%, reached ${await cursorX()}%, expected ${expectedX}%`, {cause: error});
        }
    }
    const dragged = await pose();
    const draggedX = await cursorX();
    assert.ok(dragged.x - grabbed.x > 50, "Holding a grab must move the character before release");
    await sample(true, target.x + .10, target.y + .024);
    await page.waitForFunction(() => {
        const point = document.getElementById("hand-cursor");
        return !point.hidden && !point.hasAttribute("data-grabbed");
    });
    const released = await pose();
    const releasedX = await cursorX();
    assert.ok(released.x - initial.x > 50, "Pinching must move the character");
    await sample(true, .33, target.y);
    await page.waitForFunction(left => {
        const point = document.getElementById("hand-cursor");
        return !point.hidden && !point.hasAttribute("data-grabbed") && parseFloat(point.style.left) < left;
    }, releasedX - 10);
    assert.deepEqual(await pose(), released, "An open hand must leave the character in place");
    const openX = await cursorX();
    await fs.mkdir(output, {recursive: true});
    await page.screenshot({path: path.join(output, "model-release.png")});
    await toggle.click();
    assert.equal(await page.evaluate(() => {
        clearInterval(window.handCameraTest.timer);
        return window.handCameraTest.videoOnly && window.handCameraTest.track.readyState === "ended";
    }), true);
    return {character: selected, target, initial, grabbed, dragged, released,
        cursorX: {grabbed: grabbedX, dragged: draggedX, released: releasedX, open: openX}};
}

async function run(origin) {
    const base = new URL(origin);
    assert.equal(base.hostname, "127.0.0.1");
    assert.equal(base.protocol, "http:");
    const browser = await chromium.launch({executablePath: process.env.CHROME_BIN, args: ["--enable-unsafe-swiftshader"]});
    try {
        const page = await browser.newPage({viewport: {width: 1280, height: 800}});
        page.setDefaultTimeout(15_000);
        const unexpected = [], loaded = new Set(), errors = [];
        page.on("pageerror", error => errors.push(error.message));
        await page.context().route("**/*", route => {
            const request = route.request();
            const url = new URL(request.url());
            if (url.origin === base.origin && (request.method() === "GET" || url.pathname === "/api/state")) {
                return route.continue();
            }
            unexpected.push(url.pathname);
            return route.abort();
        });
        page.context().on("response", response => {
            const url = new URL(response.url());
            if (response.ok() && url.pathname.startsWith("/static/hand/")) loaded.add(url.pathname);
        });
        const positions = await check(page, base.origin);
        assert.deepEqual(unexpected, []);
        assert.deepEqual(errors, []);
        assert.ok([...loaded].some(url => url.endsWith("/worker.js")), "The application model worker must load");
        assert.ok([...loaded].some(url => url.endsWith("/hand_landmarker.task")), "The MediaPipe model must load");
        assert.ok([...loaded].some(url => url.endsWith(".wasm")), "The actual MediaPipe WASM must load");
        const result = {browser: browser.version(), input: "two photos in a 640x480 canvas video stream",
            ...positions, modelResources: [...loaded].sort(), unexpectedRequests: unexpected.length, cameraStopped: true};
        await fs.writeFile(path.join(output, "model-check.json"), JSON.stringify(result, null, 2) + "\n");
        console.log(result);
    } finally {
        await browser.close();
    }
}
(args.length === 1 ? withHandServer(run) : run(args[0]))
    .catch(error => { console.error(error); process.exitCode = 1; });
