/* Test the assembled home UI using an in-browser camera and detector fixture. */
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {createInterface} = require("node:readline");
const {createHash} = require("node:crypto");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const [output] = process.argv.slice(2);
const viewports = [{width: 1280, height: 800}, {width: 390, height: 700}];
const cameraFps = 24;
const detectorPath = "/static/hand/detector.mjs";
const pythonFixture = [
    "from werkzeug.serving import WSGIRequestHandler, make_server",
    "from pocket_pi.web.application import create_app",
    "class Quiet(WSGIRequestHandler):",
    "    def log_request(self, *args, **kwargs): pass",
    "app = create_app(dict(DEVICE_MODE='none', STUDY_API_KEY=None, POCKET_PROFILE=None, POCKET_SETTINGS=None))",
    "server = make_server('127.0.0.1', 0, app, threaded=True, request_handler=Quiet)",
    "print(server.server_port, flush=True)",
    "server.serve_forever()",
].join("\n");
const syntheticDetector = [
    "export async function createHandDetector() {",
    "    const fixture = window.handGestureFixture;",
    "    fixture.detectors++;",
    "    return {",
    "        detect(video, time) {",
    "            if (!(video.srcObject instanceof MediaStream) || !video.srcObject.active || !Number.isFinite(time)) fixture.invalidVideo++;",
    "            fixture.detects++;",
    "            const sample = fixture.sample, observed = performance.now();",
    "            if (sample.lastAt === null || observed - sample.lastAt > sample.maxGapMs) {",
    "                sample.firstAt = observed;",
    "                sample.count = 0;",
    "            }",
    "            sample.lastAt = observed;",
    "            sample.count++;",
    "            return sample.landmarks;",
    "        },",
    "        close() { fixture.detectorCloses++; },",
    "    };",
    "}",
].join("\n");

async function installCamera(page) {
    await page.addInitScript(fps => {
        if (window.top !== window) return;
        const fixture = window.handGestureFixture = {
            cameras: 0, tracks: [], stops: 0, videoOnly: true,
            detectors: 0, detectorCloses: 0, detects: 0, invalidVideo: 0,
            sample: {landmarks: null, firstAt: null, lastAt: null, count: 0, maxGapMs: Infinity},
            requestedFrames: 0,
        };
        Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
            configurable: true,
            value: async constraints => {
                fixture.cameras++;
                fixture.videoOnly &&= Boolean(constraints.video) && !constraints.audio;
                const canvas = document.createElement("canvas");
                canvas.width = 640;
                canvas.height = 480;
                const paint = canvas.getContext("2d");
                const stream = canvas.captureStream(0);
                const [track] = stream.getVideoTracks();
                let frame = 0;
                function draw() {
                    paint.fillStyle = "#183531";
                    paint.fillRect(0, 0, canvas.width, canvas.height);
                    paint.fillStyle = "#c8ecdb";
                    for (const point of fixture.sample.landmarks ?? []) {
                        paint.beginPath();
                        paint.arc(point.x * canvas.width, point.y * canvas.height, 4, 0, 2 * Math.PI);
                        paint.fill();
                    }
                    // Stable landmarks still need visibly distinct video frames.
                    frame = (frame + 1) & 255;
                    for (let bit = 0; bit < 8; bit++) {
                        paint.fillStyle = (frame & (1 << bit)) ? "#fff" : "#000";
                        paint.fillRect(bit * 4, 0, 4, 4);
                    }
                    track.requestFrame();
                    fixture.requestedFrames++;
                }
                draw();
                const timer = setInterval(draw, 1000 / fps);
                const stop = track.stop.bind(track);
                track.stop = () => {
                    if (track.readyState === "live") fixture.stops++;
                    clearInterval(timer);
                    stop();
                };
                fixture.tracks.push(track);
                return stream;
            },
        });
    }, cameraFps);
}

