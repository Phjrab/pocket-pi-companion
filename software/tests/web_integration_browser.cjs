/* Browser acceptance against a real loopback candidate with synthetic inputs. */
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require('playwright');

const options = JSON.parse(process.argv[2]);
assert.equal(new URL(options.origin).hostname, '127.0.0.1', 'Use the local candidate or its loopback tunnel');
const viewports = [
    { width: 1280, height: 800 }, { width: 800, height: 600 }, { width: 390, height: 700 },
];
const characters = ['chiikawa', 'hachiware', 'usagi'];
const homeCharacters = ['robot', 'astronaut', 'sprout', 'cat', 'rabbit', 'bear', 'penguin'];
const shortcuts = {
    study: '#study-slot [data-study="setup"]',
    keypad: '#tools-slot [data-keys] button',
    games: '#tools-slot [data-keys] button',
    timer: '#tools-slot [data-view="timer"]',
    sensors: '#tools-slot [data-view="sensors"]',
};
const report = { withOriginals: options.withOriginals, browser: null, viewports: [], flows: [],
    requestCounts: {}, blockedOrigins: [], blockedActions: [], pageErrors: [] };

function count(route) {
    return report.requestCounts[route] || 0;
}

async function waitText(locator, text) {
    await locator.filter({ hasText: text }).first().waitFor({ state: 'visible', timeout: 7000 });
}

async function verifyStage(page, character, mark = 0) {
    const status = options.withOriginals ? 'ready' : 'unavailable';
    await page.waitForFunction(({ character, status, mark }) => {
        const stage = document.querySelector('#character-stage .pocket-render-layer [data-stage-status]');
        const last = window.m6StageEvents.slice(mark).at(-1);
        if (last?.character_id !== character || last?.status !== status || stage?.dataset.stageStatus !== status) return false;
        const frame = stage.querySelector('iframe');
        if (status === 'unavailable') return !frame;
        const renderer = frame?.contentWindow?.pocketReferenceStage;
        return frame?.dataset.character === character && getComputedStyle(frame).opacity === '1' &&
            renderer?.diagnostics().frames >= 2;
    },
    { character, status, mark }, { timeout: 22000 });
    const main = page.locator('#character-stage .pocket-render-layer iframe');
    assert.equal(await main.count(), options.withOriginals ? 1 : 0);
    if (options.withOriginals) {
        assert.equal(await main.getAttribute('data-character'), character);
        assert.equal(await main.evaluate(node => getComputedStyle(node).opacity), '1');
    }
}

async function verifyLayout(page, panel = null) {
    const geometry = await page.evaluate(selector => {
        function box(node) {
            const { x, y, width, height } = node.getBoundingClientRect();
            return { x, y, width, height };
        }
        const scene = document.querySelector('.scene');
        const slot = document.querySelector('#character-stage');
        const dock = document.querySelector('.desk-dock');
        const room = slot.querySelector('.pocket-render-layer iframe')?.contentDocument?.querySelector('#reference-room img');
        return { background: box(scene), stage: box(slot), dock: box(dock),
            panel: selector ? box(document.querySelector(selector)) : null,
            hasRoom: Boolean(room?.complete && room.naturalWidth),
            viewport: { width: innerWidth, height: innerHeight } };
    }, panel);
    const { width, height } = geometry.viewport;
    const coversViewport = box => Math.abs(box.x) <= 1 && Math.abs(box.y) <= 1 &&
        Math.abs(box.width - width) <= 1 && Math.abs(box.height - height) <= 1;
    const insideViewport = box => box.width > 0 && box.height > 0 && box.x >= -1 && box.y >= -1 &&
        box.x + box.width <= width + 1 && box.y + box.height <= height + 1;
    assert.ok(coversViewport(geometry.background), `Scene background does not cover ${width}×${height}`);
    if (!panel) assert.ok(coversViewport(geometry.stage), 'Home stage does not fill the viewport');
    assert.ok(insideViewport(geometry.dock), 'Dock is clipped by the viewport');
    if (panel) {
        assert.ok(insideViewport(geometry.panel), 'Open panel is clipped by the viewport');
        assert.ok(insideViewport(geometry.stage), 'Character stage is clipped by the viewport');
    }
    return geometry;
}

