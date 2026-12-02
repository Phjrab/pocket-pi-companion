/* Full web stage regression for character-only placement. */
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {createInterface} = require("node:readline");
const path = require("node:path");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const originals = ["chiikawa", "hachiware", "usagi"];
const models = ["robot", "astronaut", "sprout"];
const sprites = ["cat", "rabbit", "bear", "penguin"];
const fixture = `from werkzeug.serving import WSGIRequestHandler, make_server
from pocket_pi.web.application import create_app
class Quiet(WSGIRequestHandler):
    def log_request(self, *args, **kwargs): pass
app = create_app(dict(DEVICE_MODE='none', STUDY_API_KEY=None, POCKET_PROFILE=None, POCKET_SETTINGS=None))
server = make_server('127.0.0.1', 0, app, threaded=True, request_handler=Quiet)
print(server.server_port, flush=True)
server.serve_forever()`;

function visibleArt({id, type, theme}) {
    const root = document.querySelector("#character-stage .pocket-shared-stage");
    const outer = root?.getBoundingClientRect();
    const original = type === "pocket";
    const frame = root?.querySelector(original ? ".pocket-render-layer iframe" : ".desk-render-layer iframe");
    if (frame?.dataset.character !== id) return null;
    const child = frame.contentDocument;
    const node = child.getElementById(original ? "reference-art" : type === "canvas" ? "companion" : "text-art");
    if (!node || node.hidden || child.defaultView.getComputedStyle(node).visibility !== "visible") return null;
    if (original && frame.parentElement.dataset.stageStatus !== "ready") return null;
    if (!original && child.getElementById("surface").dataset.pet !== id) return null;
    if (theme === "classic" && original && child.querySelector("#reference-room img")) return null;
    if (theme === "garden") {
        const photo = child.querySelector(original ? "#reference-room img" : "#room:not([hidden])");
        if (photo?.dataset.theme !== theme || !photo.naturalWidth) return null;
    }
    const frameBox = frame.getBoundingClientRect();
    const box = node.getBoundingClientRect();
    const cssScale = original ? Math.min(box.width / node.width, box.height / node.height) : 1;
    const originX = frameBox.left + box.left + (original ? (box.width - node.width * cssScale) / 2 : 0);
    const originY = frameBox.top + box.top + (original ? (box.height - node.height * cssScale) / 2 : 0);
    let point, visual, bounds;
    if (type === "text") {
        const glyph = node.querySelector('.sprite-row:nth-last-child(7) span[class]');
        if (!glyph) return null;
        const ink = glyph.getBoundingClientRect();
        point = {x: frameBox.left + ink.left + ink.width / 2, y: frameBox.top + ink.top + ink.height / 2};
        visual = {x: originX, y: originY};
        const glyphs = [...node.querySelectorAll(".sprite-row span")].map(glyph => glyph.getBoundingClientRect());
        bounds = {left: frameBox.left + Math.min(...glyphs.map(box => box.left)),
            top: frameBox.top + Math.min(...glyphs.map(box => box.top))};
    } else {
        const {width, height} = node;
        const pixels = node.getContext("2d").getImageData(0, 0, width, height).data;
        const sx = original ? cssScale : box.width / width, sy = original ? cssScale : box.height / height;
        let left = width, right = 0, top = height, bottom = 0, closest = Infinity;
        for (let row = 0; row < height; row += 4) {
            for (let col = 0; col < width; col += 4) {
                const i = 4 * (row * width + col);
                if (pixels[i + 3] < 160 || Math.max(pixels[i], pixels[i + 1], pixels[i + 2]) < 115) continue;
                if (id === "astronaut" && Math.abs(pixels[i] - 232) + Math.abs(pixels[i + 1] - 215) +
                    Math.abs(pixels[i + 2] - 168) < 7) continue;
                left = Math.min(left, col); right = Math.max(right, col);
                top = Math.min(top, row); bottom = Math.max(bottom, row);
                const distance = (col - width / 2) ** 2 + (row - height * .56) ** 2;
                if (distance < closest) {
                    closest = distance;
                    point = {x: originX + col * sx, y: originY + row * sy};
                }
            }
        }
        if (!point) return null;
        visual = {x: originX + (left + right) * sx / 2, y: originY + (top + bottom) * sy / 2};
        bounds = {left: originX + left * sx, top: originY + top * sy};
    }
    const exhibit = root.querySelector(".desk-render-layer iframe")?.contentDocument;
    const background = (original && frame.closest("[data-season-seat]") ? exhibit : child)
        ?.querySelector("#winter:not([hidden]), #room:not([hidden]), #reference-tree:not([hidden]), #reference-room img");
    const bg = background?.getBoundingClientRect();
    return {point: {x: (point.x - outer.left) / outer.width, y: (point.y - outer.top) / outer.height},
        visual, bounds, width: outer.width, height: outer.height,
        backdrop: bg ? [bg.x, bg.y, bg.width, bg.height] : null};
}

