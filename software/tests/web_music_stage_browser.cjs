/* Run against a dedicated fake/no-device Pocket Pi Flask instance. */
const assert = require("node:assert/strict");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

(async () => {
    const origin = process.argv[2];
    assert.ok(origin && /^http:\/\/127\.0\.0\.1:\d+\/?$/.test(origin), "Pass a dedicated loopback test server");
    const browser = await chromium.launch({executablePath: process.env.CHROME_BIN, headless: true});
    try {
        const page = await browser.newPage({viewport: {width:1280,height:720}});
        const errors = [];
        page.on("pageerror", error => errors.push(error.message));
        await page.goto(origin, {waitUntil:"domcontentloaded"});
        await page.locator("#open-tools").click();
        await page.getByRole("button", {name:"음악 · 미니 무대",exact:true}).click();
        const stage = page.locator("[data-music-stage]");
        assert.equal(await stage.isVisible(),false,"stage opens only after successful playback");
        await page.locator("[data-song]").selectOption("mini-stage-demo");
        const request = page.waitForResponse(r => r.url().endsWith("/api/devices/music"));
        await page.getByRole("button", {name:"재생",exact:true}).click();
        assert.ok((await request).ok(), "demo track accepted by actual Flask route");
        await stage.waitFor({state:"visible"});
        assert.equal(await stage.evaluate(el => Boolean(el.closest("main .scene"))), true);
        await page.waitForFunction(() => document.querySelector("[data-music-progress]").value > 150);
        assert.match(await page.locator("[data-music-title]").textContent(), /별빛 무대/);
        if (process.env.POCKET_STAGE_SCREENSHOT) await page.screenshot({path:process.env.POCKET_STAGE_SCREENSHOT});
        const stop = page.waitForResponse(r => r.url().endsWith("/api/devices/stop"));
        await page.getByRole("button", {name:"정지",exact:true}).click();
        assert.ok((await stop).ok());
        await stage.waitFor({state:"hidden"});
        for (const key of ["hitorigoto", "pajama"]) {
            await page.locator("[data-song]").selectOption(key);
            const submitted = page.waitForResponse(r => r.url().endsWith("/api/devices/music"));
            await page.locator("[data-music]").click();
            assert.ok((await submitted).ok());
            await stage.waitFor({state:"visible"});
            assert.equal(await page.locator("[data-music-ascii]").isVisible(), key === "hitorigoto");
            await page.locator("[data-stop]").click();
            await stage.waitFor({state:"hidden"});
        }
        await page.locator("[data-song]").selectOption("score");
        const upload = page.locator("[data-music-score]");
        await upload.setInputFiles({name:"invalid.json", mimeType:"application/json", buffer:Buffer.from('{"title":"invalid","notes":[[120,200]]}')});
        await page.getByRole("button", {name:"재생",exact:true}).click();
        await page.locator(".tool-error[data-error]").waitFor({state:"visible"});
        const notes = Array.from({length:64},(_,i)=>[i % 8 ? 60+i%12 : 0,55]);
        await upload.setInputFiles({name:"original-test.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify({title:"테스트용 원곡",notes}))});
        const custom = page.waitForResponse(r => r.url().endsWith("/api/devices/music"));
        await page.getByRole("button", {name:"재생",exact:true}).click();
        const result = await custom;
        assert.ok(result.ok(), "score longer than the quick-melody limit accepted");
        const score = (await result.json()).notes;
        assert.deepEqual(score,notes);
        await page.waitForFunction(() => document.querySelector("[data-music-title]").textContent === "테스트용 원곡");
        await stage.waitFor({state:"hidden", timeout:10000});
        assert.equal(await page.locator("[data-music-progress]").evaluate(el=>el.value), 3520);
        await page.locator("#back-tools").click();
        assert.equal(await stage.isVisible(),false);
        assert.equal(await stage.locator("iframe").count(),0);
        assert.deepEqual(errors,[]);
        console.log("Pocket Pi mini stage: demo, stop, score error/import, finish, exit passed");
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