async function requireHitTarget(locator) {
    await locator.scrollIntoViewIfNeeded();
    const hit = await locator.evaluate(node => {
        const box = node.getBoundingClientRect();
        return node.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2));
    });
    assert.ok(hit, `Control is covered: ${locator}`);
}

async function verifyCharacterTouch(page, character) {
    if (!options.withOriginals) return null;
    const found = await page.waitForFunction(() => {
        const frame = document.querySelector('#character-stage .pocket-render-layer iframe');
        const inner = frame?.contentDocument;
        const canvas = inner?.querySelector('#reference-art');
        // With the Pocket room image up, the original renderer paints transparent
        // pixels behind the character. Choose a visible, opaque pixel of its art.
        if (!canvas || !inner.querySelector('#reference-room img')?.naturalWidth) return null;
        const frameBox = frame.getBoundingClientRect(), canvasBox = canvas.getBoundingClientRect();
        const scale = Math.min(canvasBox.width / canvas.width, canvasBox.height / canvas.height);
        const left = canvasBox.left + (canvasBox.width - canvas.width * scale) / 2;
        const top = canvasBox.top + (canvasBox.height - canvas.height * scale) / 2;
        const rendered = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
        for (let y = Math.ceil(canvas.height / 4); y < canvas.height * .85; y += 19) {
            for (let x = Math.ceil(canvas.width / 4); x < canvas.width * .75; x += 19) {
                const pixel = (y * canvas.width + x) * 4;
                if (rendered[pixel + 3] < 240 || Math.max(...rendered.subarray(pixel, pixel + 3)) < 65) continue;
                const innerX = left + x * scale, innerY = top + y * scale;
                const pageX = frameBox.left + innerX, pageY = frameBox.top + innerY;
                if (inner.elementFromPoint(innerX, innerY) === canvas && document.elementFromPoint(pageX, pageY) === frame) {
                    return { x: pageX, y: pageY };
                }
            }
        }
        return null;
    }, null, { timeout: 9000 });
    const point = await found.jsonValue();
    const result = page.waitForResponse(response => {
        const { pathname } = new URL(response.url());
        return pathname === '/api/characters/event' && response.request().method() === 'POST';
    }, { timeout: 8000 });
    if (page.viewportSize().width < 500) await page.touchscreen.tap(point.x, point.y);
    else await page.mouse.click(point.x, point.y);
    const response = await result;
    assert.equal(response.request().postDataJSON().character_id, character);
    assert.equal(response.status(), 200, `Visible character did not accept touch in ${page.viewportSize().width}px viewport`);
    return point;
}

async function capture(page, label) {
    const mode = options.withOriginals ? 'original' : 'unavailable';
    await page.screenshot({ path: path.join(options.output, `${mode}-${label}.png`) });
}

async function openPanel(page, button) {
    if (page.viewportSize().width < 500) await page.locator(button).tap();
    else await page.locator(button).click();
}

async function verifyDock(page) {
    const menu = page.locator('#tools-panel');
    await requireHitTarget(page.locator('#open-tools'));
    await requireHitTarget(page.locator('#open-chat'));
    const opened = [];
    for (const [name, content] of Object.entries(shortcuts)) {
        // The games shortcut selects a keypad mode with a device POST when opened.
        if (name === 'games' && options.layoutOnly) continue;
        await menu.waitFor({ state: 'hidden' });
        const shortcut = `[data-dock-tool="${name}"]`;
        await requireHitTarget(page.locator(shortcut));
        await openPanel(page, shortcut);
        await page.locator(content).first().waitFor();
        await verifyLayout(page, '#tools-panel');
        await openPanel(page, '#open-tools');
        await menu.waitFor({ state: 'hidden' });
        opened.push(name);
    }
    await openPanel(page, '#open-tools');
    for (const name of ['study', 'timer', 'calculator', 'keypad', 'games', 'drawing', 'music', 'sensors']) {
        await requireHitTarget(page.locator(`#tools-list [data-tool="${name}"]`));
    }
    await openPanel(page, '#open-tools');
    await menu.waitFor({ state: 'hidden' });
    return opened;
}

