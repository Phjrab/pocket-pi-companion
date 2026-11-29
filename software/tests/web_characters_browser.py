"""Probe the three reviewed exports in Chromium through the Flask stage routes."""
import argparse
from io import BytesIO
from threading import Thread

from flask import jsonify, request
from PIL import Image
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from test_web_characters import make_app


PAGE = """<!doctype html><html lang="ko"><meta charset="utf-8">
<style>
  main { display: flex; gap: 12px; }
  section { width: 410px; height: 390px; }
  #secondary { width: 290px; height: 280px; }
</style>
<textarea id="chat"></textarea>
<main><section id="main"></section><section id="secondary"></section></main>
<script type="module">
  import {mountStage} from '/static/characters/stage.mjs';
  const main = mountStage(document.querySelector('#main'), {context: {getState: () => state}});
  const slot = document.querySelector('#secondary');
  let secondary, state;
  document.querySelector('#main').addEventListener('pocket:desk-controls', event => {
    window.qa.controls = event.detail;
  });
  window.qa = {
    apply(next) {
      state = next;
      main.update(state);
      secondary?.update(state);
    },
    change(change) {
      return fetch('/test/change', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(change),
      }).then(response => response.json()).then(window.qa.apply);
    },
    open(kind) {
      slot.dataset.tool = kind;
      secondary = mountStage(slot, {interactive: false});
      secondary.update(state);
    },
    close() { secondary.destroy(); secondary = null; },
    period(local_period) { qa.apply({...state, local_period}); },
    deskAction(action) { return main.deskAction(action); },
    play(action) { return secondary.play(action); },
    pause(value) { main.pause(value); },
    demo() { main.update({...state, presentation: 'demo'}); },
    diagnostics(id) {
      const frame = document.querySelector('#' + id + ' iframe[data-character]:not([data-character=""])')?.contentWindow;
      return {...frame?.pocketPiReference, ...frame?.pocketReferenceStage?.diagnostics()};
    },
  };
  qa.apply(await fetch('/test/state').then(response => response.json()));
</script></html>"""