async function installRoutes(page, origin) {
    const network = {external: [], studyOrChatPosts: [], otherPosts: [], pageErrors: [], detectorLoads: 0};
    page.on("pageerror", error => network.pageErrors.push(error.message));
    await page.route("**/*", route => {
        const request = route.request();
        const target = new URL(request.url());
        if (target.origin !== origin) {
            if (["blob:", "data:"].includes(target.protocol)) return route.continue();
            network.external.push(target.origin);
            return route.abort();
        }
        if (target.pathname === detectorPath && request.method() === "GET") {
            network.detectorLoads++;
            return route.fulfill({contentType: "text/javascript", body: syntheticDetector});
        }
        if (target.pathname === "/api/study/status") return route.fulfill({json: {
            ready: true, models: ["gpt-6.2-sol"], ocr: false, camera_auto: true, camera: "ready",
        }});
        if (request.method() === "POST") {
            if (/^\/api\/(study|companion)\//.test(target.pathname)) {
                network.studyOrChatPosts.push(target.pathname);
                const {request_id, generation} = request.postDataJSON();
                if (target.pathname === "/api/companion/text") return route.fulfill({json: {request_id, generation, reply: "응."}});
                if (["/api/study/solve", "/api/study/follow-up"].includes(target.pathname)) {
                    const row = {request_id, problem_id: "hand-test"};
                    const body = [{}, {delta: "19"}, {done: true, answer: "19"}].map(fields => JSON.stringify({...row, ...fields})).join("\n") + "\n";
                    return route.fulfill({contentType: "application/x-ndjson", body});
                }
                return route.abort();
            }
            if (!["/api/state", "/api/characters/event"].includes(target.pathname)) {
                network.otherPosts.push(target.pathname);
                return route.abort();
            }
        }
        return route.continue();
    });
    return network;
}

async function shot(page, filename, captures) {
    if (!output) return;
    const data = await page.screenshot({path: path.join(output, filename)});
    captures.push({file: filename, viewport: page.viewportSize(), at: new Date().toISOString(),
        sha256: createHash("sha256").update(data).digest("hex")});
}

function landmarks({x, y}, pinched) {
    const offsets = [
        [0, .125], [-.035, .09], [-.075, .055], [-.060, .02], [0, 0],
        [.025, .055], [.016, .024], [.008, .008], [0, 0],
        [.06, .05], [.064, .012], [.066, -.022], [.068, -.047],
        [.090, .060], [.099, .022], [.105, -.004], [.110, -.025],
        [.115, .074], [.136, .052], [.149, .027], [.159, .014],
    ];
    offsets[4] = pinched ? [-.004, 0] : [-.050, .025];
    offsets[8] = pinched ? [.004, 0] : [.050, -.025];
    return offsets.map(([dx, dy]) => ({x: 1 - x + dx, y: y + dy, z: 0}));
}

function fistLandmarks(point) {
    const hand = landmarks(point, true);
    for (const tip of [8, 12, 16, 20]) {
        const base = hand[tip - 3];
        hand[tip] = {...base, y: base.y + .020};
    }
    return hand;
}

async function feed(page, landmarks, {frames = 5, holdMs = 0, maxGapMs, label = "hand sample"} = {}) {
    const requestStart = await page.evaluate(({landmarks, maxGapMs}) => {
        const test = window.handGestureFixture;
        test.sample = {landmarks, firstAt: null, lastAt: null, count: 0, maxGapMs: maxGapMs ?? Infinity};
        return test.requestedFrames;
    }, {landmarks, maxGapMs});
    try {
        const observed = await page.waitForFunction(({frames, holdMs}) => {
            const {count, firstAt, lastAt} = window.handGestureFixture.sample;
            const elapsedMs = lastAt - firstAt;
            return count >= frames && elapsedMs >= holdMs ? {count, elapsedMs} : null;
        }, {frames, holdMs});
        try { return await observed.jsonValue(); }
        finally { await observed.dispose(); }
    } catch (error) {
        const diagnostic = await page.evaluate(start => {
            const {sample, requestedFrames} = window.handGestureFixture;
            const video = document.getElementById("hand-camera");
            return {
                requestedFrames: requestedFrames - start,
                detected: sample.count,
                observedMs: sample.lastAt - sample.firstAt,
                videoReady: video.readyState,
                track: video.srcObject?.getVideoTracks()[0]?.readyState ?? null,
                status: document.getElementById("hand-status").textContent,
            };
        }, requestStart);
        throw new Error(`${label} missed ${frames} detected frames / ${holdMs} ms: ${JSON.stringify(diagnostic)}`, {cause: error});
    }
}

