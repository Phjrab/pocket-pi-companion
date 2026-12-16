import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createRequire } from "node:module";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { readStudyStream } from "../../pocket_pi/web/static/study/stream.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const server = spawn(process.env.PYTHON || "python", ["-u", "-c", PYTHON_SERVER()], {
    cwd: fileURLToPath(new URL("../../", import.meta.url)),
    stdio: ["ignore", "pipe", "inherit"],
});
const stdout = createInterface({ input: server.stdout });
const [ports] = await Promise.race([
    once(stdout, "line"),
    once(server, "exit").then(([code]) => { throw new Error("Fixture server exited: " + code); }),
]);
const [port, noKeyPort] = ports.split(" ");
let browser;
try {
    browser = await chromium.launch({
        executablePath: process.env.CHROME_BIN,
        args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"],
    });
    const page = await browser.newPage({ viewport: { width: 800, height: 480 } });
    page.setDefaultTimeout(6500);
    const requests = [];
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("request", request => {
        const url = new URL(request.url());
        if (url.pathname.startsWith("/api/study/")) {
            requests.push({ path: url.pathname.split("/api/study/")[1], body: request.postDataJSON() });
        }
    });
    const ui = name => page.locator("[data-study='" + name + "']");
    const tool = page.locator("[data-tool='study']");
    const count = name => requests.filter(request => request.path === name).length;
    const expectVisible = locator => locator.waitFor({ state: "visible" });
    const expectHidden = locator => locator.waitFor({ state: "hidden" });
    const textIs = (name, text) => page.waitForFunction(
        ([name, text]) => document.querySelector("[data-study='" + name + "']")?.textContent.includes(text), [name, text],
    );
    const openStudy = async () => {
        await tool.click();
        await textIs("setup", "외부 API");
    };

    await page.goto("http://127.0.0.1:" + port);
    await page.locator("#open-tools").click();
    await openStudy();
    assert.deepEqual(requests.map(request => request.path), ["status"]);

    await ui("source").selectOption("server");
    await ui("auto").check();
    await ui("camera").click();
    await expectVisible(ui("photo"));
    assert.equal(count("solve"), 0);
    assert.equal(count("follow-up"), 0);
    await ui("ocr").click();
    await page.waitForFunction(() => document.querySelector("[data-study='problemText']").value === "2+2=?");
    assert.equal(count("ocr"), 1);
    assert.equal(count("solve"), 0);

    // Submit the same form twice in the same event turn.
    await ui("problemForm").evaluate(form => { form.requestSubmit(); form.requestSubmit(); });
    await expectVisible(ui("answers").locator("math"));
    await expectVisible(ui("followForm"));
    assert.equal(count("solve"), 1);
    assert.equal(await ui("answers").locator("img").count(), 0);
    assert.equal(await ui("answers").getByText("<img id=x src=x>", { exact: false }).count(), 1);
    assert.ok(requests.find(request => request.path === "solve").body.image.startsWith("data:image/jpeg;base64,"));
    assert.ok(count("camera/stop") > 0);

    await ui("followText").fill("why?");
    const completedAnswer = await ui("answers").textContent();
    await ui("example").click();
    await expectVisible(ui("exampleAnswer").locator("math").first());
    assert.equal(await ui("answers").textContent(), completedAnswer);
    assert.equal(await ui("followText").inputValue(), "why?");
    assert.equal(count("solve"), 1);
    assert.equal(count("follow-up"), 0);
    await ui("follow").click();
    await textIs("answers", "same photo context");
    const follow = requests.find(request => request.path === "follow-up").body;
    assert.ok(follow.problem_id);
    assert.equal(follow.text, "why?");
    assert.equal(follow.image, undefined);
    await ui("example").click();
    await expectHidden(ui("examplePanel"));
    await expectVisible(ui("answers"));

    await ui("reset").click();
    await expectHidden(ui("answers"));
    await expectHidden(ui("photo"));
    const png = await page.evaluate(() => document.createElement("canvas").toDataURL("image/png").split(",")[1]);
    await ui("file").setInputFiles({ name: "synthetic.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") });
    await expectVisible(ui("photo"));
    assert.equal(count("solve"), 1);
    await ui("remove").click();
    await expectHidden(ui("photo"));

    await ui("problemText").fill("cut stream");
    await ui("solve").click();
    await textIs("status", "synthetic truncation");
    await expectHidden(ui("partial"));
    await expectHidden(ui("answers"));

    await ui("problemText").fill("cancel me");
    await ui("solve").click();
    await expectVisible(ui("partial"));
    await Promise.all([
        page.waitForRequest(request => request.url().endsWith("/api/study/cancel")),
        ui("cancel").click(),
    ]);
    await textIs("status", "취소했어요");
    await expectHidden(ui("partial"));
    await expectHidden(ui("followForm"));
    assert.equal(count("cancel"), 1);

    await ui("problemText").fill("cancel me");
    await ui("solve").click();
    await expectVisible(ui("partial"));
    await page.locator("#character-choice").selectOption("usagi");
    await page.waitForFunction(() => document.querySelector("[data-study='problemText']").value === "");
    await expectHidden(ui("answers"));
    await expectHidden(ui("partial"));

    await ui("auto").uncheck();
    await ui("source").selectOption("browser");
    await ui("camera").click();
    await expectVisible(ui("video"));
    await page.evaluate(() => {
        window.testCameraTracks = document.querySelector("[data-study='video']").srcObject.getTracks();
    });
    await page.evaluate(() => window.dispatchEvent(new CustomEvent("pocket-pi:open-study")));
    await expectVisible(tool);
    await page.waitForFunction(() => window.testCameraTracks.every(track => track.readyState === "ended"));
    await openStudy();
    assert.equal(await ui("camera").textContent(), "카메라 켜기");

    await page.locator("#back-tools").click();
    await expectVisible(tool);
    await page.evaluate(async () => {
        const {handMenu} = await import("/static/hand/menu.mjs");
        const desk = document.querySelector("#desk"), menu = handMenu(desk);
        const button = document.querySelector("[data-tool=study]");
        const box = desk.getBoundingClientRect(), r = button.getBoundingClientRect();
        const x = r.left + r.width / 2;
        const locate = (px, py, phase = "hover") => menu.locate({
            x: (px - box.left) / (box.width - 1), y: (py - box.top) / (box.height - 1), phase,
        }, performance.now());
        const near = locate(x, r.top - 3);
        if (near.button !== button || near.armed || Math.abs(near.cursor.x * box.width + box.left - x) > 1)
            throw Error("Near miss should snap to the center before arming");
        const pinch = locate(x, r.top - 3, "grab");
        if (!pinch.armed || pinch.button !== button) throw Error("Pinch should confirm the highlighted button");
        if (locate(x, r.top - 3, "drag").cursor) throw Error("Drag must stay free");
        menu.reset();
        button.disabled = true;
        if (locate(x, r.top + 1).button) throw Error("Disabled button must not attract or activate");
        button.disabled = false;
        menu.reset();
    });

    const noKey = await browser.newPage({ viewport: { width: 390, height: 720 } });
    noKey.setDefaultTimeout(6500);
    const noKeyRequests = [];
    noKey.on("pageerror", error => errors.push(error.message));
    noKey.on("request", request => {
        if (new URL(request.url()).pathname.startsWith("/api/study/")) {
            noKeyRequests.push(request.method());
        }
    });
    const noKeyUI = name => noKey.locator("[data-study='" + name + "']");
    await noKey.goto("http://127.0.0.1:" + noKeyPort);
    await noKey.locator("#open-tools").click();
    await noKey.locator("[data-tool='study']").click();
    await noKeyUI("setup").getByText(/STUDY_API_KEY/).waitFor();
    await noKeyUI("problemText").fill("example must keep this draft");
    await noKeyUI("file").setInputFiles({ name: "synthetic.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") });
    await expectVisible(noKeyUI("photo"));
    const draftPhoto = await noKeyUI("photo").getAttribute("src");
    const example = noKey.getByRole("button", { name: "예시 풀이 보기", exact: true });
    assert.equal(await noKeyUI("solve").isEnabled(), false);
    assert.equal(await example.isEnabled(), true);
    await example.click();
    await expectVisible(noKeyUI("exampleAnswer").locator("math").last());
    assert.deepEqual(await noKeyUI("exampleAnswer").locator("annotation").allTextContents(),
        ["2x + 6 = 14", "2x = 8", "x = 4", "x = 4"]);
    const appearance = await noKey.evaluate(() => {
        const sample = getComputedStyle(document.querySelector("[data-study='example']"));
        const panelButton = getComputedStyle(document.querySelector("#back-tools"));
        const input = getComputedStyle(document.querySelector("[data-study='problemText']"));
        const scroller = document.querySelector(".tools-scroll");
        return {
            commonButton: sample.backgroundColor === panelButton.backgroundColor && sample.minHeight === panelButton.minHeight,
            commonInputInk: input.color === getComputedStyle(document.documentElement).color,
            fitsPanel: scroller.scrollWidth <= scroller.clientWidth,
        };
    });
    assert.deepEqual(appearance, { commonButton: true, commonInputInk: true, fitsPanel: true });
    assert.equal(await noKeyUI("problemText").inputValue(), "example must keep this draft");
    assert.equal(await noKeyUI("photo").getAttribute("src"), draftPhoto);
    await expectHidden(noKeyUI("followForm"));
    await expectHidden(noKeyUI("answers"));
    assert.deepEqual(noKeyRequests, ["GET"]);
    await noKey.getByRole("button", { name: "예시 풀이 접기", exact: true }).click();
    await expectHidden(noKeyUI("examplePanel"));
    await noKey.close();
    assert.deepEqual(errors, []);

    const id = { request_id: "r", problem_id: "p" };
    const rows = entries => entries.map(entry => JSON.stringify({ ...id, ...entry }) + "\n").join("");
    const ndjson = value => new Response(value, { headers: { "Content-Type": "application/x-ndjson" } });
    assert.deepEqual(await readStudyStream(ndjson(rows([{}, { delta: "완료" }, { done: true, answer: "완료" }])),
        "r", () => {}), { answer: "완료", problemId: "p" });
    await assert.rejects(readStudyStream(ndjson(rows([{}, { delta: "partial" }])), "r", () => {}), /끊겼어요/);
    console.log("Study browser, local example, stream, media cleanup and local preparation checks passed.");
} finally {
    await browser?.close();
    server.kill();
    stdout.close();
}