def browser_check(browser, url, app, release):
    context = browser.new_context(viewport={"width": 960, "height": 720})
    page = context.new_page()
    page_errors = []
    outgoing = []
    touches = []
    device_commands = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.on("request", lambda req: touches.append(req.post_data_json)
            if req.url.endswith("/api/characters/event") else None)
    page.on("request", lambda req: device_commands.append((req.url.rsplit("/", 1)[-1], req.post_data_json))
            if "/api/devices/" in req.url and req.method == "POST" else None)

    def local_requests(route):
        if route.request.url.startswith(url + "/"):
            route.continue_()
        else:
            outgoing.append(route.request.url)
            route.abort()

    context.route("**/*", local_requests)
    page.goto(url, wait_until="domcontentloaded")

    def ready(name, slot="main"):
        page.locator(f"#{slot} [data-stage-status=ready] iframe[data-character={name}]").wait_for()
        page.wait_for_function("id => qa.diagnostics(id).frames >= 2", arg=slot)
        sample = page.evaluate("id => qa.diagnostics(id)", slot)
        assert sample["character"] == name and sample["canvasSize"] == [1080, 1152], sample

    def change(**fields):
        page.evaluate("fields => qa.change(fields)", fields)

    def mood(name):
        page.wait_for_function("mood => qa.diagnostics('main').mood === mood", arg=name)

    def main_draws():
        return page.evaluate("qa.diagnostics('main').frames")

    def no_white_composite(box):
        image = Image.open(BytesIO(page.screenshot())).convert("RGB")
        for fraction in (.03, .97):
            x = int(box["x"] + box["width"] * fraction)
            y = int(box["y"] + box["height"] * .05)
            pixel = image.getpixel((x, y))
            assert min(pixel) < 200, (x, y, pixel)

    ready("chiikawa")
    for character in ("hachiware", "usagi", "chiikawa"):
        change(character_id=character)
        ready(character)
    page.evaluate("""async () => {
        for (const character_id of ['hachiware', 'chiikawa', 'usagi']) await qa.change({character_id});
    }""")
    ready("usagi")
    assert page.locator("#main iframe").count() == 1

    for activity, rendered in (("listening", "listen"), ("transcribing", "think"), ("thinking", "think"),
                               ("speaking", "talk"), ("idle", "idle"), ("sleeping", "sleep"), ("idle", "idle"),
                               ("error", "error"), ("idle", "idle")):
        change(activity=activity)
        mood(rendered)
    change(emotion="grateful")
    mood("grateful")
    change(emotion=None)
    mood("idle")
    change(emotion="hop", actionId=8)
    page.wait_for_function("qa.diagnostics('main').frame >= 224")
    page.wait_for_function("qa.diagnostics('main').frame === 72")
    change(emotion=None)

    frame = page.locator("#main iframe")
    frame.click(position={"x": 200, "y": 190})
    mood("touch")
    assert touches[-1]["character_id"] == "usagi", touches
    mood("idle")
    box = frame.bounding_box()
    page.mouse.move(box["x"] + 200, box["y"] + 190)
    page.mouse.down()
    before = len(touches)
    page.evaluate("qa.pause(true)")
    page.wait_for_function("!qa.diagnostics('main').visible")
    page.mouse.up()
    frozen = main_draws()
    page.wait_for_timeout(450)
    assert main_draws() == frozen and len(touches) == before
    page.evaluate("qa.pause(false)")
    page.wait_for_function("n => qa.diagnostics('main').frames > n", arg=frozen)
    page.locator("#main").evaluate("slot => {slot.hidden = true;}")
    page.wait_for_function("!qa.diagnostics('main').visible")
    frozen = main_draws()
    page.wait_for_timeout(300)
    assert main_draws() == frozen
    page.locator("#main").evaluate("slot => {slot.hidden = false;}")
    page.wait_for_function("n => qa.diagnostics('main').frames > n", arg=frozen)

    page.locator("#chat").focus()
    page.keyboard.insert_text("한글")
    page.keyboard.press("Space")
    page.keyboard.press("Tab")
    assert page.locator("#chat").input_value() == "한글 "
    assert len(touches) == before

    for tool in ("study", "keypad"):
        page.evaluate("tool => qa.open(tool)", tool)
        ready("usagi", "secondary")
        if tool == "keypad":
            assert page.evaluate("qa.play('hop')")
            page.wait_for_function("qa.diagnostics('secondary').frame >= 224")
        before = main_draws()
        page.evaluate("qa.close()")
        assert page.locator("#secondary iframe").count() == 0
        page.wait_for_function("n => qa.diagnostics('main').frames > n", arg=before)

    change(theme="christmas")
    page.wait_for_function("qa.diagnostics('main').treeDraws >= 2")
    change(animation=False)
    page.wait_for_timeout(550)
    stopped = page.evaluate("qa.diagnostics('main')")
    page.wait_for_timeout(550)
    assert main_draws() == stopped["frames"]
    assert page.evaluate("qa.diagnostics('main').treeDraws") == stopped["treeDraws"]
    change(animation=True, theme="seaside")
    page.wait_for_function("qa.diagnostics('main').theme === 'seaside'")
    page.evaluate("qa.demo()")
    page.wait_for_function("qa.diagnostics('main').presentation === 'demo' && qa.diagnostics('main').frame < 40")
    change(theme="classic")
    mood("idle")

    app.config["ORIGINALS_ROOT"] = None
    change(character_id="hachiware")
    page.locator("#main [data-stage-status=unavailable]").wait_for()
    assert page.locator("#main iframe").count() == 0
    app.config["ORIGINALS_ROOT"] = release
    page.get_by_role("button", name="다시 시도").click()
    ready("hachiware")

    blocked_module = "**/desk-mate-exhibit/season-renderer.mjs"
    page.route(blocked_module, lambda route: route.fulfill(status=503))
    change(stage_character="robot")
    exhibit = page.frame_locator("#main .desk-render-layer iframe")
    exhibit.get_by_text("검증된 Desk Mate 무대 원본을 확인할 수 없습니다.").wait_for()
    page.unroute(blocked_module)
    change(stage_character="hachiware")
    ready("hachiware")
    change(stage_character="robot")
    for value, name in (("robot", "로봇"), ("astronaut", "우주인"), ("sprout", "새싹")):
        change(stage_character=value)
        canvas = exhibit.locator(f"canvas[aria-label={name}]")
        canvas.wait_for()
        canvas.evaluate("""async canvas => {
            for (let i = 0; i < 20; i++) {
                await new Promise(requestAnimationFrame);
                const pixels = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data;
                if (pixels.some((value, offset) => offset % 4 === 3 && value > 0)) return;
            }
            throw Error("Desk Mate character canvas stayed empty");
        }""")
    for value, name in (("cat", "살구 고양이"), ("rabbit", "딸기 토끼"), ("bear", "꿀밤 곰"), ("penguin", "빙하 펭귄")):
        change(stage_character=value)
        ascii_pet = exhibit.locator(f'#text-art[aria-label="{name}"]')
        ascii_pet.locator(".sprite-row").first.wait_for(state="attached")
        assert ascii_pet.locator(".sprite-row").count() > 10
        assert not exhibit.locator("#companion").is_visible()
    text = exhibit.locator("#text-art")
    text.evaluate("node => node.previous = node.querySelector('.sprite-row')")
    assert page.evaluate("qa.deskAction('rebuild')")
    exhibit.locator("#text-art .build-row").first.wait_for(state="attached")
    assert text.evaluate("node => !node.previous.isConnected")
    for value in ("attic", "garden", "seaside", "christmas"):
        change(theme=value)
        exhibit.locator(f"#room[data-theme={value}]").wait_for()
        assert exhibit.locator("#room").evaluate("image => getComputedStyle(image).objectFit") == "cover"

    slot = page.locator("#main")
    for character in ("chiikawa", "hachiware", "usagi"):
        change(stage_character=character, theme="auto")
        ready(character)
        slot.evaluate("slot => slot.original = slot.querySelector('.pocket-render-layer iframe')")
        styles = []
        for period in ("morning", "day", "evening"):
            page.evaluate("period => qa.period(period)", period)
            styles.append(slot.locator(".pocket-shared-stage").evaluate("node => node.style.background"))
        assert len(set(styles)) == 3
        assert slot.evaluate("slot => slot.original === slot.querySelector('.pocket-render-layer iframe')")
        night_frame = page.frame_locator("#main .pocket-render-layer iframe")
        night_frame.locator("#reference-art").wait_for()
        assert night_frame.locator("html").evaluate("node => getComputedStyle(node).colorScheme") == "dark"
        no_white_composite(slot.bounding_box())
        for theme in ("evergreen", "tree"):
            change(theme=theme)
            exhibit.locator(f"#surface[data-scene={theme}] #winter").wait_for()
            portrait = page.frame_locator("#main .pocket-render-layer iframe").locator("#reference-art")
            portrait.wait_for()
            assert not exhibit.locator("#companion").is_visible() and not exhibit.locator("#text-art").is_visible()
            assert slot.locator(f'.pocket-render-layer iframe[data-character="{character}"]').count() == 1
            seat = slot.locator(".pocket-render-layer").bounding_box()
            no_white_composite(seat)
            scene_box = exhibit.locator("#grid").bounding_box()
            x = (seat["x"] + seat["width"] / 2 - scene_box["x"]) / scene_box["width"]
            y = (seat["y"] + seat["height"] - scene_box["y"]) / scene_box["height"]
            width = seat["width"] / scene_box["width"]
            assert .30 < width < .35 and .32 < x < .82
            if theme == "tree":
                assert abs(x - .5) < .01 and abs(y - 49 / 62) < .01
            else:
                assert .70 < x < .82 and .81 < y < .86
            print(f"{character} {theme}: seat ({x:.4f}, {y:.4f}), width {width:.4f}")
    change(theme="evergreen", animation=False)
    exhibit.locator("#winter").wait_for()
    page.wait_for_timeout(150)
    before_drag = slot.locator(".pocket-render-layer").bounding_box()["x"]
    grid = exhibit.locator("#winter").bounding_box()
    page.mouse.move(grid["x"] + .2 * grid["width"], grid["y"] + .55 * grid["height"])
    page.mouse.down()
    page.mouse.move(grid["x"] + .55 * grid["width"], grid["y"] + .55 * grid["height"], steps=5)
    page.mouse.up()
    page.wait_for_timeout(150)
    assert abs(slot.locator(".pocket-render-layer").bounding_box()["x"] - before_drag) > 2
    assert not device_commands, device_commands

    change(theme="classic", animation=True)
    assert page.evaluate("qa.deskAction('tree-mode')")
    exhibit.locator("#surface[data-scene=evergreen]").wait_for()
    assert page.evaluate("qa.deskAction('tree-mode')")
    slot.locator(".desk-render-layer iframe").wait_for(state="detached")
    assert page.evaluate("qa.deskAction('tree-event')")
    exhibit.locator("#surface[data-scene=evergreen]").wait_for()
    assert page.evaluate("qa.controls.event") == "tree"
    assert page.evaluate("qa.deskAction('tree-stop')")
    slot.locator(".desk-render-layer iframe").wait_for(state="detached")
    assert [name for name, _ in device_commands] == ["music", "stop"]
    assert device_commands[0][1]["preset"] == "tree"
    assert device_commands[1][1]["target"] == "tree"
    assert device_commands[0][1]["playback_id"] == device_commands[1][1]["playback_id"]
    assert device_commands[0][1]["generation"] == device_commands[1][1]["generation"]
    assert page.evaluate("qa.deskAction('snow-globe')")
    exhibit.locator("#surface[data-scene=tree]").wait_for()
    assert page.evaluate("qa.controls.event") == "snow"
    assert page.evaluate("qa.deskAction('tree-stop')")
    slot.locator(".desk-render-layer iframe").wait_for(state="detached")

    assert not page_errors, page_errors
    assert not outgoing, outgoing
    context.close()
    print("PASS reviewed ASCII renders, touch, pause, tool slots, themes, demo and recovery")
    print("PASS unified stage: seven Desk Mate models, winter placement, automatic periods, and event cleanup")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", help="Directory prepared and checked by pocket_pi.original_ascii")
    parser.add_argument("chromium", help="Path to an existing Chromium executable")
    args = parser.parse_args()
    app = make_app(args.release)
    desk = app.extensions["desk"]

    @app.get("/")
    def index():
        return PAGE

    @app.post("/test/change")
    def change():
        fields = request.get_json()
        pose = {key: fields.pop(key) for key in ("activity", "emotion", "actionId") if key in fields}
        sid = desk.session_id()
        state = desk.change(sid, fields)
        if pose:
            desk.apply(sid, state["generation"], **pose)
        return jsonify(desk.snapshot(sid))

    @app.post("/api/devices/music")
    def music():
        return jsonify(buzzer=True, oled=True)

    @app.post("/api/devices/stop")
    def stop():
        return jsonify(stopped=True)

    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=args.chromium)
            browser_check(browser, f"http://127.0.0.1:{server.server_port}", app, args.release)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
        desk.close()


if __name__ == "__main__":
    main()