async function cameraState(page) {
    return page.evaluate(() => {
        const {cameras, tracks, stops, videoOnly, detectors, detectorCloses, detects, invalidVideo} = window.handGestureFixture;
        return {cameras, tracks: tracks.map(track => track.readyState), stops, videoOnly,
            detectors, detectorCloses, detects, invalidVideo};
    });
}

async function targetPoints(page) {
    const candidate = await page.waitForFunction(() => {
        const frame = document.querySelector("#character-stage .pocket-render-layer iframe");
        const canvas = frame?.contentDocument?.getElementById("reference-art");
        if (!canvas || frame.parentElement.dataset.stageStatus !== "ready") return null;
        const rendered = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data;
        const frameBox = frame.getBoundingClientRect(), canvasBox = canvas.getBoundingClientRect();
        const scale = Math.min(canvasBox.width / canvas.width, canvasBox.height / canvas.height);
        const left = frameBox.x + canvasBox.x + (canvasBox.width - canvas.width * scale) / 2;
        const top = frameBox.y + canvasBox.y + (canvasBox.height - canvas.height * scale) / 2;
        const opaque = (x, y) => {
            if (x < 0 || y < 0 || x >= canvas.width || y >= canvas.height) return false;
            const index = (y * canvas.width + x) * 4;
            return rendered[index + 3] >= 240 && Math.max(rendered[index], rendered[index + 1], rendered[index + 2]) > 65;
        };
        let point = null;
        let nearest = Infinity;
        for (let y = 240; y < 900; y += 8) {
            for (let x = 220; x < 880; x += 8) {
                const distance = (x - 540) ** 2 + (y - 600) ** 2;
                if (distance >= nearest || !opaque(x, y)) continue;
                point = {x: (left + x * scale) / innerWidth, y: (top + y * scale) / innerHeight};
                nearest = distance;
            }
        }
        const off = [{x: .14, y: .26}, {x: .82, y: .18}, {x: .15, y: .67}].find(({x, y}) =>
            !opaque(Math.round((x * innerWidth - left) / scale), Math.round((y * innerHeight - top) / scale)));
        return point && off ? {point, off} : null;
    }, null, {timeout: 16000});
    return candidate.jsonValue();
}

