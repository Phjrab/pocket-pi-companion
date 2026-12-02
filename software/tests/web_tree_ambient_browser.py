"""Verify LDR palettes in the served evergreen canvas with the original character mounted."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from werkzeug.serving import make_server, WSGIRequestHandler

from test_web_characters import make_app

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_original_ascii_stage import browser
from measure_demo_performance import wait_until


PAGE = """<!doctype html><html data-ambient="bright"><meta charset="utf-8">
<style>html, body, #stage { width: 100%; height: 100%; margin: 0; }</style>
<main id="stage"></main>
<script type="module">
import {mountStage} from '/static/characters/stage.mjs';
const slot = document.getElementById('stage');
const stage = mountStage(slot);
let state = await fetch('/test/state').then(response => response.json());
const frame = () => slot.querySelector('.desk-render-layer iframe');
const portrait = () => slot.querySelector('.pocket-render-layer iframe');
const surface = () => frame()?.contentDocument?.getElementById('surface');
const canvas = () => frame().contentDocument.getElementById('winter');
const view = () => canvas().getContext('2d');
const ready = name => surface()?.dataset.scene === name && !surface().hidden &&
    portrait()?.parentElement.dataset.stageStatus === 'ready';
let original, exhibit, baseline, paints = 0, layouts = 0;
window.qa = {
    ready,
    change(fields) { state = {...state, ...fields}; stage.update(state); return true; },
    theme(name) { return qa.change({theme: name, animation: false}); },
    portraitMood() { return portrait()?.contentWindow?.pocketPiReference?.mood ?? null; },
    petMood() { return surface()?.dataset.petMood ?? null; },
    petPixels() {
        const model = frame().contentDocument.getElementById('companion');
        return {paint: model.toDataURL(), filter: getComputedStyle(model).filter};
    },
    petText() { return frame().contentDocument.querySelector('#text-art pre').textContent; },
    level(level) {
        if (level === null) delete document.documentElement.dataset.ambient;
        else document.documentElement.dataset.ambient = level;
        window.dispatchEvent(new CustomEvent('pocket-pi:ambient', {detail: {level}}));
        return true;
    },
    forge() {
        const target = frame().contentWindow;
        for (const [origin, source] of [['https://other.invalid', window], [location.origin, target]]) {
            target.dispatchEvent(new MessageEvent('message', {origin, source,
                data: {protocol: 'pocket-pi-desk-mate-exhibit', type: 'ambient', level: 'dark'}}));
        }
        return true;
    },
    async settle() { for (let i = 0; i < 3; i++) await new Promise(requestAnimationFrame); return true; },
    watch() {
        original = portrait(); exhibit = frame();
        const ctx = view();
        const clear = ctx.clearRect.bind(ctx);
        ctx.clearRect = (...args) => { paints++; clear(...args); };
        window.addEventListener('message', event => {
            if (event.source === exhibit.contentWindow && event.data?.type === 'layout') layouts++;
        });
        return true;
    },
    counts() { return {paints, layouts, sameFrames: original === portrait() && exhibit === frame()}; },
    sample() {
        const pixels = view().getImageData(165, 102, 360, 390).data;
        let leaves = 0, green = 0, lamps = 0;
        for (let i = 0; i < pixels.length; i += 4) {
            const [r, g, b, a] = [pixels[i], pixels[i+1], pixels[i+2], pixels[i+3]];
            if (a < 110) continue;
            if (g > r + 20 && g > b + 12) { leaves++; green += g; }
            if (r > 240 && g > 170 && r > b + 45) lamps++;
        }
        // Count opaque crescent glyphs in the upper-left sky, away from the tree crown.
        const sky = view().getImageData(70, 60, 125, 150).data;
        let moon = 0;
        for (let i = 0; i < sky.length; i += 4) {
            if (sky[i + 3] > 90 && sky[i] >= 175 && sky[i + 1] >= 200) moon++;
        }
        return {moon, level: surface().dataset.treeAmbient ?? null, green: leaves ? green / leaves : 0,
            lamps, background: getComputedStyle(surface()).backgroundImage};
    },
    save() { baseline = view().getImageData(0, 0, 672, 620).data; return true; },
    matches() {
        const actual = view().getImageData(0, 0, 672, 620).data;
        let changed = 0;
        for (let index = 0; index < actual.length; index++) {
            if (Math.abs(actual[index] - baseline[index]) > 3) changed++;
        }
        return changed < actual.length / 1000;
    },
};
qa.theme('evergreen');
</script></html>"""


class Quiet(WSGIRequestHandler):
    def log(self, *_):
        pass


def visually_equal(left, right):
    return (left["level"] == right["level"] and left["background"] == right["background"]
            and abs(left["green"] - right["green"]) < .5 and abs(left["lamps"] - right["lamps"]) < 5)


def check(js):
    wait_until(lambda: js("Boolean(window.qa?.ready('evergreen'))"))
    js("qa.settle()")
    bright = js("qa.sample()")
    assert bright["level"] == "bright" and bright["green"] > 0, bright
    js("qa.watch()")
    js("qa.forge()")
    js("qa.level('invalid')")
    js("qa.settle()")
    after_invalid = js("qa.sample()")
    assert visually_equal(after_invalid, bright), (bright, after_invalid, js("qa.counts()"))
    assert js("qa.counts()") == {"paints": 0, "layouts": 0, "sameFrames": True}

    js("qa.level('dark')")
    wait_until(lambda: js("qa.sample().level === 'dark'"))
    dark = js("qa.sample()")
    js("qa.level('normal')")
    wait_until(lambda: js("qa.sample().level === 'normal'"))
    normal = js("qa.sample()")
    assert bright["green"] - normal["green"] > 20 and normal["green"] - dark["green"] > 35, (bright, normal, dark)
    assert dark["lamps"] > normal["lamps"] > bright["lamps"], (bright, normal, dark)
    assert dark["moon"] == normal["moon"] and dark["moon"] > bright["moon"] + 80, (bright, dark)
    assert len({level["background"] for level in (bright, normal, dark)}) == 3
    js("qa.level('normal')")
    js("qa.settle()")
    assert js("qa.counts()") == {"paints": 2, "layouts": 0, "sameFrames": True}

    js("qa.level(null)")
    wait_until(lambda: js("qa.sample().level === null"))
    fallback = js("qa.sample()")
    js("qa.save()")
    js("qa.level('bright')")
    wait_until(lambda: js("qa.sample().level === 'bright'"))
    js("qa.level(null)")
    wait_until(lambda: js("qa.sample().level === null"))
    assert js("qa.matches()") and visually_equal(js("qa.sample()"), fallback)

    js("qa.theme('tree')")
    wait_until(lambda: js("qa.ready('tree')"))
    js("qa.settle()")
    js("qa.save()")
    counts = js("qa.counts()")
    js("qa.level('dark')")
    wait_until(lambda: js("qa.sample().level === 'dark'"))
    assert js("qa.matches()") and js("qa.counts()") == counts and counts["sameFrames"]
    js("qa.theme('evergreen')")
    wait_until(lambda: js("qa.ready('evergreen')"))
    js("qa.settle()")
    assert visually_equal(js("qa.sample()"), dark)
    print("PASS evergreen leaf and bulb contrast, static repaint, trusted messages, fallback, snow globe and original iframe")
    print("Mean leaf green and warm lamp pixels", [(round(row["green"], 1), row["lamps"]) for row in (dark, normal, bright)])


def check_moods(js):
    def original(expected):
        wait_until(lambda: js(f"qa.portraitMood() === '{expected}'"))

    def exhibit(expected):
        wait_until(lambda: js(f"qa.petMood() === '{expected}'"))
        js("qa.settle()")

    js("qa.change({animation: true})")
    original("sleepy")
    js("qa.level('bright')")
    original("happy")
    js("qa.change({activity: 'touch'})")
    original("touch")
    js("qa.level('dark')")
    original("touch")
    js("qa.change({activity: 'thinking'})")
    original("think")
    js("qa.change({activity: 'speaking'})")
    original("talk")
    js("qa.change({activity: 'sleeping'})")
    js("qa.level('bright')")
    original("sleep")
    js("qa.change({activity: 'idle', emotion: 'curious', actionId: 1})")
    original("curious")
    js("qa.change({emotion: null})")
    original("happy")
    js("qa.change({reaction: '잠깐 기다려요'})")
    original("idle")
    js("qa.change({reaction: null})")
    original("happy")
    js("qa.level('normal')")
    original("idle")
    js("qa.level('dark')")
    original("sleepy")
    js("qa.level(null)")
    original("idle")
    assert js("qa.counts().sameFrames")

    js("qa.change({stage_character: 'cat', animation: false})")
    exhibit("idle")
    plain = js("qa.petText()")
    js("qa.level('dark')")
    exhibit("sleepy")
    sleepy = js("qa.petText()")
    assert "Z" in sleepy and sleepy != plain
    js("qa.level('bright')")
    exhibit("happy")
    assert js("qa.petText()") not in (plain, sleepy)
    js("qa.change({activity: 'listening'})")
    exhibit("idle")
    assert js("qa.petText()") == plain

    js("qa.change({stage_character: 'robot', activity: 'idle'})")
    exhibit("happy")
    happy = js("qa.petPixels()")
    assert happy["filter"] != "none"
    js("qa.level('dark')")
    exhibit("sleepy")
    dark = js("qa.petPixels()")
    assert dark["paint"] != happy["paint"] and dark["filter"] == "none"
    js("qa.change({emotion: 'happy'})")
    exhibit("happy")
    js("qa.change({emotion: null})")
    exhibit("sleepy")
    js("qa.level('normal')")
    exhibit("idle")
    assert js("qa.petPixels()") != dark
    print("PASS original idle moods and explicit-state priority, and visible text and canvas exhibit poses")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("chromium", type=Path)
    args = parser.parse_args()
    app = make_app(args.release)
    app.add_url_rule("/", "tree_ambient_fixture", lambda: PAGE)
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with TemporaryDirectory(prefix="pocket-tree-qa-") as folder:
            path = Path(folder)
            with (path / "chromium.log").open("wb") as log, browser(
                args.chromium, path / "profile", f"http://127.0.0.1:{server.server_port}/", log, (1280, 800)
            ) as js:
                check(js)
                check_moods(js)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
        app.extensions["desk"].close()


if __name__ == "__main__":
    main()