async function verifyStudyTouch(page, character) {
    await openPanel(page, '#open-tools');
    await page.locator('#tools-list [data-tool="study"]').click();
    await page.locator('#study-slot [data-study="setup"]').waitFor();
    const geometry = await verifyLayout(page, '#tools-panel');
    const touch = await verifyCharacterTouch(page, character);
    await openPanel(page, '#open-tools');
    return { geometry, touch };
}

async function verifyAutomaticTheme(page) {
    const chooser = page.locator('#theme-choice');
    const deck = page.locator('#desk');
    const initial = await page.evaluate(() => fetch('/api/state').then(response => response.json()));
    const periods = ['morning', 'day', 'evening'];
    assert.ok(periods.includes(initial.local_period), 'Invalid local background period');
    if (!options.layoutOnly) {
        assert.equal(initial.theme, 'auto', 'Fresh session does not default to automatic background');
        assert.equal(await chooser.inputValue(), 'auto');
    }
    if (initial.theme === 'auto') await page.locator(`#desk[data-theme="${initial.local_period}"]`).waitFor();
    const simulate = !options.layoutOnly && page.viewportSize().width === 1280;
    const poll = () => page.waitForResponse(response => new URL(response.url()).pathname === '/api/state' &&
        response.request().method() === 'GET');
    async function setHour(hour) {
        const set = await page.evaluate(hour => fetch('/__m6/clock', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ hour }),
        }).then(response => response.ok), hour);
        assert.ok(set, 'Fixture clock rejected the simulated hour');
    }
    if (simulate) {
        for (const [period, hour] of [['morning', 7], ['day', 13], ['evening', 20]]) {
            await setHour(hour);
            await page.locator(`#desk[data-theme="${period}"]`).waitFor();
        }
    }
    if (await chooser.inputValue() !== 'attic') await chooser.selectOption('attic');
    await page.locator('#desk[data-theme="attic"]').waitFor();
    if (simulate) await setHour(7);
    const fresh = await (await poll()).json();
    assert.equal(fresh.theme, 'attic');
    if (simulate) assert.equal(fresh.local_period, 'morning');
    assert.equal(await chooser.inputValue(), 'attic');
    assert.equal(await deck.getAttribute('data-theme'), 'attic', 'Automatic period overrode a fixed background');
    return initial.local_period;
}

async function verifyRoomImage(page) {
    if (!options.withOriginals) return;
    await page.waitForFunction(() => {
        const frame = document.querySelector('#character-stage .pocket-render-layer iframe');
        const image = frame?.contentDocument?.querySelector('#reference-room img[data-theme="attic"]');
        if (!image?.complete || !image.naturalWidth) return false;
        const box = image.getBoundingClientRect();
        return Math.abs(box.x) <= 1 && Math.abs(box.y) <= 1 &&
            Math.abs(box.width - innerWidth) <= 1 && Math.abs(box.height - innerHeight) <= 1;
    });
}

async function verifyNoSimulationLightAdvice(page) {
    const notice = page.locator('#light-advice');
    assert.equal(await notice.count(), 1);
    assert.equal(await notice.isVisible(), false, 'An absent sensor triggered the lighting warning');
    if (options.layoutOnly) return;
    const modes = await page.evaluate(async () => {
        for (let index = 0; index < 4; index += 1) {
            const response = await fetch('/api/devices/fake', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ device_id: 'adc', type: 'light_relative', data: { percent: 2, raw: 20 } }),
            });
            if (!response.ok) throw new Error('Simulated dim sample was rejected');
            await new Promise(resolve => setTimeout(resolve, 420));
        }
        const response = await fetch('/api/devices/status');
        const data = await response.json();
        return [data.mode, data.readings.adc?.source];
    });
    assert.deepEqual(modes, ['fake', 'simulation']);
    assert.equal(await notice.isVisible(), false, 'Simulated dim samples triggered the lighting warning');
    assert.equal(count('/api/devices/led'), 0, 'Lighting advice activated LED output');
    report.flows.push('absent-and-simulated-light-do-not-trigger-advice');
}