async function checkHome(page, network, captures) {
    const viewport = page.viewportSize();
    const toggle = page.locator("#hand-toggle");
    const cursor = page.locator("#hand-cursor");
    const stageFrame = page.locator("#character-stage .pocket-render-layer iframe");
    const camera = page.locator("#hand-camera");
    const position = () => stageFrame.evaluate(frame => {
        const frameBox = frame.getBoundingClientRect();
        const canvas = frame.contentDocument.getElementById("reference-art");
        const box = canvas.getBoundingClientRect();
        return {x: frameBox.x + box.x, y: frameBox.y + box.y};
    });
    const distance = (first, second) => Math.hypot(first.x - second.x, first.y - second.y);
    const prefix = viewport.width + "x" + viewport.height + "-";
    const point = await targetPoints(page);
    const initial = await position();
    assert.equal(await toggle.getAttribute("aria-pressed"), "false");
    assert.equal((await cameraState(page)).cameras, 0);
    assert.equal(await camera.evaluate(video => video.srcObject), null);
    assert.equal(network.detectorLoads, 0);

    await toggle.click();
    assert.equal(await toggle.getAttribute("aria-pressed"), "true");
    await page.waitForFunction(() => window.handGestureFixture.detectors === 1);
    await feed(page, landmarks(point.off, false));
    await cursor.waitFor({state: "visible"});
    await feed(page, landmarks(point.off, true));
    assert.equal(await cursor.getAttribute("data-grabbed"), null);
    await feed(page, landmarks(point.point, true), {label: "held off-target pinch entering stage"});
    assert.equal(await cursor.getAttribute("data-grabbed"), null);
    assert.ok(distance(await position(), initial) < 3, "An off-target pinch and held movement must leave the character in place");

    await feed(page, landmarks(point.point, false));
    await feed(page, landmarks(point.point, true));
    await page.locator("#hand-cursor[data-grabbed]").waitFor();
    if (viewport.width > 500) await shot(page, prefix + "grab.png", captures);

    const destination = {x: Math.min(.78, point.point.x + .18), y: Math.max(.2, point.point.y - .13)};
    await feed(page, landmarks(destination, true));
    const moved = await position();
    assert.ok(moved.x - initial.x > 18, "The character follows a held pinch to the right");
    assert.ok(moved.y < initial.y - 12, "The character follows a held pinch upward");
    await shot(page, prefix + "move.png", captures);

    await feed(page, landmarks(destination, false));
    await page.locator("#hand-cursor:not([data-grabbed])").waitFor();
    await feed(page, landmarks({x: .28, y: .3}, false));
    assert.ok(distance(await position(), moved) < 3, "Opening the pinch releases the character at the drop location");
    if (viewport.width > 500) await shot(page, prefix + "release.png", captures);

    await toggle.click();
    assert.equal(await toggle.getAttribute("aria-pressed"), "false");
    await cursor.waitFor({state: "hidden"});
    await page.waitForFunction(() => {
        const fixture = window.handGestureFixture;
        return fixture.tracks.every(track => track.readyState === "ended") && fixture.detectorCloses === 1;
    });
    const stopped = await cameraState(page);
    assert.equal(await camera.evaluate(video => video.srcObject), null);
    assert.ok(distance(await position(), initial) < 3, "Disabling gestures returns the character to its original location");
    assert.equal(stopped.cameras, 1);
    assert.equal(stopped.stops, 1);
    assert.equal(stopped.videoOnly, true);
    assert.equal(stopped.invalidVideo, 0);
    await page.waitForTimeout(250); // Observe multiple intervals of the disabled detector.
    assert.equal((await cameraState(page)).detects, stopped.detects);

    await toggle.click();
    await page.waitForFunction(() => window.handGestureFixture.detectors === 2);
    await feed(page, null);
    const contactPoint = (await targetPoints(page)).point;
    await feed(page, landmarks(contactPoint, false), {frames: 1});
    const mood = value => page.waitForFunction(expected =>
        document.querySelector(".pocket-render-layer iframe").contentWindow.pocketPiReference.mood === expected, value);
    await mood("affectionate");
    await feed(page, null, {frames: 2});
    await page.waitForTimeout(1250);
    const {fistHoldMs, fistGapMs} = await page.evaluate(async () =>
        (await import("/static/hand/config.mjs")).handConfig);
    // The detector's timestamps are just before the product consumes the pose.
    const fist = await feed(page, fistLandmarks(contactPoint), {
        frames: 4, holdMs: fistHoldMs + Math.ceil(1000 / cameraFps), maxGapMs: fistGapMs, label: "held fist",
    });
    assert.equal(await cursor.getAttribute("data-grabbed"), null);
    await feed(page, landmarks(contactPoint, false), {frames: 1, label: "opened palm"});
    await mood("surprised");
    async function handClick(selector) {
        const button = page.locator(selector);
        // Reach off-screen controls through the same dwell-to-scroll path as a hand.
        for (let i = 0; i < 12; i++) {
            const edge = await button.evaluate(el => {
                const scroll = el.closest(".tools-scroll,.hand-picker-list");
                if (!scroll) return null;
                const bounds = scroll.getBoundingClientRect(), r = el.getBoundingClientRect();
                const middle = (r.top + r.bottom) / 2;
                const above = middle < bounds.top + 26 && scroll.scrollTop > 0;
                const below = middle > bounds.bottom - 26 && scroll.scrollTop + scroll.clientHeight < scroll.scrollHeight - 1;
                if (!above && !below) return null;
                return {x: (bounds.left + bounds.width / 2) / innerWidth,
                    y: (above ? bounds.top + 5 : bounds.bottom - 5) / innerHeight};
            });
            if (!edge) break;
            await feed(page, landmarks(edge, false), {frames: 6, holdMs: 400, label: "menu edge dwell"});
        }
        const point = await button.evaluate(el => {
            const box = el.getBoundingClientRect(), desk = document.querySelector("#desk").getBoundingClientRect();
            return {x: (box.x + box.width / 2 - desk.x) / desk.width, y: (box.y + box.height / 2 - desk.y) / desk.height};
        });
        await feed(page, landmarks(point, false), {frames: 3, label: `hover ${selector}`});
        if (!await button.evaluate(el => el.hasAttribute("data-hand-target"))) {
            const diagnostic = await button.evaluate(el => {
                const r = el.getBoundingClientRect(), s = document.querySelector("#tools-scroll");
                const top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
                return {viewport: [innerWidth, innerHeight], box: r.toJSON(), top: top?.outerHTML.slice(0,180),
                    scroll: [s.scrollTop,s.clientHeight,s.scrollHeight], cursor: document.querySelector("#hand-cursor").style.cssText};
            });
            assert.fail(selector + " " + JSON.stringify(diagnostic));
        }
        await feed(page, landmarks(point, true), {frames: 4, label: `pinch ${selector}`});
    }
    await handClick("#animation-choice");
    assert.equal(await toggle.getAttribute("aria-pressed"), "true");
    await handClick("#character-choice");
    await handClick("[data-hand-option=hachiware]");
    await page.waitForFunction(() => document.querySelector("#character-choice").value === "hachiware");
    await handClick("#theme-choice");
    await handClick("[data-hand-option=garden]");
    await page.waitForFunction(() => document.querySelector("#theme-choice").value === "garden");
    await handClick("#open-tools");
    assert.equal(await page.locator("#desk").getAttribute("data-panel"), "tools");
    await handClick("#tools-list [data-tool=timer]");
    await page.locator("[data-focus-start]").waitFor({state: "visible"});
    await handClick("[data-focus-start]");
    assert.equal(await page.locator("[data-focus-start]").textContent(), "일시정지");
    await handClick("[data-focus-start]");
    await handClick("[data-countdown] summary");
    assert.equal(await page.locator("[data-countdown]").getAttribute("open"), null);
    await handClick("[data-countdown] summary");
    await handClick("[data-minutes]");
    await handClick(".hand-picker-list button:nth-of-type(2)");
    assert.equal(await page.locator("[data-minutes]").inputValue(), "6");
    await handClick(".hand-picker-list button:last-child");
    await handClick("#back-tools");
    await handClick("#tools-list [data-tool=calculator]");
    await handClick("#pocket-tool-expression");
    assert.ok(await page.locator("#pocket-tool-expression").evaluate(el => el === document.activeElement));
    await page.keyboard.type("12+7");
    await handClick("[data-calculator] button[type=submit]");
    assert.match(await page.locator("[data-answer]").textContent(), /19/);
    await handClick("#back-tools");
    await handClick("#tools-list [data-tool=study]");
    await page.locator("[data-study=camera]").waitFor();
    await handClick("[data-study=camera]");
    await page.waitForFunction(() => !document.querySelector("[data-study=snap]").disabled);
    const studyTrack = await page.locator("[data-study=video]").evaluateHandle(el => el.srcObject.getVideoTracks()[0]);
    assert.equal(await page.locator("[data-study=source]").inputValue(), "hand");
    await handClick("[data-study=snap]");
    await page.locator("[data-study=photo]").waitFor();
    await handClick("[data-study=remove]");
    await handClick("[data-study=camera]");
    await handClick("[data-study=problemText]");
    await page.keyboard.type("12+7");
    assert.deepEqual(network.studyOrChatPosts, []);
    await handClick("[data-study=solve]");
    await handClick("[data-study=followText]");
    await page.keyboard.type("why?");
    await handClick("[data-study=follow]");
    await handClick("#collapse-tools");
    assert.equal(await studyTrack.evaluate(track => track.readyState), "ended");
    await handClick("#open-chat");
    assert.equal(await page.locator("#desk").getAttribute("data-panel"), "chat");
    await handClick("#chat-input");
    assert.ok(await page.locator("#chat-input").evaluate(el => el === document.activeElement));
    await page.keyboard.type("hello");
    await handClick("#chat-send");
    await handClick("#collapse-chat");
    assert.equal(await toggle.getAttribute("aria-pressed"), "true");
    await toggle.click();
    await page.waitForFunction(() => window.handGestureFixture.detectorCloses === 2);
    const final = await cameraState(page);
    assert.equal(await camera.evaluate(video => video.srcObject), null);
    assert.equal(await toggle.getAttribute("aria-pressed"), "false");
    assert.deepEqual(final.tracks, ["ended", "ended"]);
    assert.equal(final.stops, 2);
    assert.equal(final.invalidVideo, 0);
    assert.equal(network.detectorLoads, 1);
    assert.deepEqual(network.studyOrChatPosts, ["/api/study/solve", "/api/study/follow-up", "/api/companion/text"]);
    assert.deepEqual(network.otherPosts, []);
    assert.deepEqual(network.external, []);
    assert.deepEqual(network.pageErrors, []);
    return {viewport, offTargetRejected: true, grabMoveRelease: true, petAndFistOpen: true, menuAndTimer: true,
        movedPx: {x: Math.round(moved.x - initial.x), y: Math.round(moved.y - initial.y)}, fist,
        camerasClosed: final.stops, detectorsClosed: final.detectorCloses,
        explicitMockSubmissions: network.studyOrChatPosts.length, externalRequests: 0, pageErrors: 0};
}

