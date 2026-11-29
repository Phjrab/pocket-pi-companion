// Optional real-canvas probe. Requires Playwright, Chromium and the reviewed private release.
// Run from software/: node tests/reference_animation_browser.cjs ORIGINAL_ROOT CHROMIUM
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

const [root, executablePath] = process.argv.slice(2);
if (!root || !executablePath) throw Error('Pass ORIGINAL_ROOT and CHROMIUM');
const origin = 'http://127.0.0.1:8123'; // Playwright intercepts all routes in this isolated context.
const software = path.resolve(__dirname,'..');
const compareSource = execFileSync('python3',['-c',
  'from scripts.check_original_ascii_stage import COMPARE; print(COMPARE)'], {cwd:software,encoding:'utf8'});
const readRoutes = `
from pocket_pi.reference_view import ReferenceView
import json, sys
view = ReferenceView(None,sys.argv[1],None,character=sys.argv[2])
print(json.dumps({k:[mime,body.decode(),view._csp(k)] for k,(mime,body) in view._load_routes().items()}))
`;

async function check(browser, character) {
  const routes = JSON.parse(execFileSync('python3',['-c',readRoutes,root,character], {
    cwd:software,encoding:'utf8',maxBuffer:4*1024*1024}));
  const context = await browser.newContext({viewport:{width:960,height:720}});
  try {
    const page = await context.newPage(), errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const state = {character,mood:'idle',animation:true,presentation:'companion',generation:'test',
      active:true,cleaning:false,action:null,actionId:null,inputEpoch:1};
    let polls = 0;
    await context.route('**/*', async route => {
      const url = new URL(route.request().url()), key = url.pathname.slice(1);
      if (url.origin !== origin) return route.abort();
      if (routes[key]) {
        const [contentType,body,csp] = routes[key];
        return route.fulfill({contentType, body, headers:{'content-security-policy':csp}});
      }
      if (key === 'reference-stage/state') {
        polls++;
        return route.fulfill({json:{...state}});
      }
      if (key === 'reference-stage/status') return route.fulfill({json:{ok:true}});
      return route.abort();
    });
    await page.goto(origin+'/reference-stage/index.html');
    await page.waitForFunction(() => window.pocketPiReference?.ready && window.pocketPiReference.frames > 2);
    const sample = () => page.evaluate(() => ({
      frame:pocketReferenceStage.diagnostics().frame, draws:pocketReferenceStage.diagnostics().frames,
      time:pocketPiReference.animationTime, mood:pocketPiReference.mood,
      cadence:pocketPiReference.frameTiming,
    }));
    const trace = [];
    for (const mood of ['idle','think','reply','idle','touch','idle','surprise','sleep','idle','talk']) {
      state.mood = mood;
      await page.waitForFunction(m => pocketPiReference.mood === m, mood);
      const first = await sample();
      await page.waitForFunction(n => pocketReferenceStage.diagnostics().frames >= n+4, first.draws);
      const last = await sample();
      assert.equal(last.frame,72);
      assert.ok(last.time > first.time);
      trace.push([mood,first.draws,last.draws]);
    }
    const beforeResize = await sample();
    await page.setViewportSize({width:590,height:500});
    await page.waitForFunction(n => pocketReferenceStage.diagnostics().frames >= n+3,beforeResize.draws);
    const resized = await sample();
    assert.ok(resized.time > beforeResize.time);
    state.active = false;
    state.inputEpoch++;
    // Observe the inactive poll, then let any submitted frame finish.
    const beforePause = polls;
    await page.waitForFunction(() => !window.pocketPiReference.visible);
    assert.ok(polls > beforePause);
    const paused = await sample();
    await page.waitForTimeout(650);
    assert.equal((await sample()).draws,paused.draws);

    // Compare at the first HUD paint of a second, untouched creator iframe using
    // the independent pixel oracle from check_original_ascii_stage.py.
    await page.evaluate(async character => {
      const original = document.createElement('iframe');
      original.id = 'qa-original';
      const loaded = new Promise(resolve => { original.onload = resolve; });
      original.src = '../reference/'+character+'/index.html?export';
      document.body.appendChild(original);
      await loaded;
      await original.contentDocument.fonts.ready;
    }, character);
    const published = [];
    for (const frame of [72,93,160,235,351]) {
      const mismatch = await page.evaluate(`(async () => {
        const row = await (${compareSource})('source',${frame});
        return row.mismatch;
      })()`);
      assert.equal(mismatch,0);
      published.push([frame,mismatch]);
    }
    await page.evaluate(() => document.getElementById('qa-original').remove());
    const pixels = await page.evaluate(() => {
      const api = pocketReferenceStage, canvas = document.getElementById('reference-art');
      const ctx = canvas.getContext('2d');
      const image = () => ctx.getImageData(0,0,canvas.width,canvas.height).data;
      const diff = (a,b) => {
        let count = 0;
        for (let i=0; i<a.length; i+=4) if (a[i]!==b[i] || a[i+1]!==b[i+1] || a[i+2]!==b[i+2]) count++;
        return count;
      };
      api.renderFrame(72);
      const baseline = image(), pose = api.poseAt(72);
      api.renderFrame(72,pose);
      const neutral = diff(baseline,image());
      api.renderFrame(72,{...pose,eyes:[.22,.22]});
      const eyes = diff(baseline,image());
      api.renderFrame(72,{...pose,mouth:.92});
      const mouth = diff(baseline,image());
      api.renderFrame(72,{...pose,handL:[-.90,.77]});
      const arm = diff(baseline,image());
      api.renderFrame(72);
      return {neutral,eyes,mouth,arm,restored:diff(baseline,image())};
    });
    assert.equal(pixels.neutral,0); assert.equal(pixels.restored,0);
    for (const part of ['eyes','mouth','arm']) assert.ok(pixels[part] > 100,part);
    state.mood = 'idle';
    state.active = true;
    state.inputEpoch++;
    await page.waitForFunction(n => pocketPiReference.visible && pocketPiReference.mood === 'idle'
      && pocketPiReference.frames >= n,1);
    const resumed = await sample();
    assert.ok(resumed.time >= paused.time && resumed.time - paused.time < .5);
    state.action = 'blink'; state.actionId = 123;
    await page.waitForFunction(() => pocketReferenceStage.diagnostics().frame >= 84);
    await page.waitForFunction(() => pocketReferenceStage.diagnostics().frame === 72);
    await page.waitForTimeout(600);
    assert.equal((await sample()).frame,72);
    state.action = state.actionId = null;

    const resources = [];
    if (character === 'chiikawa') {
      const cdp = await context.newCDPSession(page);
      const host = await browser.newBrowserCDPSession();
      await cdp.send('Performance.enable');
      async function measure() {
        const {metrics} = await cdp.send('Performance.getMetrics');
        const {processInfo} = await host.send('SystemInfo.getProcessInfo');
        const renderers = processInfo.filter(p => p.type === 'renderer');
        const rss = renderers.map(p => {
          try { return Number(fs.readFileSync('/proc/'+p.id+'/status','utf8').match(/^VmRSS:\s+(\d+)/m)[1]); }
          catch { return null; }
        });
        return {heap:metrics.find(v => v.name === 'JSHeapUsedSize').value,
          cpu:renderers.reduce((sum,p) => sum+p.cpuTime,0),
          rssKiB:rss.includes(null) ? null : rss.reduce((a,b) => a+b,0), at:performance.now()};
      }
      for (const presentation of ['demo','companion']) {
        state.presentation = presentation;
        await page.waitForFunction(p => pocketPiReference.presentation === p, presentation);
        await page.waitForTimeout(650);
        await cdp.send('HeapProfiler.collectGarbage');
        const first = await sample(), start = await measure();
        await page.waitForTimeout(6000);
        const last = await sample(), end = await measure();
        await cdp.send('HeapProfiler.collectGarbage');
        const retained = await measure();
        resources.push({presentation, seconds:(end.at-start.at)/1000, frames:last.draws-first.draws,
          timing:last.cadence, rendererCpuSeconds:end.cpu-start.cpu,
          rssKiB:[start.rssKiB,end.rssKiB], gcHeapBytes:[start.heap,retained.heap]});
      }
      await host.detach(); await cdp.detach();
    }
    assert.deepEqual(errors,[]);
    return {character,trace,published,pixels,resize:[beforeResize.time,resized.time],polls,resources};
  } finally { await context.close(); }
}

(async () => {
  const browser = await chromium.launch({executablePath,headless:true,chromiumSandbox:true});
  try {
    console.log(browser.version());
    for (const character of ['chiikawa','hachiware','usagi']) console.log(JSON.stringify(await check(browser,character)));
  } finally { await browser.close(); }
})().catch(error => {console.error(error);process.exitCode=1;});