async function verifyChatInput(page) {
    const input = page.locator('#chat-input');
    const textPath = '/api/companion/text', cancelPath = '/api/companion/cancel';
    const before = count(textPath), beforeCancel = count(cancelPath), beforeTouch = count('/api/characters/event');
    await input.fill('합성 초안');
    await input.press('Space');
    await input.press('Shift+Enter');
    await page.keyboard.insertText('다음 줄');
    const draft = '합성 초안 \n다음 줄';
    assert.equal(await input.inputValue(), draft);
    await input.dispatchEvent('compositionstart');
    await input.dispatchEvent('keydown', { key: 'Enter', isComposing: true, keyCode: 229, cancelable: true });
    await input.dispatchEvent('compositionend');
    await input.dispatchEvent('keydown', { key: 'Enter', cancelable: true });
    await input.dispatchEvent('keyup', { key: 'Enter' });
    await input.press('Tab');
    assert.equal(await input.inputValue(), draft, 'Composition key changed the draft');
    assert.equal(count(textPath), before, 'IME confirmation or Shift+Enter submitted a request');
    assert.equal(count('/api/characters/event'), beforeTouch, 'Chat keystroke reached the stage');
    await page.locator('#collapse-chat').click();
    await page.locator('#chat-panel').waitFor({ state: 'hidden' });
    await page.locator('#open-chat').click();
    assert.equal(await input.inputValue(), draft, 'Folding the panel cleared the draft');

    await input.fill(options.delayedPrompt);
    const pending = page.waitForRequest(request => new URL(request.url()).pathname === textPath);
    await input.press('Enter');
    await pending;
    await input.press('Enter');
    await page.locator('#collapse-chat').click();
    await page.locator('#chat-panel').waitFor({ state: 'hidden' });
    await page.locator('#open-chat').click();
    await waitText(page.locator('#chat-turns [data-role="assistant"]'), options.localReply);
    assert.equal(count(textPath), before + 1, 'Repeated Enter sent a duplicate');
    assert.equal(count(cancelPath), beforeCancel, 'Folding sent a cancellation');
    assert.equal(await page.locator('#chat-turns [data-role="assistant"]').count(), 1);
    report.flows.push('chat-composition-draft-repeat-enter-fold');
}

async function verifyTools(page) {
    const study = name => page.locator(`#study-slot [data-study="${name}"]`);
    await page.waitForResponse(response => new URL(response.url()).pathname === '/api/devices/status' && response.ok());
    await page.evaluate(async () => {
        for (const pressed of [false, false, true, true]) {
            const response = await fetch('/api/devices/fake', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ device_id: 'question_button', type: 'button', data: { pressed } }),
            });
            if (!response.ok) throw new Error('Fake question button failed');
            await new Promise(resolve => setTimeout(resolve, 70));
        }
    });
    await study('camera').waitFor();
    await verifyStage(page, 'usagi');
    await verifyLayout(page, '#tools-panel');
    await capture(page, 'study-usagi');
    await study('source').selectOption('server');
    await study('auto').check();
    await study('camera').click();
    await study('photo').waitFor({ state: 'visible', timeout: 10000 });
    await study('ocr').click();
    await page.waitForFunction(() => document.querySelector('[data-study="problemText"]').value.includes('합성 OCR'));
    assert.equal(count('/api/study/solve'), 0, 'Camera, auto-capture, or OCR submitted a problem');
    assert.equal(count('/api/study/follow-up'), 0);
    assert.ok(count('/api/study/camera/frame') > 1);
    await study('solve').evaluate(button => { button.click(); button.click(); });
    await waitText(study('answers'), '합성 풀이입니다.');
    assert.equal(count('/api/study/solve'), 1, 'Double submit reached the server');
    await study('followText').fill('합성 후속 질문');
    await study('follow').click();
    await waitText(study('answers'), '합성 후속 질문');
    assert.equal(count('/api/study/follow-up'), 1);
    await page.locator('#back-tools').click();
    await page.locator('#tools-list [data-tool="keypad"]').click();
    await page.locator('#tools-slot [data-keys] button').first().waitFor();
    await verifyStage(page, 'usagi');
    await verifyLayout(page, '#tools-panel');
    if (options.withOriginals) {
        const extra = page.locator('#tools-slot iframe[data-character]');
        if (await page.locator('#tools-slot .pocket-character-stage').count()) {
            await extra.waitFor();
            assert.equal(await extra.getAttribute('data-character'), 'usagi');
        }
    }
    await capture(page, 'keypad-usagi');
    await page.locator('#collapse-tools').click();
    assert.equal(await page.locator('#tools-slot iframe').count(), 0, 'Closing keypad kept an old frame');
    await verifyStage(page, 'usagi');
    assert.ok(count('/api/study/camera/stop') >= 1, 'Camera was not released');
    const frames = count('/api/study/camera/frame');
    await page.waitForTimeout(600);
    assert.equal(count('/api/study/camera/frame'), frames, 'Closed camera is still polling');
    report.flows.push('fake-question-button-automatic-capture-ocr-explicit-study-keypad-camera-release');
}

