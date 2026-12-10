/* Chromium regression evidence for the home environment and Study. */
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {createInterface} = require("node:readline");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const {createHash} = require("node:crypto");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const [output, only] = process.argv.slice(2);
const viewport = {width: 1280, height: 800};
const equation = "2x + 6 = 14";
const followText = "왜 양변에서 6을 빼나요?";
const answer = "양변에서 6을 빼면 $2x = 8$이에요. 따라서 $x = 4$예요.";
const followAnswer = "같은 수를 양변에서 빼면 등식이 유지돼요.";
const problemId = "synthetic-environment-study";
const base = "/api/study/";
const fixture = [
    "from werkzeug.serving import WSGIRequestHandler, make_server",
    "from pocket_pi.web.application import create_app",
    "class Quiet(WSGIRequestHandler):",
    "    def log_request(self, *args, **kwargs): pass",
    "app = create_app(dict(DEVICE_MODE='none', CAMERA_DEVICE=None, STUDY_API_KEY=None, STUDY_MODEL=None, POCKET_PROFILE=None, POCKET_SETTINGS=None))",
    "server = make_server('127.0.0.1', 0, app, threaded=True, request_handler=Quiet)",
    "print(server.server_port, flush=True)",
    "server.serve_forever()",
].join("\n");

async function shot(page, name, captures) {
    if (!output) return;
    const data = await page.screenshot({path: path.join(output, name), animations: "disabled", timeout: 20_000});
    captures.push({file: name, viewport: page.viewportSize(), at: new Date().toISOString(),
        sha256: createHash("sha256").update(data).digest("hex")});
}

function stream(route, body, answerText) {
    const scope = {request_id: body.request_id, problem_id: problemId};
    const rows = [scope, {...scope, delta: answerText}, {...scope, done: true, answer: answerText}];
    return route.fulfill({contentType: "application/x-ndjson", body: rows.map(row => JSON.stringify(row)).join("\n") + "\n"});
}

async function routes(page, origin) {
    const fixture = {reading: null, seq: 0, ocr: true, requests: [], blocked: [], errors: []};
    page.on("pageerror", error => fixture.errors.push(error.message));
    await page.route("**/*", async route => {
        const request = route.request();
        const target = new URL(request.url());
        if (target.origin !== origin) {
            if (["blob:", "data:"].includes(target.protocol)) return route.continue();
            fixture.blocked.push(target.origin);
            return route.abort();
        }
        if (target.pathname === "/api/devices/status" && fixture.reading) {
            const stock = await route.fetch({maxRedirects: 0, timeout: 5000});
            const original = await stock.json();
            const {light, climate, state, age = 45, source = "hardware"} = fixture.reading;
            const reading = {source, state, reason: state === "stale" ? "sample expired" : "",
                age_ms: age, sample_at: 90 - age / 1000, seq: fixture.seq, t_ms: 1000 + 50 * fixture.seq,
                session_id: "synthetic-live"};
            const raw = 400 + 2 * light;
            const lightBand = {8: "dark", 50: "normal", 92: "bright"}[light];
            const ready = {state: "ready", reason: ""};
            return route.fulfill({response: stock, json: {...original, mode: "live",
                hardware: {...original.hardware, adc: ready, dht11: ready},
                readings: {light_relative: {...reading, type: "light_relative", calibrated_percent: light, light_band: lightBand,
                    data: {raw, percent: Math.round(raw * 100 / 1023)}}, climate: {...reading, type: "climate", data: climate}},
                light_calibration: {dark: 400, bright: 600}, owns_input: false, events: []},
                headers: {"x-synthetic-reading": String(fixture.seq)}});
        }
        if (target.pathname === base + "status" && request.method() === "GET") {
            return route.fulfill({json: {ready: true, camera: "disabled", ocr: fixture.ocr}});
        }
        if (target.pathname.startsWith(base) && request.method() === "POST") {
            const action = target.pathname.slice(base.length);
            const body = request.postDataJSON();
            fixture.requests.push({action, body});
            if (action === "ocr") return route.fulfill({json: {text: equation}});
            if (action === "solve") return stream(route, body, answer);
            if (action === "follow-up") return stream(route, body, followAnswer);
        }
        if (request.method() !== "GET" && target.pathname !== "/api/state") {
            fixture.blocked.push(target.pathname);
            return route.abort();
        }
        return route.continue();
    });
    return fixture;
}

