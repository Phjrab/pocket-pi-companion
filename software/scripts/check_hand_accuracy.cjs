#!/usr/bin/env node
/*
 * Compare hand landmarks at reduced worker frame widths with the unscaled
 * 640x480 frame, using the app's own detector, worker and model.
 *   node scripts/check_hand_accuracy.cjs http://127.0.0.1:8802 out.json photo1.jpg [photo2.jpg ...]
 * Options: --widths 0,480,320,256 (0 = unscaled reference, must come first).
 * Error is reported in 640x480 pixels over the 21 landmarks.
 */
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function main() {
    const argv = process.argv.slice(2);
    let widths = [0, 480, 320, 256];
    const at = argv.indexOf("--widths");
    if (at >= 0) widths = argv.splice(at, 2)[1].split(",").map(Number);
    const [origin, output, ...photos] = argv;
    assert.ok(origin && output && photos.length, "Expected origin, output JSON and at least one photo");
    assert.equal(widths[0], 0, "The unscaled reference must be first");
    const sources = await Promise.all(photos.map(async file =>
        `data:image/${file.endsWith(".png") ? "png" : "jpeg"};base64,${(await fs.readFile(file)).toString("base64")}`));
    const browser = await chromium.launch({args: ["--enable-unsafe-swiftshader"]});
    try {
        const page = await browser.newPage();
        page.setDefaultTimeout(120_000);
        await page.goto(origin);
        const result = await page.evaluate(async ({sources, widths}) => {
            const {createHandDetector} = await import("/static/hand/detector.mjs");
            const images = await Promise.all(sources.map(async src => {
                const image = new Image();
                image.src = src;
                await image.decode();
                return image;
            }));
            const canvas = document.createElement("canvas");
            canvas.width = 640;
            canvas.height = 480;
            const ctx = canvas.getContext("2d");
            const positions = [];
            for (const [i] of images.entries()) {
                for (const x of [200, 320, 440]) for (const y of [210, 270]) for (const size of [240, 300]) positions.push({i, x, y, size});
            }
            function paint({i, x, y, size}) {
                const image = images[i], h = size, w = size * image.width / image.height;
                ctx.fillStyle = "#dadada";
                ctx.fillRect(0, 0, 640, 480);
                ctx.drawImage(image, x - w / 2, y - h / 2, w, h);
            }
            const runs = {};
            for (const width of widths) {
                const detector = await createHandDetector({frameWidth: width});
                const landmarks = [], times = [];
                let time = 1;
                for (const position of positions) {
                    paint(position);
                    let last = null;
                    // Repeat the still frame so VIDEO-mode tracking settles as it would live.
                    for (let k = 0; k < 4; k++) {
                        const started = performance.now();
                        last = await detector.detect(canvas, time += 33);
                        times.push(performance.now() - started);
                    }
                    landmarks.push(last);
                }
                detector.close();
                runs[width] = {landmarks, times};
            }
            return {positions, runs};
        }, {sources, widths});
        const reference = result.runs[0].landmarks;
        const pct = (values, f) => {
            const sorted = [...values].sort((a, b) => a - b);
            return Math.round(sorted[Math.min(sorted.length - 1, Math.ceil(f * sorted.length) - 1)] * 10) / 10;
        };
        const rows = widths.map(width => {
            const run = result.runs[width], errors = [];
            let detected = 0, compared = 0;
            run.landmarks.forEach((points, index) => {
                if (points) detected++;
                if (!points || !reference[index]) return;
                compared++;
                for (const [k, p] of points.entries()) {
                    errors.push(Math.hypot((p.x - reference[index][k].x) * 640, (p.y - reference[index][k].y) * 480));
                }
            });
            return {width: width || "640 (unscaled)", detected: `${detected}/${run.landmarks.length}`, compared,
                errorPx: errors.length ? {mean: Math.round(errors.reduce((a, b) => a + b, 0) / errors.length * 10) / 10,
                    p95: pct(errors, .95), max: pct(errors, 1)} : null,
                detectMs: {p50: pct(run.times, .5), p95: pct(run.times, .95)}};
        });
        const report = {browser: browser.version(), photos: photos.map(p => path.basename(p)),
            positions: result.positions.length, rows};
        await fs.mkdir(path.dirname(path.resolve(output)), {recursive: true});
        await fs.writeFile(output, JSON.stringify(report, null, 2) + "\n");
        console.table(rows.map(r => ({width: r.width, detected: r.detected, meanPx: r.errorPx?.mean,
            p95Px: r.errorPx?.p95, maxPx: r.errorPx?.max, detectP50: r.detectMs.p50, detectP95: r.detectMs.p95})));
    } finally {
        await browser.close();
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