async function verifyPageLifecycle(page) {
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide', { persisted: true })));
    assert.equal(await page.locator('#character-stage .pocket-character-stage').count(), 0);
    const paused = count('/api/state');
    await page.waitForTimeout(950);
    assert.equal(count('/api/state'), paused, 'Suspended page continued state polling');
    const mark = await page.evaluate(() => window.m6StageEvents.length);
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
    await verifyStage(page, 'usagi', mark);
    report.flows.push('pagehide-retires-stage-and-stops-state-polling-pageshow-resumes');
}

async function verifyCandidateChat(page) {
    const input = page.locator('#chat-input');
    await input.fill('합성 검증 초안');
    await page.locator('#collapse-chat').click();
    await page.locator('#open-chat').click();
    assert.equal(await input.inputValue(), '합성 검증 초안');
    await input.fill('삼각형의 세 각의 합이 180도인 이유를 설명해 줘.');
    const path = '/api/companion/text';
    const response = page.waitForResponse(result => new URL(result.url()).pathname === path, { timeout: 95000 });
    await input.press('Enter');
    const result = await response;
    assert.equal(result.status(), 200, 'Candidate local text reply failed');
    const body = await result.json();
    assert.equal(typeof body.reply, 'string');
    assert.ok(body.reply.trim());
    await waitText(page.locator('#chat-turns [data-role="assistant"]'), body.reply);
    assert.equal(count(path), 1);
    report.flows.push('candidate-fold-and-one-synthetic-text-reply');
}

async function verifyCandidateTools(page) {
    for (const character of characters) {
        const choice = page.locator('#character-choice');
        if (await choice.inputValue() !== character) await choice.selectOption(character);
        await verifyStage(page, character);
        await page.evaluate(() => {
            window.m6MainFrame = document.querySelector('#character-stage .pocket-render-layer iframe');
        });
        await page.locator('#open-tools').click();
        await page.locator('#tools-list [data-tool="study"]').click();
        await page.locator('#study-slot [data-study="setup"]').waitFor();
        await verifyStage(page, character);
        await verifyLayout(page, '#tools-panel');
        await capture(page, `study-${character}`);
        await page.locator('#back-tools').click();
        await page.locator('#tools-list [data-tool="keypad"]').click();
        await page.locator('#tools-slot [data-keys] button').first().waitFor();
        const performer = page.locator(`#tools-slot [data-stage-status="ready"] iframe[data-character="${character}"]`);
        await performer.waitFor({ timeout: 22000 });
        await verifyStage(page, character);
        await verifyLayout(page, '#tools-panel');
        await capture(page, `keypad-${character}`);
        await page.locator('#collapse-tools').click();
        assert.equal(await page.locator('#tools-slot iframe').count(), 0, 'Closing keypad kept an old frame');
        await verifyStage(page, character);
        assert.ok(await page.evaluate(() => window.m6MainFrame ===
            document.querySelector('#character-stage .pocket-render-layer iframe')),
            'Opening the tools replaced the main frame');
    }
    report.flows.push('candidate-original-character-preserved-in-study-and-keypad');
}

