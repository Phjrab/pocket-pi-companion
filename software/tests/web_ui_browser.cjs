// Run with Playwright installed: node software/tests/web_ui_browser.cjs CHROMIUM [CANDIDATE_URL CAPTURE_DIR]
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const [executablePath, candidate, captureDir] = process.argv.slice(2);
const base = "http://127.0.0.1:8819";
const web = path.join(__dirname, "../pocket_pi/web");
const shell = fs.readFileSync(path.join(web, "templates/index.html"), "utf8")
    .replace(/{{ url_for\('static', filename='([^']+)'\) }}/g, "/static/$1");

const stageModule = `export function mountStage(slot) {
    const frame = document.createElement('div');
    frame.style.cssText = 'width:100%;height:100%;display:grid;place-items:center';
    slot.append(frame);
    return { update(state) { frame.dataset.character = state.stage_character; frame.textContent = state.stage_character; },
        deskAction(action) { frame.dataset.action = action; return true; },
        pause() {}, destroy() { frame.remove(); } };
}`;
const toolModule = `function mount(slot, context) {
    return { open(name) { slot.textContent = name + ':' + context.getState().character_id; },
        close() { slot.replaceChildren(); }, destroy() { this.close(); } };
} export {mount as mountStudy, mount as mountTools};`;

const dockTools = ["study", "keypad", "games", "timer", "sensors"];
const dockActions = ["tree-mode", "tree-event", "snow-globe", "rebuild"];
const toolTargets = {timer: "focus", keypad: "piano"};

async function checkInitialDock(page) {
    assert.equal(await page.locator("#tools-panel").isVisible(), false);
    assert.deepEqual(await page.locator(".scene").boundingBox(), {x: 0, y: 0, width: 1280, height: 800});
    assert.deepEqual(await page.locator("#character-stage").boundingBox(), {x: 0, y: 0, width: 1280, height: 800});
    for (const [attribute, items] of [["data-dock-tool", dockTools], ["data-dock-action", dockActions]]) {
        for (const name of items) {
            const button = page.locator(`[${attribute}='${name}']`);
            assert.ok((await button.textContent()).trim());
            assert.ok(await button.evaluate((node) => {
                const own = node.getBoundingClientRect();
                const clip = node.parentElement.getBoundingClientRect();
                return own.width > 0 && own.height >= 44 && own.left >= clip.left - 1 && own.right <= clip.right + 1;
            }), `${name} fits in the dock at first paint`);
        }
    }
    for (const name of [...dockTools, "calculator", "drawing", "music", "lighting", "oled"]) {
        assert.equal(await page.locator(`[data-tool='${name}']`).count(), 1);
    }
}

async function check(browser) {
    const context = await browser.newContext({viewport: {width: 1280, height: 800}, hasTouch: true});
    const page = await context.newPage();
    const pageErrors = [];
    page.on("pageerror", (error) => pageErrors.push(error.message));
    const state = {session_id: "fixture", generation: 1, character_id: "chiikawa", stage_character: "chiikawa", theme: "auto", local_period: "morning",
        animation: true, activity: "idle", actionId: 0, inputEpoch: 0};
    const histories = {chiikawa: [], hachiware: [], usagi: []};
    const chats = [], cancels = [], displayed = [], waiters = new Map();

    await context.route("**/*", async (route) => {
        const url = new URL(route.request().url());
        if (url.origin !== base) return route.abort();
        const endpoint = url.pathname;
        if (endpoint === "/") return route.fulfill({contentType: "text/html", body: shell});
        if (endpoint.startsWith("/static/ui/")) {
            const body = fs.readFileSync(path.join(web, endpoint.slice(1)), "utf8");
            return route.fulfill({contentType: endpoint.endsWith(".css") ? "text/css" : "text/javascript", body});
        }
        if (endpoint === "/static/characters/stage.mjs") return route.fulfill({contentType: "text/javascript", body: stageModule});
        if (["/static/study/study.mjs", "/static/tools/tools.mjs"].includes(endpoint)) {
            return route.fulfill({contentType: "text/javascript", body: toolModule});
        }
        if (endpoint === "/api/state") {
            if (route.request().method() === "POST") {
                const changes = route.request().postDataJSON();
                if (changes.stage_character in histories) changes.character_id = changes.stage_character;
                if (changes.stage_character && state.stage_character !== changes.stage_character) {
                    state.generation++;
                    state.activity = "idle";
                }
                Object.assign(state, changes);
            }
            return route.fulfill({json: {...state}});
        }
        if (endpoint === "/api/companion/history") return route.fulfill({json: {messages: histories[state.character_id]}});
        if (endpoint === "/api/companion/displayed") {
            displayed.push(route.request().postDataJSON());
            return route.fulfill({json: {displayed: true}});
        }
        if (endpoint === "/api/companion/cancel") {
            const data = route.request().postDataJSON();
            cancels.push(data);
            state.activity = "idle";
            return route.fulfill({json: {...data, cancelled: true}});
        }
        if (endpoint.startsWith("/api/companion/")) {
            const data = route.request().postDataJSON();
            const voice = endpoint.endsWith("/voice");
            const character = state.character_id;
            state.activity = voice ? "transcribing" : "thinking";
            chats.push({endpoint, data});
            const {reply, transcript, warning, error, save, responseGeneration} = await new Promise((resolve) => waiters.set(data.request_id, resolve));
            if (data.generation === state.generation) state.activity = "idle";
            if (save) histories[character].push({role: "user", content: data.text || transcript}, {role: "assistant", content: reply});
            if (error) return route.fulfill({status: 503, json: {error}});
            return route.fulfill({json: {reply, transcript, warning, request_id: data.request_id,
                generation: responseGeneration ?? data.generation}}).catch(() => {});
        }
        return route.fulfill({status: 404, body: ""});
    });

    function requestCount(count) {
        return new Promise((resolve, reject) => {
            const started = Date.now();
            function checkCount() {
                if (chats.length >= count && waiters.has(chats[count - 1].data.request_id)) resolve();
                else if (Date.now() - started > 5000) reject(new Error(`Expected ${count} companion requests, got ${chats.length}`));
                else setTimeout(checkCount, 10);
            }
            checkCount();
        });
    }

    function complete(index, result) {
        const id = chats[index].data.request_id;
        const resolve = waiters.get(id);
        waiters.delete(id);
        resolve(result);
    }

    const input = page.locator("#chat-input");
    const readStatus = () => page.locator("#chat-status").textContent();
    const waitForStatus = (text) => page.waitForFunction((value) => document.getElementById("chat-status").textContent.includes(value), text);
    const chat = page.locator("#chat-panel");
    const stage = page.locator("#character-stage");
    const firstReply = "<b>응답</b>\n" + "긴 한국어 답변 ".repeat(250);

    try {
        await page.goto(base);
        await page.locator("#character-stage [data-character='chiikawa']").waitFor();
        await checkInitialDock(page);
        const studyButton = page.locator('[data-dock-tool="study"]');
        const pressStudy = () => page.evaluate(() => window.dispatchEvent(new CustomEvent("pocket-pi:open-study")));
        await studyButton.tap();
        await page.getByText("study:chiikawa", {exact: true}).waitFor();
        assert.equal(await studyButton.getAttribute("aria-pressed"), "true");
        await studyButton.tap();
        assert.equal(await page.locator("#desk").getAttribute("data-panel"), "none");
        await page.locator("#open-chat").tap();
        await pressStudy();
        await pressStudy();
        assert.ok(await chat.isVisible());
        await page.locator("#open-chat").tap();
        assert.equal(await page.locator("#theme-choice").inputValue(), "auto");
        assert.equal(await page.locator("#desk").getAttribute("data-theme"), "morning");
        for (const name of dockTools) {
            await page.locator(`[data-dock-tool='${name}']`).tap();
            await page.getByText(`${toolTargets[name] || name}:chiikawa`, {exact: true}).waitFor();
            await page.locator("#collapse-tools").tap();
        }
        for (const [action, theme] of [["tree-mode", "evergreen"], ["snow-globe", "tree"]]) {
            const button = page.locator(`[data-dock-action='${action}']`);
            await button.tap();
            await page.locator(`[data-dock-action='${action}'][aria-pressed='true']`).waitFor();
            assert.equal(await page.locator("#theme-choice").inputValue(), theme);
        }
        for (const action of ["tree-event", "rebuild"]) {
            await page.locator(`[data-dock-action='${action}']`).tap();
            await stage.locator(`[data-action='${action}']`).waitFor();
        }
        await page.locator("#open-tools").tap();
        const tools = page.locator("#tools-panel");
        await tools.getByRole("heading", {name: "대화와 공부", exact: true}).waitFor();
        await tools.locator("[data-quick-chat]").waitFor();
        await tools.locator("[data-tool='study']").waitFor();
        await page.locator("[data-stage-action='tree-stop']").tap();
        await stage.locator("[data-action='tree-stop']").waitFor();
        assert.equal(await page.locator("#tools-panel").isVisible(), false);
        const dispatchAdvice = () => page.evaluate(() => window.dispatchEvent(new CustomEvent("pocket-pi:light-advice", {
            detail: {message: "주변이 어두워요. 조명을 확인해 주세요."},
        })));
        const advice = page.locator("#light-advice");
        await dispatchAdvice();
        await advice.waitFor();
        assert.equal(await advice.locator("[aria-live]").getAttribute("aria-live"), "polite");
        await advice.getByRole("button", {name: "닫기"}).tap();
        await advice.waitFor({state: "hidden"});
        await dispatchAdvice();
        await advice.getByRole("button", {name: "조명 조절"}).tap();
        await page.getByText("lighting:chiikawa", {exact: true}).waitFor();
        await advice.waitFor({state: "hidden"});
        await page.locator("#collapse-tools").tap();
        await page.locator("#character-choice").selectOption("robot");
        await stage.locator("[data-character='robot']").waitFor();
        await page.locator("#open-chat").tap();
        await chat.waitFor();
        assert.equal(await page.locator("#chat-title").textContent(), "대화 · 치이카와");
        await dispatchAdvice();
        assert.equal(await advice.isVisible(), false);
        assert.equal(await page.locator("#theme-choice").inputValue(), "tree");
        await page.locator("#character-choice").selectOption("chiikawa");
        await stage.locator("[data-character='chiikawa']").waitFor();
        const [desktopStage, desktopPanel] = await Promise.all([stage.boundingBox(), chat.boundingBox()]);
        assert.ok(desktopStage.width > desktopPanel.width && desktopStage.x + desktopStage.width <= desktopPanel.x + 1);
        assert.deepEqual(await page.locator(".scene").boundingBox(), {x: 0, y: 0, width: 1280, height: 800});
        assert.equal(await page.locator("dialog").count(), 0);
        const reaction = page.locator("#character-reaction");
        state.reaction = "<b>센서 반응</b>";
        state.reaction_reason = "주변이 어두워요.";
        await reaction.waitFor();
        assert.equal(await reaction.locator("span").textContent(), state.reaction);
        assert.equal(await reaction.locator("small").innerText(), state.reaction_reason);
        assert.equal(await reaction.locator("b").count(), 0);
        state.activity = "thinking";
        await reaction.waitFor({state: "hidden"});
        state.activity = "idle";
        state.reaction = "";

        await input.fill("한글 입력");
        await input.evaluate((field) => {
            field.dispatchEvent(new CompositionEvent("compositionstart", {bubbles: true}));
            field.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", isComposing: true, bubbles: true}));
            field.dispatchEvent(new CompositionEvent("compositionend", {bubbles: true}));
            field.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true, cancelable: true}));
            field.dispatchEvent(new KeyboardEvent("keyup", {key: "Enter", bubbles: true}));
        });
        assert.equal(await input.inputValue(), "한글 입력");
        await input.press("Shift+Enter");
        assert.equal(await input.inputValue(), "한글 입력\n");
        await page.keyboard.type("42");
        await input.press("Enter");
        await requestCount(1);
        assert.equal(chats[0].data.text, "한글 입력\n42");
        await input.fill("접어도 남는 초안");
        await input.press("Enter");
        await page.locator("#collapse-chat").tap();
        await chat.waitFor({state: "hidden"});
        assert.equal(cancels.length, 0);
        complete(0, {reply: firstReply, save: true});
        await page.locator("#open-chat").tap();
        await page.locator("#chat-turns [data-role='assistant']").waitFor();
        assert.equal(await input.inputValue(), "접어도 남는 초안");
        assert.equal(chats.length, 1);
        assert.equal(await page.locator("#chat-turns b").count(), 0);
        assert.equal(await page.locator("#chat-turns [data-role='assistant'] .chat-message-body").textContent(), firstReply);
        assert.ok(await page.locator("#chat-history").evaluate((node) => node.scrollHeight - node.scrollTop - node.clientHeight < 5));

        await page.locator("#chat-send").tap();
        await requestCount(2);
        await page.locator("#chat-cancel").tap();
        await waitForStatus("요청을 취소했습니다");
        assert.equal(cancels[0].request_id, chats[1].data.request_id);
        complete(1, {reply: "취소 뒤 도착한 답변"});
        assert.equal(await input.inputValue(), "접어도 남는 초안");
        assert.equal(await page.getByText("취소 뒤 도착한 답변").count(), 0);

        await page.locator("#chat-mic").tap();
        await requestCount(3);
        await waitForStatus("음성을 글로 옮기는 중");
        assert.equal(chats[2].endpoint, "/api/companion/voice");
        assert.ok(!Object.hasOwn(chats[2].data, "text"));
        state.activity = "thinking";
        state.voice_preview = {request_id: chats[2].data.request_id, transcript: "음성 합성 시험"};
        const pending = page.locator("#chat-turns [data-pending]");
        await pending.getByText("음성 합성 시험", {exact: true}).waitFor();
        assert.equal(await pending.count(), 1);
        assert.equal(displayed.length, 0);
        state.voice_preview.reply = "음성 답변";
        await Promise.all([page.waitForResponse(res => res.url().endsWith("/api/companion/displayed")),
            pending.getByText("음성 답변", {exact: true}).waitFor()]);
        assert.equal(displayed[0].request_id, chats[2].data.request_id);
        delete state.voice_preview;
        const playbackWarning = "답변을 글로 표시했어요. 스피커 연결과 소리 출력을 확인해 주세요.";
        complete(2, {transcript: "음성 합성 시험", reply: "음성 답변", save: true, warning: playbackWarning});
        await page.locator("#chat-turns").getByText("음성 답변", {exact: true}).waitFor();
        await waitForStatus(playbackWarning);
        assert.equal(await input.inputValue(), "접어도 남는 초안");

        await page.locator("#chat-send").tap();
        await requestCount(4);
        await page.locator("#character-choice").selectOption("hachiware");
        await page.locator("#character-stage [data-character='hachiware']").waitFor();
        complete(3, {reply: "치이카와 세대의 지연 답변"});
        assert.equal(await input.inputValue(), "");
        assert.equal(await page.locator("#chat-turns li").count(), 0);
        await input.fill("하치와레 초안");
        await page.locator("#character-choice").selectOption("usagi");
        await page.locator("#character-stage [data-character='usagi']").waitFor();
        assert.equal(await input.inputValue(), "");
        await page.locator("#character-choice").selectOption("chiikawa");
        await page.locator("#character-stage [data-character='chiikawa']").waitFor();
        assert.equal(await input.inputValue(), "접어도 남는 초안");
        assert.equal(await page.getByText("치이카와 세대의 지연 답변").count(), 0);

        await page.locator("#chat-send").tap();
        await requestCount(5);
        complete(4, {reply: "세대가 맞지 않는 답변", responseGeneration: 1});
        await waitForStatus("답변을 받지 못했습니다");
        assert.equal(await page.getByText("세대가 맞지 않는 답변").count(), 0);

        await page.locator("#open-tools").tap();
        await page.locator("[data-tool='keypad']").tap();
        await page.getByText("piano:chiikawa", {exact: true}).waitFor();
        await page.evaluate(() => window.dispatchEvent(new CustomEvent("pocket-pi:open-study")));
        await page.getByText("study:chiikawa", {exact: true}).waitFor();
        assert.equal(await chat.isVisible(), false);
        assert.equal(await stage.isVisible(), true);
        await pressStudy();
        await page.getByText("piano:chiikawa", {exact: true}).waitFor();
        await pressStudy();
        await page.locator("#open-chat").tap();
        assert.equal(await page.getByText("study:chiikawa", {exact: true}).count(), 0);

        for (const [width, height] of [[1024, 600], [390, 720], [390, 254], [640, 300], [320, 210]]) {
            await page.setViewportSize({width, height});
            await page.waitForFunction((target) => document.getElementById("desk").getBoundingClientRect().height === target, height);
            const [scene, composer, send] = await Promise.all([stage.boundingBox(), input.boundingBox(), page.locator("#chat-send").boundingBox()]);
            assert.ok(scene.width >= 150 && scene.height >= 56, `stage stays visible at ${width}×${height}`);
            assert.ok(composer.height >= 40 && send.height >= 40 && send.y + send.height <= height,
                `composer stays reachable at ${width}×${height}`);
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
        }
        assert.match(await readStatus(), /답변을 받지 못했습니다/);
        const failures = ["Pi 마이크를 사용하려면 로컬 음성 프로필을 설정해 주세요.",
            "음성을 글로 옮기지 못했어요. 마이크 가까이에서 다시 말해 주세요."];
        for (const [index, error] of failures.entries()) {
            await page.locator("#chat-mic").tap();
            await requestCount(6 + index);
            complete(5 + index, {error});
            await waitForStatus(error);
        }
        const synthesisWarning = "답변을 글로 표시했어요. 한국어 음성 합성 설정을 확인해 주세요.";
        await page.locator("#chat-mic").tap();
        await requestCount(8);
        complete(7, {transcript: "음성 합성 실패 시험", reply: "합성 없이 보이는 답변", warning: synthesisWarning, save: true});
        await waitForStatus(synthesisWarning);
        assert.equal(await page.locator("#chat-turns").getByText("합성 없이 보이는 답변", {exact: true}).count(), 1);
        assert.deepEqual(pageErrors, []);
        console.log("PASS web shell Chromium fixture: full-bleed dock, common themes, light advice, stage actions, chat, voice, IME, 6 viewports");
    } finally {
        for (const resolve of waiters.values()) resolve({reply: "테스트 종료"});
        await context.close();
    }
}

