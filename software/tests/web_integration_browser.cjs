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
        const stage = document.querySelector('#character-stage [data-stage-status]');
        const last = window.m6StageEvents.slice(mark).at(-1);
        if (last?.character_id !== character || last?.status !== status || stage?.dataset.stageStatus !== status) return false;
        const frame = stage.querySelector('iframe');
        if (status === 'unavailable') return !frame;
        const renderer = frame?.contentWindow?.pocketReferenceStage;
        return frame?.dataset.character === character && getComputedStyle(frame).opacity === '1' &&
            renderer?.diagnostics().frames >= 2;
    },
    { character, status, mark }, { timeout: 22000 });
    const main = page.locator('#character-stage iframe');
    assert.equal(await main.count(), options.withOriginals ? 1 : 0);
    if (options.withOriginals) {
        assert.equal(await main.getAttribute('data-character'), character);
        assert.equal(await main.evaluate(node => getComputedStyle(node).opacity), '1');
    }
}

async function bounds(page, panel) {
    const { stage, side, width, height } = await page.evaluate(selector => {
        function box(node) {
            const { x, y, width, height } = node.getBoundingClientRect();
            return { x, y, width, height };
        }
        return { stage: box(document.querySelector('#character-stage')), side: box(document.querySelector(selector)),
            width: innerWidth, height: innerHeight };
    }, panel);
    assert.ok(stage.height >= 80 && stage.width >= 120, 'Character area is too small');
    assert.ok(side.height >= 60 && side.width >= 120, 'Side panel is too small');
    for (const box of [stage, side]) {
        assert.ok(box.x >= -1 && box.y >= -1 && box.x + box.width <= width + 1 &&
            box.y + box.height <= height + 1, 'Stage or panel extends outside the viewport');
    }
    const overlapX = Math.min(stage.x + stage.width, side.x + side.width) - Math.max(stage.x, side.x);
    const overlapY = Math.min(stage.y + stage.height, side.y + side.height) - Math.max(stage.y, side.y);
    assert.ok(overlapX <= 1 || overlapY <= 1, `Panel overlaps the stage in ${width}x${height}`);
    return { stage, panel: side };
}

async function capture(page, label) {
    const mode = options.withOriginals ? 'original' : 'unavailable';
    await page.screenshot({ path: path.join(options.output, `${mode}-${label}.png`) });
}

async function openPanel(page, button) {
    if (page.viewportSize().width < 500) await page.locator(button).tap();
    else await page.locator(button).click();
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
    await bounds(page, '#tools-panel');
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
    await page.locator('[data-tool="keypad"]').click();
    await page.locator('#tools-slot [data-keys] button').first().waitFor();
    await verifyStage(page, 'usagi');
    await bounds(page, '#tools-panel');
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
        await page.evaluate(() => { window.m6MainFrame = document.querySelector('#character-stage iframe'); });
        await page.locator('#open-tools').click();
        await page.locator('[data-tool="study"]').click();
        await page.locator('#study-slot [data-study="setup"]').waitFor();
        await verifyStage(page, character);
        await bounds(page, '#tools-panel');
        await capture(page, `study-${character}`);
        await page.locator('#back-tools').click();
        await page.locator('[data-tool="keypad"]').click();
        await page.locator('#tools-slot [data-keys] button').first().waitFor();
        const performer = page.locator(`#tools-slot [data-stage-status="ready"] iframe[data-character="${character}"]`);
        await performer.waitFor({ timeout: 22000 });
        await verifyStage(page, character);
        await bounds(page, '#tools-panel');
        await capture(page, `keypad-${character}`);
        await page.locator('#collapse-tools').click();
        assert.equal(await page.locator('#tools-slot iframe').count(), 0, 'Closing keypad kept an old frame');
        await verifyStage(page, character);
        assert.ok(await page.evaluate(() => window.m6MainFrame === document.querySelector('#character-stage iframe')),
            'Opening the tools replaced the main frame');
    }
    report.flows.push('candidate-original-character-preserved-in-study-and-keypad');
}

async function verifyCandidateExhibit(page) {
    await page.locator('#open-tools').click();
    await page.locator('[data-tool="exhibit"]').click();
    const exhibit = page.frameLocator('#exhibit-slot iframe');
    const pet = exhibit.locator('#pet');
    const canvas = exhibit.locator('#companion');
    await pet.waitFor();
    for (const [character, label] of [['robot', '로봇'], ['astronaut', '우주인'], ['sprout', '새싹']]) {
        await pet.selectOption(character);
        await exhibit.locator(`#companion[aria-label="${label}"]`).waitFor();
        assert.ok(await canvas.evaluate(node => {
            const context = node.getContext('2d');
            return context.getImageData(0, 0, node.width, node.height).data.some(value => value !== 0);
        }), `Exhibit canvas is empty for ${character}`);
    }
    await exhibit.locator('#scene').selectOption('tree');
    await exhibit.locator('#surface[data-winter][data-scene="tree"]').waitFor();
    await verifyStage(page, 'usagi');
    assert.equal(await page.locator('#character-choice').inputValue(), 'usagi');
    await capture(page, 'desk-mate-exhibit-sprout-tree');
    await page.locator('#collapse-tools').click();
    assert.equal(await page.locator('#exhibit-slot iframe').count(), 0);
    await verifyStage(page, 'usagi');
    report.flows.push('candidate-independent-desk-mate-exhibit');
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
                    document.addEventListener('pocket:stage-status', event => window.m6StageEvents.push(event.detail));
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
                await openPanel(page, '#open-chat');
                const metrics = { viewport, characters: {} };
                for (const character of characters) {
                    const choice = page.locator('#character-choice');
                    if (await choice.inputValue() !== character) await choice.selectOption(character);
                    await verifyStage(page, character);
                    metrics.characters[character] = await bounds(page, '#chat-panel');
                    await capture(page, `${viewport.width}x${viewport.height}-chat-${character}`);
                }
                if (viewport.width === 390) {
                    await page.setViewportSize({ width: 390, height: 420 });
                    await page.locator('#desk[data-short]').waitFor();
                    metrics.keyboardHeightEmulation = await bounds(page, '#chat-panel');
                    const controls = await page.locator('#chat-input, #chat-send').evaluateAll(nodes => nodes.map(node => {
                        const rectangle = node.getBoundingClientRect();
                        return rectangle.width > 0 && rectangle.height > 0 && rectangle.bottom <= innerHeight;
                    }));
                    assert.deepEqual(controls, [true, true], 'Keyboard-height viewport obscures the composer');
                    await capture(page, '390x420-keyboard-viewport');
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
                        await verifyCandidateExhibit(page);
                    } else if (!options.layoutOnly) await verifyTools(page);
                    await verifyPageLifecycle(page);
                }
            } finally {
                await context.close();
            }
        }
        assert.deepEqual(report.blockedOrigins, [], 'Browser attempted a cross-origin request');
        assert.deepEqual(report.blockedActions, [], 'Browser attempted an active-device action on the candidate');
        assert.deepEqual(report.pageErrors, [], 'Uncaught page exception');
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