async function verifyHomeCharacters(page) {
    const choice = page.locator('#character-choice');
    const toolsBefore = count('/api/devices/music');
    for (const character of homeCharacters) {
        const changed = page.waitForResponse(response => new URL(response.url()).pathname === '/api/state' &&
            response.request().method() === 'POST');
        await choice.selectOption(character);
        const response = await changed;
        assert.equal(response.status(), 200);
        const state = await response.json();
        assert.equal(state.stage_character, character);
        assert.equal(state.character_id, 'usagi');
        await verifyHomeArt(page, character);
    }
    await openPanel(page, '#open-chat');
    await page.locator('#chat-input').waitFor();
    await verifyHomeArt(page, 'penguin');
    await openPanel(page, '#open-tools');
    await page.locator('#tools-list [data-tool="study"]').waitFor();
    await verifyHomeArt(page, 'penguin');
    await openPanel(page, '#open-tools');
    for (const action of ['tree-mode', 'tree-event', 'snow-globe', 'rebuild']) {
        await requireHitTarget(page.locator(`[data-dock-action="${action}"]`));
    }
    assert.equal(await page.locator('[data-tool="exhibit"], #exhibit-slot').count(), 0);
    assert.equal(count('/api/devices/music'), toolsBefore, 'Home character selection started device output');
    await choice.selectOption('usagi');
    await verifyStage(page, 'usagi');
    report.flows.push('home-stage-seven-desk-mate-characters-and-pocket-return');
}

async function verifyHomeArt(page, character) {
    const stage = page.locator('#character-stage');
    await page.waitForFunction(expected => {
        const room = document.querySelector('#character-stage iframe[src*="desk-mate-exhibit"]')?.contentDocument;
        const surface = room?.querySelector('#surface');
        if (!surface || surface.hidden || surface.dataset.pet !== expected) return false;
        const canvas = room.querySelector('#companion'), text = room.querySelector('#text-art');
        if (['robot', 'astronaut', 'sprout'].includes(expected)) {
            return !canvas.hidden && text.hidden && canvas.getContext('2d')
                .getImageData(0, 0, canvas.width, canvas.height).data.some((value, index) => index % 4 === 3 && value > 0);
        }
        return canvas.hidden && !text.hidden && text.textContent.trim().length > 0;
    }, character);
    assert.equal(await stage.locator('.pocket-render-layer iframe').count(), 0,
        'Pocket iframe remained behind the Desk Mate character');
}