async function treeAppearance(page) {
    return page.locator(".desk-render-layer iframe").evaluate(async frame => {
        const canvas = frame.contentDocument.getElementById("winter");
        if (!canvas || canvas.hidden) return null;
        const styles = [frame, frame.contentDocument.getElementById("surface"), canvas].map(node => {
            const style = node.ownerDocument.defaultView.getComputedStyle(node);
            return [style.filter, style.opacity, style.backgroundImage, style.backgroundColor];
        });
        const pixels = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data;
        if (!pixels.some((value, index) => index % 4 === 3 && value > 0)) return null;
        let leaves = 0, green = 0, lamps = 0;
        for (let y = 102; y < 492; y++) {
            for (let x = 165; x < 525; x++) {
                const offset = (y * canvas.width + x) * 4;
                if (pixels[offset + 3] < 110) continue;
                const r = pixels[offset], g = pixels[offset + 1], b = pixels[offset + 2];
                if (g > r + 20 && g > b + 12) { leaves++; green += g; }
                if (r > 240 && g > 170 && r > b + 45) lamps++;
            }
        }
        const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", pixels));
        const digest = Array.from(hash, value => value.toString(16).padStart(2, "0")).join("");
        return {styles, digest, meanLeafGreen: leaves ? green / leaves : 0, warmLampPixels: lamps};
    });
}

async function waitForAppearance(page, match) {
    const deadline = Date.now() + 15_000;
    let appearance;
    do {
        appearance = await treeAppearance(page);
        if (appearance && match(appearance)) return appearance;
        await page.waitForTimeout(80);
    } while (Date.now() < deadline);
    throw new Error(`Tree appearance did not reflect the injected LDR state: ${JSON.stringify(appearance)}`);
}

