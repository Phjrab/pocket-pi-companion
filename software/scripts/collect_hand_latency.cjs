#!/usr/bin/env node
/*
 * Collect hand-tracking latency from the home page's ?handdebug=1 telemetry.
 *
 * Synthetic input (Mac or Pi): a hand photo moves inside a 640x480 canvas
 * stream that honours the frame rate the app requests, like
 * tests/web_hand_model_browser.cjs. The real worker, MediaPipe WASM and model run.
 *   node scripts/collect_hand_latency.cjs http://127.0.0.1:8802 out.json --photo open-palm.png
 *
 * Real camera (Pi + C920): omit --photo and pass --real-camera.
 *   node scripts/collect_hand_latency.cjs http://127.0.0.1:8802 out.json --real-camera \
 *     --executable /usr/bin/chromium
 *
 * Options: --seconds 30, --label text, --query "handwidth=320" (extra URL query).
 * PLAYWRIGHT_MODULE overrides the playwright package path.
 */
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

function parse(argv) {
    const [origin, output, ...rest] = argv;
    const options = {origin, output, seconds: 30, photo: null, realCamera: false, executable: null, label: "", query: ""};
    for (let i = 0; i < rest.length; i++) {
        const flag = rest[i];
        if (flag === "--real-camera") options.realCamera = true;
        else if (flag === "--seconds") options.seconds = Number(rest[++i]);
        else if (flag === "--photo") options.photo = rest[++i];
        else if (flag === "--executable") options.executable = rest[++i];
        else if (flag === "--label") options.label = rest[++i];
        else if (flag === "--query") options.query = rest[++i];
        else throw new Error(`Unknown option ${flag}`);
    }
    assert.ok(origin && output, "Expected origin and output JSON path");
    assert.ok(["127.0.0.1", "localhost"].includes(new URL(origin).hostname), "Use the loopback app");
    assert.ok(options.realCamera || options.photo, "Pass --photo for synthetic input or --real-camera");
    assert.ok(options.seconds > 0);
    return options;
}

async function installSyntheticCamera(page, photo) {
    const data = (await fs.readFile(photo)).toString("base64");
    await page.addInitScript(source => {
        const fixture = window.handLatencyFixture = {requested: null};
        navigator.mediaDevices.getUserMedia = async options => {
            const image = new Image();
            image.src = source;
            await image.decode();
            const rate = options?.video?.frameRate;
            const fps = Math.min(30, rate?.max ?? rate?.ideal ?? 30);
            fixture.requested = fps;
            const canvas = document.createElement("canvas");
            canvas.width = 640;
            canvas.height = 480;
            const ctx = canvas.getContext("2d");
            const started = performance.now();
            function paint() {
                // Slow horizontal sweep keeps VIDEO-mode tracking continuous.
                const t = (performance.now() - started) / 1000;
                const x = 320 + 90 * Math.sin(t * 1.3), y = 250;
                ctx.fillStyle = "#dadada";
                ctx.fillRect(0, 0, 640, 480);
                ctx.save();
                ctx.translate(x, y);
                ctx.scale(-1, 1);
                ctx.drawImage(image, -130, -150, 260, 300);
                ctx.restore();
            }
            paint();
            fixture.timer = setInterval(paint, 1000 / fps);
            return canvas.captureStream(fps);
        };
    }, `data:image/${path.extname(photo).slice(1) === "png" ? "png" : "jpeg"};base64,${data}`);
}

async function main() {
    const options = parse(process.argv.slice(2));
    const args = ["--enable-unsafe-swiftshader"];
    if (options.realCamera) args.push("--use-fake-ui-for-media-stream");
    const browser = await chromium.launch({args, ...(options.executable ? {executablePath: options.executable} : {})});
    try {
        const context = await browser.newContext({viewport: {width: 1280, height: 800}});
        if (options.realCamera) await context.grantPermissions(["camera"], {origin: new URL(options.origin).origin});
        const page = await context.newPage();
        page.setDefaultTimeout(30_000);
        const errors = [];
        page.on("pageerror", error => errors.push(String(error)));
        if (!options.realCamera) await installSyntheticCamera(page, options.photo);
        const url = new URL(options.origin);
        url.search = new URLSearchParams(`handdebug=1${options.query ? "&" + options.query : ""}`).toString();
        await page.goto(url.href);
        await page.locator("#character-stage [data-stage-status=ready]").first().waitFor();
        await page.locator("#hand-toggle").click();
        await page.waitForFunction(() => (window.__handStats?.samples ?? 0) > 0, null, {timeout: 60_000});
        // Discard warm-up (model compile, first frames), then measure a full window.
        await page.waitForTimeout(3_000);
        await page.evaluate(() => window.__handStatsReset?.());
        const series = [];
        for (let elapsed = 0; elapsed < options.seconds; elapsed += 5) {
            await page.waitForTimeout(Math.min(5, options.seconds - elapsed) * 1000);
            series.push(await page.evaluate(() => window.__handStats));
        }
        const final = series.at(-1);
        await page.locator("#hand-toggle").click();
        const result = {
            label: options.label, browser: browser.version(), input: options.realCamera ? "real camera" :
                `synthetic ${path.basename(options.photo)} in 640x480 canvas stream`,
            requestedFps: options.realCamera ? null : await page.evaluate(() => window.handLatencyFixture.requested),
            seconds: options.seconds, query: options.query, final, series, pageErrors: errors,
        };
        await fs.mkdir(path.dirname(path.resolve(options.output)), {recursive: true});
        await fs.writeFile(options.output, JSON.stringify(result, null, 2) + "\n");
        const ms = s => `p50 ${s.p50} / p95 ${s.p95} ms`;
        console.log(`${options.label || "run"}: total ${ms(final.total)}, gap ${ms(final.gap)}, infer ${ms(final.infer)}, ${final.hz} Hz, ` +
            `hand ${final.handRate}, cursor ${final.drawHz} Hz, ` +
            `delegate ${final.delegate ?? "?"}, n=${final.samples}`);
        assert.deepEqual(errors, []);
    } finally {
        await browser.close();
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