async function mounted(page, id, theme) {
    await page.locator("#theme-choice").selectOption(theme);
    await page.locator("#character-choice").selectOption(id);
    await page.waitForFunction(theme => document.querySelector(".pocket-shared-stage")?.dataset.scene === theme, theme);
    const type = originals.includes(id) ? "pocket" : models.includes(id) ? "canvas" : "text";
    const art = await page.waitForFunction(visibleArt, {id, type, theme});
    return {id, type, before: await art.jsonValue()};
}

async function move(page, id, theme) {
    const {type, before} = await mounted(page, id, theme);
    const drag = (phase, x, y) => page.evaluate(([phase, x, y]) => window.stageUnderTest.handDrag(phase, x, y), [phase, x, y]);
    if (type === "pocket") await page.evaluate(() => {
        const creator = document.querySelector(".pocket-render-layer iframe").contentDocument.querySelector("body > iframe").contentWindow;
        window.normalCreator = {creator, render: creator.render, put: creator.put};
    });
    assert.equal(await drag("grab", .02, .05), false, `${id} ${theme}: background grab`);
    assert.equal(await drag("drag", .30, .20), false, `${id} ${theme}: drag without grab`);
    const {x, y} = before.point;
    const deltaX = theme === "classic" ? .05 : .10;
    assert.equal(await drag("grab", x, y), true, `${id} ${theme}: art grab`);
    if (type === "pocket") assert.equal(await page.evaluate(() => {
        const {creator, render, put} = window.normalCreator;
        return render.name === "render" && creator.render !== render && creator.put === put;
    }), true, `${id} ${theme}: install measurement on grab only`);
    assert.equal(await drag("drag", x + deltaX, y - .09), true);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const moved = await page.evaluate(visibleArt, {id, type});
    const measured = `${id} ${theme} before=${JSON.stringify(before)} after=${JSON.stringify(moved)}`;
    assert.ok(Math.abs(moved.visual.x - before.visual.x - before.width * deltaX) < 9, `${measured}: horizontal offset`);
    assert.ok(Math.abs(moved.visual.y - before.visual.y + before.height * .09) < 9, `${measured}: vertical offset`);
    assert.deepEqual(moved.backdrop, before.backdrop, `${id} ${theme}: background moved`);
    assert.equal(await drag("release", .1, .1), false);
    assert.equal(await drag("drag", .9, .9), false);
    assert.deepEqual((await page.evaluate(visibleArt, {id, type})).visual, moved.visual);
    assert.equal(await drag("grab", moved.point.x, moved.point.y), true, `${id} ${theme}: grab after placement`);
    assert.equal(await drag("drag", -1, -1), true, `${id} ${theme}: clamp finite input`);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const clamped = await page.evaluate(visibleArt, {id, type});
    assert.ok(clamped?.bounds.left >= -4 && clamped.bounds.top >= -4, `${id} ${theme}: moves outside the stage`);
    assert.deepEqual(clamped.backdrop, before.backdrop);
    assert.equal(await drag("reset"), true);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const reset = await page.evaluate(visibleArt, {id, type});
    assert.ok(Math.hypot(reset.visual.x - before.visual.x, reset.visual.y - before.visual.y) < 5, `${id} ${theme}: reset`);
    assert.equal(await drag("reset"), false);
    if (type === "pocket") assert.equal(await page.evaluate(() => {
        const {creator, render, put} = window.normalCreator;
        return creator.render === render && creator.put === put;
    }), true, `${id} ${theme}: restore the original renderer on reset`);
    console.log(`PASS ${id} ${theme}`);
}

async function pendingPhoto(page) {
    const {before} = await mounted(page, "chiikawa", "classic");
    const asset = "**/characters/chiikawa/reference-stage/themes/garden.webp";
    let resume;
    const loading = new Promise(resolve => { resume = resolve; });
    await page.route(asset, async route => { await loading; await route.continue(); });
    try {
        await page.locator("#theme-choice").selectOption("garden");
        await page.waitForFunction(() => document.querySelector(".pocket-shared-stage")?.dataset.scene === "garden");
        assert.equal(await page.evaluate(({x, y}) => window.stageUnderTest.handDrag("grab", x, y), before.point), false);
    } finally {
        resume();
        await page.unroute(asset);
    }
    await mounted(page, "chiikawa", "garden");
    console.log("PASS pending photo rejects a stale hit");
}