async function environment(page, fixture, captures) {
    const animation = page.locator("#animation-choice");
    await page.waitForFunction(() => !document.querySelector("#animation-choice").disabled);
    if (await animation.getAttribute("aria-pressed") === "true") await animation.click();
    await page.locator("#theme-choice").selectOption("evergreen");
    await page.waitForFunction(() => document.querySelector(".pocket-shared-stage")?.dataset.scene === "evergreen" &&
        document.querySelector("#animation-choice").getAttribute("aria-pressed") === "false");
    await page.frameLocator(".desk-render-layer iframe").locator('#surface[data-scene="evergreen"]').waitFor({state: "attached"});
    const fallback = await waitForAppearance(page, () => true);
    const climate = {temperature_c: 23.5, humidity_percent: 46};
    async function setLight(light, state, extra = {}) {
        fixture.reading = {light, climate, state, ...extra};
        const seq = ++fixture.seq;
        const response = await page.waitForResponse(response => response.headers()["x-synthetic-reading"] === String(seq));
        await response.finished();
    }
    const home = page.locator("#home-environment");
    const field = name => home.locator("[data-environment-" + name + "]");
    const ambient = async (level, label) => {
        await page.locator('html[data-ambient="' + level + '"]').waitFor({state: "attached"});
        assert.equal(await field("light").textContent(), label);
        await page.frameLocator(".desk-render-layer iframe").locator('#surface[data-tree-ambient="' + level + '"]').waitFor({state: "attached"});
    };
    await setLight(50, "ready");
    await home.waitFor();
    await ambient("normal", "보통");
    assert.equal(await field("temperature").textContent(), "23.5 °C");
    assert.equal(await field("humidity").textContent(), "46%");
    const differs = (value, other) => value.digest !== other.digest;
    const normal = await waitForAppearance(page, value => differs(value, fallback));
    await shot(page, "tree-normal-climate.png", captures);
    await setLight(8, "ready");
    await ambient("dark", "어두움");
    const dark = await waitForAppearance(page, value => differs(value, normal));
    await shot(page, "tree-dark.png", captures);
    await setLight(92, "ready");
    await ambient("bright", "밝음");
    const bright = await waitForAppearance(page, value => differs(value, normal) && differs(value, dark));
    assert.ok(dark.meanLeafGreen < normal.meanLeafGreen && normal.meanLeafGreen < bright.meanLeafGreen);
    assert.ok(bright.warmLampPixels < normal.warmLampPixels && normal.warmLampPixels < dark.warmLampPixels);
    await shot(page, "tree-bright.png", captures);
    await setLight(92, "stale", {age: 13000});
    await page.locator("html:not([data-ambient])").waitFor({state: "attached"});
    for (const name of ["light", "temperature", "humidity"]) {
        assert.equal(await field(name).textContent(), "—");
    }
    await page.frameLocator(".desk-render-layer iframe").locator('#surface:not([data-tree-ambient])').waitFor();
    // First paint and a later canvas redraw can rasterize glyph edges differently.
    // Require the original background style and palette, as well as pixels that
    // differ from the preceding sensor-driven frame.
    const restored = await waitForAppearance(page, value => differs(value, bright) &&
        Math.abs(value.meanLeafGreen - fallback.meanLeafGreen) <= 1 &&
        value.warmLampPixels === fallback.warmLampPixels);
    assert.deepEqual(restored.styles, fallback.styles);
    await shot(page, "tree-stale-fallback.png", captures);
    const contrast = [dark, normal, bright].map(({meanLeafGreen, warmLampPixels}) =>
        ({meanLeafGreen: Number(meanLeafGreen.toFixed(1)), warmLampPixels}));
    return {lightSamples: [8, 50, 92], staleFallback: true, climate, contrast,
        fallbackGreen: [fallback.meanLeafGreen, restored.meanLeafGreen].map(value => Number(value.toFixed(2))),
        fallbackLampPixels: [fallback.warmLampPixels, restored.warmLampPixels]};
}

async function study(page, fixture, captures, enableOCR = true) {
    fixture.ocr = enableOCR;
    const field = name => page.locator('[data-study="' + name + '"]');
    const requests = () => fixture.requests.map(({action}) => action);
    await page.locator('[data-dock-tool="study"]').click();
    await field("setup").getByText(/외부 API로 전송됩니다/).waitFor();
    const data = await page.evaluate(text => {
        const canvas = document.createElement("canvas");
        canvas.width = 640;
        canvas.height = 170;
        const context = canvas.getContext("2d");
        context.fillStyle = "white";
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.fillStyle = "#142117";
        context.font = "48px sans-serif";
        context.fillText(text, 32, 102);
        return canvas.toDataURL("image/png").split(",")[1];
    }, equation);
    await field("file").setInputFiles({name: "synthetic-equation.png", mimeType: "image/png", buffer: Buffer.from(data, "base64")});
    await field("photo").waitFor();
    assert.deepEqual(requests(), []);
    if (!enableOCR) {
        await page.getByText(/사진 그대로 풀이를 요청하세요/).waitFor();
        assert.equal(await field("ocr").isDisabled(), true);
        assert.equal(await field("solve").isEnabled(), true);
        await field("solve").scrollIntoViewIfNeeded();
        await shot(page, "study-without-ocr.png", captures);
        await field("solve").click();
        await field("followText").waitFor();
        assert.deepEqual(requests(), ["solve"]);
        assert.equal(fixture.requests[0].body.image.split(",", 1)[0], "data:image/png;base64");
        return {syntheticRequests: requests()};
    }
    assert.match(await field("ocr").textContent(), /사진.*글자.*\(선택\)/);
    await field("ocr").click();
    await page.waitForFunction(text => document.querySelector('[data-study="problemText"]').value.includes(text), equation);
    assert.deepEqual(requests(), ["ocr"]);
    assert.equal(fixture.requests[0].body.image.split(",", 1)[0], "data:image/png;base64");
    await field("problemText").scrollIntoViewIfNeeded();
    await shot(page, "study-ocr.png", captures);
    await field("solve").click();
    await field("followText").waitFor();
    await page.getByText("답변 아래에서 같은 문제에 추가 질문을 할 수 있어요.").waitFor();
    assert.match(await field("followText").getAttribute("placeholder"), /예:/);
    assert.deepEqual(requests(), ["ocr", "solve"]);
    assert.equal(fixture.requests[1].body.text, equation);
    await field("followText").fill(followText);
    assert.equal(fixture.requests.length, 2);
    await page.getByRole("button", {name: "추가 질문 보내기", exact: true}).click();
    await field("answers").getByText(followAnswer, {exact: true}).waitFor();
    assert.deepEqual(requests(), ["ocr", "solve", "follow-up"]);
    const follow = fixture.requests[2].body;
    assert.equal(follow.problem_id, problemId);
    assert.equal(follow.text, followText);
    assert.equal(follow.image, undefined);
    assert.equal(await field("followText").inputValue(), "");
    await field("followText").scrollIntoViewIfNeeded();
    await shot(page, "study-follow-up.png", captures);
    return {syntheticRequests: requests()};
}

