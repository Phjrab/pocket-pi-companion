"""Probe the three reviewed exports in Chromium through the Flask stage routes."""
import argparse
from threading import Thread

from flask import jsonify, request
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
  import {mountDeskExhibit} from '/static/characters/exhibit.mjs';
  const main = mountStage(document.querySelector('#main'));
  const slot = document.querySelector('#secondary');
  let exhibition, secondary, state;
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
    openExhibit() { exhibition = mountDeskExhibit(slot); },
    pauseExhibit(value) { exhibition.pause(value); },
    closeExhibit() { exhibition.destroy(); exhibition = null; },
    play(action) { return secondary.play(action); },
    pause(value) { main.pause(value); },
    demo() { main.update({...state, presentation: 'demo'}); },
    diagnostics(id) {
      const frame = document.querySelector('#' + id + ' iframe')?.contentWindow;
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
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.on("request", lambda req: touches.append(req.post_data_json)
            if req.url.endswith("/api/characters/event") else None)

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

    blocked_module = "**/desk-mate-exhibit/character-stage.mjs"
    page.route(blocked_module, lambda route: route.fulfill(status=503))
    page.evaluate("qa.openExhibit()")
    exhibit = page.frame_locator("#secondary iframe")
    exhibit.get_by_text("검증된 Desk Mate 전시 원본을 확인할 수 없습니다.").wait_for()
    page.evaluate("qa.closeExhibit()")
    page.unroute(blocked_module)
    page.evaluate("qa.openExhibit()")
    for value, name in (("robot", "로봇"), ("astronaut", "우주인"), ("sprout", "새싹")):
        exhibit.get_by_label("캐릭터").select_option(value)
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
    for value in ("morning", "evening", "evergreen", "tree"):
        exhibit.get_by_label("배경").select_option(value)
        exhibit.locator(f"#surface[data-scene={value}]").wait_for()
    assert exhibit.locator("#winter").is_visible()
    page.evaluate("qa.pauseExhibit(true)")
    exhibit.locator("#winter").wait_for(state="hidden")
    page.evaluate("qa.pauseExhibit(false)")
    exhibit.locator("#winter").wait_for()
    page.evaluate("qa.closeExhibit()")
    assert page.locator("#secondary iframe").count() == 0
    ready("hachiware")

    assert not page_errors, page_errors
    assert not outgoing, outgoing
    context.close()
    print("PASS reviewed ASCII renders, touch, pause, tool slots, themes, demo and recovery")
    print("PASS separate Desk Mate exhibit, all character and background options, pause and close")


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