async function verifyWinterScenes(page, viewport) {
    if (!options.withOriginals) return [];
    const choice = page.locator('#character-choice');
    const theme = page.locator('#theme-choice');
    const measurements = [];
    for (const character of characters) {
        if (await choice.inputValue() !== character) await choice.selectOption(character);
        for (const background of ['evergreen', 'tree']) {
            await theme.selectOption(background);
            await verifyStage(page, character);
            const found = await page.waitForFunction(({ character, background }) => {
                const slot = document.querySelector('#character-stage');
                const frame = slot.querySelector(`.pocket-render-layer iframe[data-character="${character}"]`);
                const scene = slot.querySelector('iframe[src*="desk-mate-exhibit"]');
                const room = scene?.contentDocument;
                const surface = room?.querySelector(`#surface[data-scene="${background}"][data-winter]`);
                if (!surface || surface.hidden || room.querySelector('#winter').hidden ||
                    !frame?.closest('[data-season-seat]')) return null;
                const original = frame.contentDocument;
                const art = original?.querySelector('#reference-art');
                if (!original?.documentElement.hasAttribute('data-composite') ||
                    !original.querySelector('#reference-room img')?.naturalWidth || !art) return null;
                const box = frame.getBoundingClientRect(), sceneBox = scene.getBoundingClientRect();
                const grid = room.querySelector('#grid').getBoundingClientRect();
                const gridX = sceneBox.left + grid.left, gridY = sceneBox.top + grid.top;
                return { frame: [box.x, box.y, box.width, box.height],
                    grid: [grid.width, grid.height],
                    seat: [(box.left + box.width / 2 - gridX) * 96 / grid.width,
                        (box.bottom - gridY) * 62 / grid.height, box.width * 96 / grid.width],
                    canvas: [art.width, art.height],
                    canvasCornerAlpha: art.getContext('2d').getImageData(0, 0, 1, 1).data[3],
                    originalBackground: frame.contentWindow.getComputedStyle(original.body).backgroundColor,
                    deskMateActorVisible: !room.querySelector('#companion').hidden || !room.querySelector('#text-art').hidden,
                    originalCount: slot.querySelectorAll('.pocket-render-layer iframe').length };
            }, { character, background });
            const measured = await found.jsonValue();
            assert.equal(measured.originalCount, 1, 'Winter stage mounted multiple original characters');
            assert.equal(measured.deskMateActorVisible, false, 'A Desk Mate character overlaps the Pocket original');
            assert.deepEqual(measured.canvas, [1080, 1152]);
            assert.equal(measured.canvasCornerAlpha, 0, 'Original winter canvas has an opaque backing card');
            assert.equal(measured.originalBackground, 'rgba(0, 0, 0, 0)', 'Original winter frame has a solid backdrop');
            const [x, y, width] = measured.seat;
            // Desk Mate's scene cells. The globe has a fixed center seat. The evergreen
            // seat is to the right of the trunk and moves slightly with its rotation.
            const seated = background === 'tree'
                ? Math.abs(x - 48) <= .5 && Math.abs(y - 49) <= .5 && Math.abs(width - 32) <= .5
                : x >= 67 && x <= 79 && y >= 51 && y <= 53 && width >= 29 && width <= 33;
            assert.ok(seated, `Original renderer is displaced from ${background} anchor for ${character}: ${JSON.stringify(measured)}`);
            measurements.push({ character, background, ...measured });
            await capture(page, `${viewport.width}x${viewport.height}-winter-${background}-${character}`);
        }
    }
    await theme.selectOption('attic');
    await page.locator('#desk[data-theme="attic"]').waitFor();
    await verifyStage(page, 'usagi');
    await verifyRoomImage(page);
    return measurements;
}