async function checkCandidate(browser) {
    const context = await browser.newContext({viewport: {width: 1280, height: 800}, hasTouch: true});
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const origin = new URL(candidate).origin;
    await context.route("**/*", (route) => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    const capture = (name) => captureDir && page.screenshot({path: path.join(captureDir, `${name}.png`)});
    try {
        if (captureDir) fs.mkdirSync(captureDir, {recursive: true});
        await page.goto(candidate);
        const chat = page.locator("#chat-panel");
        const stage = page.locator("#character-stage .pocket-character-stage");
        await checkInitialDock(page);
        await page.locator("#character-stage [data-stage-status='ready']").waitFor();
        await capture("desktop-home-1280x800");
        await page.locator("#character-choice").selectOption("chiikawa");
        const readyPocket = "#character-stage [data-stage-status='ready'] iframe[data-character='chiikawa']";
        const startingFrame = await page.locator(readyPocket).elementHandle();
        await page.locator("[data-dock-action='rebuild']").tap();
        await page.waitForFunction((previous) => !previous.isConnected, startingFrame);
        await page.locator(readyPocket).waitFor();
        await startingFrame.dispose();
        await page.locator("#open-chat").tap();
        for (const character of ["chiikawa", "hachiware", "usagi"]) {
            await page.locator("#character-choice").selectOption(character);
            const iframe = stage.locator(`iframe[data-character='${character}']`);
            await iframe.waitFor();
            await page.locator("#character-stage [data-stage-status='ready']").waitFor();
            const canvas = iframe.contentFrame().locator("#reference-art");
            await canvas.waitFor();
            const [art, panel] = await Promise.all([iframe.boundingBox(), chat.boundingBox()]);
            assert.ok(art.width > panel.width && art.x + art.width <= panel.x + 1);
            if (character === "usagi") {
                const [touch] = await Promise.all([
                    page.waitForResponse((res) => new URL(res.url()).pathname === "/api/characters/event"), canvas.tap(),
                ]);
                assert.ok(touch.ok());
            }
            await page.locator("#chat-input").fill("안녕");
            const [reply] = await Promise.all([
                page.waitForResponse((res) => new URL(res.url()).pathname === "/api/companion/text"),
                page.locator("#chat-send").tap(),
            ]);
            assert.ok(reply.ok(), JSON.stringify(await reply.json()));
            await page.locator("#chat-turns [data-role='assistant']").waitFor();
            await capture(`chat-${character}-1280x800`);
        }
        await page.locator("[data-dock-tool='study']").tap();
        await page.locator("#study-slot textarea").first().waitFor();
        assert.ok(await stage.isVisible());
        await capture("study-usagi-1280x800");
        await page.locator("#collapse-tools").tap();
        await page.locator("[data-dock-tool='keypad']").tap();
        await page.locator("#tools-slot [data-view='keypad']").waitFor();
        await page.locator("#tools-slot [data-stage-status='ready'] iframe[data-character='usagi']").waitFor();
        assert.ok(await stage.isVisible());
        await capture("keypad-usagi-1280x800");
        await page.locator("#collapse-tools").tap();
        for (const [name, view] of [["games", "keypad"], ["keypad", "keypad"], ["timer", "timer"], ["sensors", "sensors"]]) {
            await page.locator(`[data-dock-tool='${name}']`).tap();
            await page.locator(`#tools-slot [data-view='${view}']`).waitFor();
            if (name === "games") await page.locator("#tools-slot button[data-mode='mole'][aria-pressed='true']").waitFor();
            if (name === "keypad") await page.locator("#tools-slot button[data-mode='piano'][aria-pressed='true']").waitFor();
            if (name === "timer") await page.locator("#tools-slot [data-focus-start]").waitFor();
            await page.locator("#collapse-tools").tap();
        }
        await page.evaluate(() => window.dispatchEvent(new CustomEvent("pocket-pi:light-advice", {
            detail: {message: "주변이 어두워요. 조명을 확인해 주세요."},
        })));
        await page.locator("#light-advice-adjust").tap();
        await page.locator("#tools-slot details[data-calibration][open]").waitFor();
        await page.locator("#collapse-tools").tap();
        const [treeEvent] = await Promise.all([
            page.waitForResponse(response => new URL(response.url()).pathname === "/api/devices/music"),
            page.locator("[data-dock-action='tree-event']").tap(),
        ]);
        assert.ok(treeEvent.ok());
        await page.locator("#open-tools").tap();
        const [treeStop] = await Promise.all([
            page.waitForResponse(response => new URL(response.url()).pathname === "/api/devices/stop"),
            page.locator("[data-stage-action='tree-stop']").tap(),
        ]);
        assert.ok(treeStop.ok());
        await page.locator("[data-dock-action='tree-mode']").tap();
        await page.locator("[data-dock-action='tree-mode'][aria-pressed='true']").waitFor();
        assert.equal(await page.locator("#theme-choice").inputValue(), "evergreen");
        await page.locator("[data-dock-action='snow-globe']").tap();
        await page.locator("[data-dock-action='snow-globe'][aria-pressed='true']").waitFor();
        assert.equal(await page.locator("#theme-choice").inputValue(), "tree");
        await page.locator("#character-choice").selectOption("robot");
        await page.locator("#character-stage iframe[data-character='robot']").waitFor();
        await page.locator("#character-stage [data-stage-status='ready']").waitFor();
        assert.equal(await page.locator("#theme-choice").inputValue(), "tree");
        await page.locator("#open-chat").tap();
        assert.equal(await page.locator("#chat-title").textContent(), "대화 · 우사기");
        await capture("chat-robot-1280x800");
        await page.locator("#character-choice").selectOption("usagi");
        await page.locator("#theme-choice").selectOption("auto");
        await stage.locator("iframe[data-character='usagi']").waitFor();
        await page.locator("#character-stage [data-stage-status='ready']").waitFor();
        for (const [width, height] of [[390, 720], [390, 254]]) {
            await page.setViewportSize({width, height});
            await page.waitForFunction((target) => document.getElementById("desk").getBoundingClientRect().height === target, height);
            const [art, send] = await Promise.all([stage.boundingBox(), page.locator("#chat-send").boundingBox()]);
            assert.ok(art.height >= 56 && send.y + send.height <= height);
            await capture(`chat-usagi-${width}x${height}`);
        }
        assert.deepEqual(errors, []);
        console.log("PASS real candidate Chromium: full-bleed home, dock tools, shared background and main stage, local chat, touch, portrait/short layout");
    } finally {
        await context.close();
    }
}

(async () => {
    const browser = await chromium.launch({executablePath: executablePath || process.env.CHROME_BIN, headless: true});
    try { await (candidate ? checkCandidate(browser) : check(browser)); } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exitCode = 1; });