async function main() {
    const checks = {environment, study, "study-without-ocr": (page, fixture, captures) => study(page, fixture, captures, false)};
    assert.ok(!only || Object.hasOwn(checks, only), "Unknown optional case");
    if (output) await fs.mkdir(output, {recursive: true});
    const home = await fs.mkdtemp(path.join(os.tmpdir(), "pocket-env-study-"));
    const server = spawn(process.env.PYTHON || "python3", ["-u", "-c", fixture], {
        cwd: path.resolve(__dirname, ".."),
        env: {...process.env, HOME: home, USERPROFILE: home, PYTHONDONTWRITEBYTECODE: "1",
            POCKET_ORIGINALS_ROOT: process.env.POCKET_ORIGINALS_ROOT || ""},
        stdio: ["ignore", "pipe", "inherit"],
    });
    const lines = createInterface({input: server.stdout});
    let browser;
    const report = {viewport, cases: {}, captures: []};
    try {
        const port = await new Promise((resolve, reject) => {
            const timeout = setTimeout(() => reject(new Error("Local fixture did not report its port")), 15_000);
            timeout.unref();
            lines.once("line", line => { clearTimeout(timeout); resolve(line); });
            server.once("error", reject);
            server.once("exit", code => reject(new Error("Local fixture exited (" + code + ")")));
        });
        assert.match(port, /^\d+$/);
        const origin = "http://127.0.0.1:" + port;
        browser = await chromium.launch({executablePath: process.env.CHROME_BIN});
        report.browser = browser.version();
        for (const name of only ? [only] : Object.keys(checks)) {
            const page = await browser.newPage({viewport, serviceWorkers: "block", reducedMotion: "reduce"});
            page.setDefaultTimeout(15_000);
            const simulated = await routes(page, origin);
            try {
                await page.goto(origin);
                const verified = await checks[name](page, simulated, report.captures);
                assert.deepEqual(simulated.blocked, []);
                assert.deepEqual(simulated.errors, []);
                report.cases[name] = {passed: true, ...verified, blockedRequests: 0, pageErrors: 0};
            } catch (error) {
                report.cases[name] = {passed: false, error: error.message, blockedRequests: simulated.blocked.length,
                    pageErrors: simulated.errors};
                console.error(name, error);
                process.exitCode = 1;
            } finally {
                await page.unrouteAll({behavior: "wait"});
                await page.close();
            }
        }
    } finally {
        await browser?.close();
        lines.close();
        server.kill();
        await fs.rm(home, {recursive: true, force: true});
    }
    if (output) await fs.writeFile(path.join(output, "browser-check.json"), JSON.stringify(report, null, 2) + "\n");
    console.log(JSON.stringify(report));
}

main().catch(error => {console.error(error); process.exitCode = 1;});