async function run() {
    const browser = await chromium.launch(options.channel === 'chromium' ? {} : { channel: options.channel });
    report.browser = browser.version();
    try {
        for (const viewport of viewports) {
            const context = await browser.newContext({ viewport, hasTouch: viewport.width < 500, serviceWorkers: 'block' });
            try {
                await context.route('**/*', async route => {
                    const request = route.request();
                    const url = new URL(request.url());
                    if (url.origin !== options.origin && !['blob:', 'data:'].includes(url.protocol)) {
                        report.blockedOrigins.push(url.origin);
                        return route.abort();
                    }
                    const safeStudyRead = options.candidateTools && request.method() === 'GET' &&
                        url.pathname === '/api/study/status';
                    if (options.layoutOnly && ((url.pathname.startsWith('/api/study/') && !safeStudyRead) ||
                            url.pathname === '/api/companion/voice' ||
                            (url.pathname.startsWith('/api/devices/') && request.method() !== 'GET'))) {
                        report.blockedActions.push(url.pathname);
                        return route.abort();
                    }
                    await route.continue();
                });
                await context.addInitScript(() => {
                    window.m6StageEvents = [];
                    document.addEventListener('pocket:stage-status', event => {
                        if (event.target.closest('#character-stage')) window.m6StageEvents.push(event.detail);
                    });
                });
                const page = await context.newPage();
                page.setDefaultTimeout(8500);
                page.on('pageerror', error => report.pageErrors.push(error.message));
                page.on('request', request => {
                    const url = new URL(request.url());
                    if (url.origin === options.origin && url.pathname.startsWith('/api/')) {
                        report.requestCounts[url.pathname] = count(url.pathname) + 1;
                    }
                });
                await page.goto(options.origin, { waitUntil: 'domcontentloaded' });
                await page.waitForFunction(() => !document.querySelector('#character-choice').disabled);
                const start = await page.locator('#character-choice').inputValue();
                const canOpenTools = !options.layoutOnly || options.candidateTools;
                await verifyStage(page, start);
                const metrics = { viewport, home: await verifyLayout(page), characters: {} };
                metrics.localPeriod = await verifyAutomaticTheme(page);
                await verifyRoomImage(page);
                await capture(page, `${viewport.width}x${viewport.height}-home`);
                if (viewport.width === 1280) await verifyNoSimulationLightAdvice(page);
                if (canOpenTools) metrics.shortcuts = await verifyDock(page);
                await openPanel(page, '#open-chat');
                for (const character of characters) {
                    const choice = page.locator('#character-choice');
                    if (await choice.inputValue() !== character) await choice.selectOption(character);
                    await verifyStage(page, character);
                    metrics.characters[character] = await verifyLayout(page, '#chat-panel');
                    await capture(page, `${viewport.width}x${viewport.height}-chat-${character}`);
                }
                metrics.chatTouch = await verifyCharacterTouch(page, 'usagi');
                if (canOpenTools) {
                    metrics.study = await verifyStudyTouch(page, 'usagi');
                    await openPanel(page, '#open-chat');
                }
                if (viewport.width === 390) {
                    metrics.keyboardHeightEmulation = {};
                    for (const height of [420, 254]) {
                        await page.setViewportSize({ width: 390, height });
                        await page.locator(height < 300 ? '#desk[data-tiny]' : '#desk[data-short]').waitFor();
                        const compact = { chat: await verifyLayout(page, '#chat-panel') };
                        const controls = await page.locator('#chat-input, #chat-send').evaluateAll(nodes => nodes.map(node => {
                            const rectangle = node.getBoundingClientRect();
                            return rectangle.width > 0 && rectangle.height > 0 && rectangle.bottom <= innerHeight;
                        }));
                        assert.deepEqual(controls, [true, true], 'Keyboard-height viewport obscures the composer');
                        await capture(page, `390x${height}-keyboard-viewport`);
                        compact.chatTouch = await verifyCharacterTouch(page, 'usagi');
                        if (canOpenTools) {
                            compact.study = await verifyStudyTouch(page, 'usagi');
                            await openPanel(page, '#open-chat');
                        }
                        metrics.keyboardHeightEmulation[height] = compact;
                    }
                    await page.setViewportSize(viewport);
                    await page.locator('#desk[data-short]').waitFor({ state: 'detached' });
                }
                report.viewports.push(metrics);
                if (viewport.width === 1280) {
                    await page.locator('#character-choice').selectOption('chiikawa');
                    await verifyStage(page, 'chiikawa');
                    if (options.layoutOnly) await verifyCandidateChat(page);
                    else await verifyChatInput(page);
                    await page.locator('#character-choice').selectOption('usagi');
                    await verifyStage(page, 'usagi');
                    if (options.candidateTools) {
                        await verifyCandidateTools(page);
                    } else if (!options.layoutOnly) await verifyTools(page);
                    else await openPanel(page, '#open-chat');
                    await verifyHomeCharacters(page);
                }
                if (await page.locator('#chat-panel').isVisible()) await openPanel(page, '#open-chat');
                metrics.winter = await verifyWinterScenes(page, viewport);
                if (viewport.width === 1280) await verifyPageLifecycle(page);
            } finally {
                await context.close();
            }
        }
        assert.deepEqual(report.blockedOrigins, [], 'Browser attempted a cross-origin request');
        assert.deepEqual(report.blockedActions, [], 'Browser attempted an active-device action on the candidate');
        assert.deepEqual(report.pageErrors, [], 'Uncaught page exception');
        assert.equal(count('/api/devices/music') + count('/api/devices/led'), 0,
            'Home selection or navigation started device output');
        report.passed = true;
    } finally {
        await browser.close();
    }
}

(async () => {
    try {
        await run();
    } catch (error) {
        report.passed = false;
        report.failure = String(error);
        console.error(error);
        process.exitCode = 1;
    } finally {
        await fs.writeFile(path.join(options.output, 'browser-result.json'), JSON.stringify(report, null, 2) + '\n');
    }
})();