function PYTHON_SERVER() {
    return `
from concurrent.futures import CancelledError
from io import BytesIO
from threading import Thread

from PIL import Image, ImageDraw
from werkzeug.serving import make_server

from pocket_pi.web.application import create_app
from pocket_pi.web.study_provider import StudyProviderError


class FixtureProvider:
    def stream(self, messages, cancel):
        last = messages[-1]['content'][0]
        text = last.get('text', '')
        if text == 'cut stream':
            yield 'partial'
            raise StudyProviderError('incomplete', 'synthetic truncation')
        if text == 'cancel me':
            yield 'partial'
            if cancel.wait(5):
                raise CancelledError()
            yield ' late'
            return
        if text == 'why?':
            assert messages[0]['content'][-1]['type'] == 'input_image'
            assert messages[1] == {'role': 'assistant', 'content': '<img id=x src=x> $$2+2=4$$'}
            assert len(messages) == 3
            yield 'same photo context'
            return
        assert messages[0]['content'][-1]['type'] == 'input_image'
        yield '<img id=x src=x> $$2+2=4$$'


class FixtureCamera:
    def __init__(self):
        photo = Image.new('RGB', (320, 240), 'white')
        draw = ImageDraw.Draw(photo)
        for y in range(20, 200, 24):
            for x in range(28, 280, 16):
                draw.rectangle((x, y, x + 6, y + 14), fill='black')
        buffer = BytesIO()
        photo.save(buffer, format='JPEG')
        self.photo = buffer.getvalue()
        self.owner = None

    def start(self, owner):
        self.owner = owner
        return True

    def frame(self, owner):
        return (self.photo, 'ready') if self.owner == owner else (None, 'expired')

    def stop(self, owner):
        if self.owner == owner:
            self.owner = None

    def invalidate(self, sid, generation):
        if self.owner and self.owner[:2] == (sid, generation):
            self.owner = None

    def close(self):
        self.owner = None


config = {
    'STUDY_PROVIDER': FixtureProvider(),
    'STUDY_CAMERA': FixtureCamera(),
    'STUDY_OCR': lambda photo: '2+2=?',
    'STUDY_API_KEY': None,
    'STUDY_MODEL': None,
    'DEVICE_MODE': 'none',
    'ORIGINALS_ROOT': None,
    'POCKET_PROFILE': None,
    'POCKET_SETTINGS': None,
}
server = make_server('127.0.0.1', 0, create_app(config), threaded=True)
no_key_app = create_app({**config, 'STUDY_PROVIDER': None, 'STUDY_CAMERA': None, 'STUDY_OCR': False})
no_key_server = make_server('127.0.0.1', 0, no_key_app, threaded=True)
Thread(target=no_key_server.serve_forever, daemon=True).start()
print(server.server_port, no_key_server.server_port, flush=True)
server.serve_forever()
`;
}