async function pointerAfterPlacement(page) {
    const {before} = await mounted(page, "chiikawa", "garden");
    assert.equal(await page.evaluate(({x, y}) => {
        const stage = window.stageUnderTest;
        if (!stage.handDrag("grab", x, y) || !stage.handDrag("drag", x + .12, y - .08)) return false;
        stage.handDrag("release", x + .12, y - .08);
        return true;
    }, before.point), true);
    await page.locator("#animation-choice").click();
    await page.waitForFunction(() => document.querySelector(".pocket-render-layer iframe")
        ?.contentWindow?.pocketPiReference?.animation === true);
    const placed = await page.evaluate(visibleArt, {id: "chiikawa", type: "pocket", theme: "garden"});
    const touched = page.waitForResponse(response => new URL(response.url()).pathname === "/api/characters/event");
    await page.mouse.click(placed.point.x * placed.width, placed.point.y * placed.height);
    const response = await touched;
    assert.equal(response.status(), 200);
    assert.equal(response.request().postDataJSON().character_id, "chiikawa");
    console.log("PASS frame pointer still reaches the placed character");
}

async function main() {
    assert.ok(process.env.POCKET_ORIGINALS_ROOT, "Set POCKET_ORIGINALS_ROOT to the verified source directory");
    const server = spawn(process.env.PYTHON || "python3", ["-u", "-c", fixture], {
        cwd: path.resolve(__dirname, ".."), stdio: ["ignore", "pipe", "inherit"],
        env: {PATH: process.env.PATH, POCKET_ORIGINALS_ROOT: process.env.POCKET_ORIGINALS_ROOT},
    });
    const lines = createInterface({input: server.stdout});
    let browser;
    try {
        const port = await new Promise((resolve, reject) => {
            lines.once("line", resolve); server.once("error", reject);
            server.once("exit", code => reject(new Error(`Local fixture exited (${code})`)));
        });
        const origin = `http://127.0.0.1:${port}`;
        browser = await chromium.launch();
        const page = await browser.newPage({viewport: {width: 1280, height: 800}, serviceWorkers: "block"});
        page.setDefaultTimeout(7000);
        const errors = [];
        page.on("pageerror", error => errors.push(error.message));
        await page.route(`${origin}/static/characters/stage.mjs`, async route => {
            const response = await route.fetch();
            const source = (await response.text()).replace("export function mountStage(", "function mountStage(");
            await route.fulfill({response, body: source + `
export function trackedStage(element, options) {
    const stage = mountStage(element, options);
    if (element.id === 'character-stage') window.stageUnderTest = stage;
    return stage;
}
export {trackedStage as mountStage};`});
        });
        await page.goto(origin);
        await page.waitForFunction(() => Boolean(window.stageUnderTest));
        const animation = page.locator("#animation-choice");
        await page.waitForFunction(() => !document.getElementById("animation-choice").disabled);
        await page.waitForFunction(() => {
            const frame = document.querySelector(".pocket-render-layer iframe");
            return frame?.contentWindow?.pocketPiReference?.frames > 3;
        });
        assert.equal(await page.evaluate(() => {
            const creator = document.querySelector(".pocket-render-layer iframe").contentDocument.querySelector("body > iframe").contentWindow;
            return creator.render.name === "render" && creator.put.name === "put";
        }), true, "ordinary animation must keep the creator's native render and put functions");
        if (await animation.getAttribute("aria-pressed") === "true") await animation.click();
        await page.waitForFunction(() => document.getElementById("animation-choice").getAttribute("aria-pressed") === "false");
        for (const id of originals) await move(page, id, "classic");
        await pendingPhoto(page);
        for (const id of [...originals, ...models, ...sprites]) await move(page, id, "garden");
        for (const id of ["chiikawa", "robot", "cat"]) await move(page, id, "evergreen");
        for (const id of ["usagi", "sprout", "penguin"]) await move(page, id, "tree");
        const {before} = await mounted(page, "chiikawa", "garden");
        assert.equal(await page.evaluate(({x, y}) => window.stageUnderTest.handDrag("grab", x, y), before.point), true);
        await mounted(page, "hachiware", "garden");
        assert.equal(await page.evaluate(() => window.stageUnderTest.handDrag("drag", .5, .4)), false);
        await pointerAfterPlacement(page);
        assert.deepEqual(errors, []);
    } finally {
        await browser?.close();
        lines.close();
        server.kill();
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
