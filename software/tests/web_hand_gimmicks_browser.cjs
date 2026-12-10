const assert = require("node:assert/strict");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const {withHandServer} = require("./fixtures/hand_server.cjs");

const detector = `export async function createHandDetector() {
    return {detect: () => window.handFixture.pose, close() {}};
}`;

function hand(pose, size = .1) {
    const x = .48, y = .62;
    const points = Array.from({length: 21}, () => ({x, y}));
    points[9] = {x, y: y - size};
    points[3] = {x: x - size * .5, y: y - size * .3};
    points[4] = {x: x - size * .6, y: y - size * (pose === "thumbs_up" ? 1.2 : .4)};
    for (const [index, tip] of [8, 12, 16, 20].entries()) {
        const fingerX = x + (index - 1) * size * .22;
        points[tip - 2] = {x: fingerX, y: y - size * 1.5};
        points[tip] = {x: fingerX, y: y - size * (pose === "palm" ? 2 : 1.15)};
    }
    return points;
}

withHandServer(async origin => {
    const options = process.env.C2_CHROME ? {executablePath: process.env.C2_CHROME} : {};
    const browser = await chromium.launch(options);
    try {
        const page = await browser.newPage({viewport: {width: 960, height: 720}});
        const commands = [], errors = [];
        page.setDefaultTimeout(30_000);
        page.on("pageerror", error => errors.push(error.message));
        await page.addInitScript(() => {
            if (window !== window.top) return;
            const fixture = window.handFixture = {frames: 0, pose: null};
            navigator.mediaDevices.getUserMedia = async () => {
                const image = document.createElement("canvas");
                image.width = 320;
                image.height = 240;
                const painter = image.getContext("2d");
                const draw = () => {
                    painter.fillStyle = fixture.frames++ % 2 ? "#123" : "#132";
                    painter.fillRect(0, 0, 320, 240);
                };
                draw();
                const timer = setInterval(draw, 40);
                const stream = image.captureStream(25);
                const [track] = stream.getVideoTracks();
                const stop = track.stop.bind(track);
                track.stop = () => { clearInterval(timer); stop(); };
                return stream;
            };
        });
        await page.route("**/*", route => {
            const request = route.request();
            const url = new URL(request.url());
            if (url.origin !== origin && !["blob:", "data:"].includes(url.protocol)) return route.abort();
            if (url.pathname === "/static/hand/detector.mjs") {
                return route.fulfill({contentType: "text/javascript", body: detector});
            }
            if (url.pathname === "/api/devices/hand-effect" && request.method() === "POST") {
                commands.push(request.postDataJSON());
            }
            return route.continue();
        });
        await page.goto(origin, {waitUntil: "domcontentloaded"});
        await page.locator("#character-stage [data-stage-status=ready]").waitFor();
        const toggle = page.locator("#hand-toggle");
        await toggle.click();
        await page.waitForFunction(() => window.handFixture.frames > 4);
        const praise = page.waitForResponse(response =>
            response.url().endsWith("/api/devices/hand-effect") && response.request().postDataJSON().kind === "thumbs_up");
        await page.evaluate(pose => { window.handFixture.pose = pose; }, hand("thumbs_up"));
        const mood = value => page.waitForFunction(expected =>
            document.querySelector(".pocket-render-layer iframe").contentWindow.pocketPiReference?.mood === expected, value);
        await mood("proud");
        await page.waitForFunction(() => document.getElementById("hand-status").textContent.includes("칭찬"));
        assert.ok((await praise).ok());
        assert.equal(commands[0].kind, "thumbs_up");
        await page.evaluate(() => { window.handFixture.pose = null; });

        // Leave idle rendering off so the camera fixture can deliver the final
        // sample reliably on slower hosts. Hand reactions still play.
        const animation = page.locator("#animation-choice");
        await animation.click();
        await page.waitForFunction(() => document.getElementById("animation-choice").getAttribute("aria-pressed") === "false");
        const menu = page.locator("#open-tools");
        const game = page.getByRole("button", {name: "가위바위보", exact: true});
        const status = page.locator("#hand-status");
        const [scored] = await Promise.all([
            page.waitForResponse(response =>
                response.url().endsWith("/api/devices/hand-effect") && response.request().postDataJSON().kind === "rps_score"),
            (async () => {
                await menu.click();
                await game.click();
                await page.evaluate(pose => { window.handFixture.pose = pose; }, hand("palm"));
                await page.waitForFunction(() => /나 보|눌러 다시/.test(document.getElementById("hand-status").textContent));
                assert.match(await status.textContent(), /나 보/);
            })(),
        ]);
        assert.match(await status.textContent(), /캐릭터.*(?:이겼|비겼)/);
        assert.ok(scored.ok());
        assert.deepEqual(commands.slice(1).map(command => command.kind),
            ["countdown_3", "countdown_2", "countdown_1", "rps_score"]);
        const score = commands.at(-1).score;
        assert.equal(Object.values(score).reduce((a, b) => a + b), 1);
        await mood(score.user ? "sad" : score.character ? "proud" : "surprised");

        await menu.click();
        await game.click();
        await page.evaluate(() => { window.handFixture.pose = null; });
        await page.waitForFunction(() => document.getElementById("hand-status").textContent.includes("눌러 다시"));
        assert.deepEqual(commands.slice(5).map(command => command.kind), ["countdown_3", "countdown_2", "countdown_1"]);
        await toggle.click();
        assert.equal(await toggle.getAttribute("aria-pressed"), "false");
        assert.deepEqual(errors, []);
        console.log("PASS hand feedback, menu RPS, three physical-output requests, scored round and no-hand retry");
    } finally {
        await browser.close();
    }
}).catch(error => { console.error(error); process.exitCode = 1; });