async function main() {
    if (output) await fs.mkdir(output, {recursive: true});
    const originals = process.env.POCKET_ORIGINALS_ROOT;
    assert.ok(originals, "Set POCKET_ORIGINALS_ROOT to the verified original character directory");
    const home = await fs.mkdtemp(path.join(os.tmpdir(), "pocket-hand-"));
    const server = spawn(process.env.PYTHON || "python3", ["-u", "-c", pythonFixture], {
        cwd: path.resolve(__dirname, ".."),
        env: {HOME: home, PATH: "/usr/bin:/bin", PYTHONDONTWRITEBYTECODE: "1", POCKET_ORIGINALS_ROOT: originals},
        stdio: ["ignore", "pipe", "inherit"],
    });
    const lines = createInterface({input: server.stdout});
    let browser;
    try {
        const port = await new Promise((resolve, reject) => {
            lines.once("line", resolve);
            server.once("error", reject);
            server.once("exit", code => reject(new Error("Local fixture exited (" + code + ")")));
        });
        assert.match(port, /^\d+$/);
        const origin = "http://127.0.0.1:" + port;
        browser = await chromium.launch();
        const report = {browser: browser.version(), cases: [], captures: []};
        for (const viewport of viewports) {
            const page = await browser.newPage({viewport, hasTouch: viewport.width < 500, serviceWorkers: "block"});
            page.setDefaultTimeout(9000);
            try {
                await installCamera(page);
                const network = await installRoutes(page, origin);
                await page.goto(origin);
                report.cases.push(await checkHome(page, network, report.captures));
            } finally {
                await page.close();
            }
        }
        if (output) await fs.writeFile(path.join(output, "browser-check.json"), JSON.stringify(report, null, 2) + "\n");
        console.log(JSON.stringify(report));
    } finally {
        await browser?.close();
        lines.close();
        server.kill();
        await fs.rm(home, {recursive: true, force: true});
    }
}

main().catch(error => {console.error(error); process.exitCode = 1;});
