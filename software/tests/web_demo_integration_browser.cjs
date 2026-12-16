/* Exercise browser controls with Y-only samples through the assembled fake-device API. */
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const {chromium} = require('playwright');

const [origin, output] = process.argv.slice(2);
const url = new URL(origin);
assert.equal(url.protocol, 'http:');
assert.equal(url.hostname, '127.0.0.1');
const tablet = {width: 1280, height: 800};
const small = {width: 390, height: 700};
const generationPaths = /^\/api\/(study\/(solve|follow-up)|companion\/(text|voice))$/;
const delay = (ms) => new Promise(resolve => setTimeout(resolve, ms));

async function run(browser, viewport, screenshots) {
    const context = await browser.newContext({viewport, serviceWorkers: 'block'});
    const page = await context.newPage();
    const attemptedGeneration = [], syntheticSolves = [], external = [], pageErrors = [], captures = [];
    let fakeStudyReady = false;
    page.on('pageerror', error => pageErrors.push(error.message));
    // The capture flow uses the ordinary local app, with Study credentials unset.
    // Simulate an enabled Study endpoint entirely inside Chromium. Block all
    // other generation and off-host requests before they reach the network.
    await context.route('**/*', route => {
        const target = new URL(route.request().url());
        if (target.origin !== url.origin) {
            external.push(target.origin);
            return route.abort();
        }
        if (fakeStudyReady && target.pathname === '/api/study/status') {
            return route.fulfill({json: {ready: true, ocr: false, camera: 'disabled'}});
        }
        if (fakeStudyReady && target.pathname === '/api/study/solve' && route.request().method() === 'POST') {
            const submission = route.request().postDataJSON();
            syntheticSolves.push(submission);
            const answer = '합성 답변 4';
            const scope = {request_id: submission.request_id, problem_id: 'browser-synthetic-problem'};
            const rows = [scope, {...scope, delta: answer}, {...scope, answer, done: true}];
            return route.fulfill({contentType: 'application/x-ndjson', body: rows.map(row => JSON.stringify(row)).join('\n') + '\n'});
        }
        if (generationPaths.test(target.pathname) && route.request().method() === 'POST') {
            attemptedGeneration.push(target.pathname);
            return route.abort();
        }
        return route.continue();
    });

    const ownsInput = () => page.waitForResponse(async response => {
        const query = new URL(response.url());
        return query.pathname === '/api/devices/status' &&
            query.searchParams.get('foreground') === '1' &&
            (await response.json()).owns_input;
    }, {timeout: 8000});
    const inject = async (device_id, type, data) => {
        const response = await context.request.post(`${url.origin}/api/devices/fake`, {data: {device_id, type, data}});
        assert.equal(response.status(), 200, await response.text());
    };
    const axis = y => inject('joystick', 'joystick', {x: null, raw_x: null, y, raw_y: {'-1': 0, 0: 512, 1: 1023}[y]});
    const move = async (y) => { await axis(0); await axis(y); };
    const button = pressed => inject('joystick_button', 'button', {pressed});
    const click = async (hold = 80) => { await button(false); await button(true); await delay(hold); await button(false); };
    const longClick = () => click(710);
    const waitSelected = selector => page.locator(`${selector}[data-joystick-selected]`).waitFor({state: 'visible'});
    const visible = selector => page.locator(selector).waitFor({state: 'visible'});
    const hidden = selector => page.locator(selector).waitFor({state: 'hidden'});
    const text = (selector, expected) => page.waitForFunction(({selector, expected}) =>
        document.querySelector(selector)?.textContent.includes(expected), {selector, expected});
    const original = character => page.waitForFunction(id => {
        const frame = document.querySelector(`#character-stage .pocket-render-layer iframe[data-character="${id}"]`);
        return frame?.contentWindow?.pocketReferenceStage?.diagnostics().frames >= 2 &&
            Boolean(frame.contentDocument?.querySelector('#reference-room img')?.naturalWidth);
    }, character, {timeout: 20000});
    const capture = async (filename) => {
        if (!screenshots || !output) return;
        await page.screenshot({path: path.join(output, filename)});
        captures.push({filename, captured_at: new Date().toISOString(), viewport});
    };

    try {
        await page.goto(url.origin);
        await page.bringToFront();
        await visible('#home-joystick-hint');
        await ownsInput();
        await original('chiikawa');
        await move(-1);
        await original('hachiware');
        await ownsInput();
        await axis(-1); // Remaining tilt must not apply to the newly selected character.
        await ownsInput();
        assert.equal(await page.locator('#character-choice').inputValue(), 'hachiware');
        await move(-1);
        await original('usagi');
        await ownsInput();

        await longClick();
        await waitSelected('[data-quick-chat]');
        await ownsInput();
        await move(-1);
        await waitSelected('#tools-list [data-tool="study"]');
        await move(-1);
        await waitSelected('#tools-list [data-tool="timer"]');
        await capture('joystick-menu.png');
        await click();
        await visible('[data-view="timer"]');
        await text('#tools-joystick-hint', '클릭 시작');
        await ownsInput();
        await move(1);
        await page.waitForFunction(() => document.querySelector('[data-minutes]').value === '6');
        await capture('joystick-timer.png');
        await click();
        await text('#tools-joystick-hint', '클릭 일시정지');
        await ownsInput();
        await click();
        await text('#tools-joystick-hint', '클릭 계속');
        await ownsInput();
        await click();
        await text('#tools-joystick-hint', '클릭 일시정지');
        await ownsInput();
        await longClick();
        await waitSelected('[data-quick-chat]');
        await ownsInput();
        await move(-1);
        await waitSelected('#tools-list [data-tool="study"]');
        await move(-1);
        await waitSelected('#tools-list [data-tool="timer"]');
        await click();
        await text('#tools-joystick-hint', '클릭 일시정지');
        await ownsInput();
        await longClick();
        await waitSelected('[data-quick-chat]');
        await ownsInput();
        await move(-1);
        await waitSelected('#tools-list [data-tool="study"]');
        await click();
        await visible('[data-study="problemText"]');
        await ownsInput();
        await move(-1);
        await move(-1);
        assert.equal(await page.locator('[data-study="solve"]').isDisabled(), true);
        assert.equal(await page.locator('[data-study="solve"][data-joystick-selected]').count(), 0);

        const draft = page.locator('[data-study="problemText"]');
        await draft.fill('합성 조합 검사');
        await draft.dispatchEvent('compositionstart', {data: '검'});
        await text('#tools-joystick-hint', '조이스틱 대기');
        await ownsInput();
        await move(-1);
        await click();
        await ownsInput();
        assert.equal(await draft.inputValue(), '합성 조합 검사');
        await draft.dispatchEvent('compositionend', {data: '검'});
        await page.locator('#tools-title').focus();
        await ownsInput();
        await longClick();
        await waitSelected('[data-quick-chat]');
        await ownsInput();
        await longClick();
        await hidden('#tools-panel');
        await original('usagi');

        fakeStudyReady = true;
        await ownsInput();
        await longClick();
        await waitSelected('[data-quick-chat]');
        await ownsInput();
        await move(-1);
        await waitSelected('#tools-list [data-tool="study"]');
        await click();
        await text('[data-study="setup"]', '외부 API');
        await draft.fill('합성 문제 2+2');
        await page.locator('#tools-title').focus();
        await ownsInput();
        const solve = '[data-study="solve"]';
        assert.equal(await page.locator(solve).isEnabled(), true);
        for (let index = 0; index < 8 && !(await page.locator(`${solve}[data-joystick-selected]`).count()); index++) {
            await move(-1);
            await ownsInput();
        }
        await waitSelected(solve);
        await move(-1);
        await delay(510);
        await axis(-1);
        await ownsInput();
        await waitSelected(solve);
        assert.deepEqual(syntheticSolves, []);
        await click();
        await text('[data-study="answers"]', '합성 답변 4');
        await ownsInput();
        assert.equal(syntheticSolves.length, 1);
        assert.equal(syntheticSolves[0].text, '합성 문제 2+2');
        assert.deepEqual(attemptedGeneration, []);
        assert.deepEqual(external, []);
        assert.deepEqual(pageErrors, []);
        return {viewport, captures, unexpectedGenerationRequests: attemptedGeneration.length, syntheticStudySubmissions: syntheticSolves.length,
            externalRequests: external.length, pageErrors: pageErrors.length};
    } finally {
        await context.close();
    }
}

(async () => {
    if (output) await fs.mkdir(output, {recursive: true});
    const browser = await chromium.launch();
    try {
        const checks = [];
        checks.push(await run(browser, tablet, true));
        checks.push(await run(browser, small, false));
        const report = {browser: browser.version(), mode: 'fake', checks};
        if (output) await fs.writeFile(path.join(output, 'browser-check.json'), `${JSON.stringify(report, null, 2)}\n`);
        console.log(JSON.stringify(report));
    } finally {
        await browser.close();
    }
})().catch(error => {console.error(error); process.exitCode = 1;});
