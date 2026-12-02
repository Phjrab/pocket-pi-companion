"""Serve verified creator and Desk Mate exports to their browser hosts."""
from pathlib import Path
from threading import Lock

from flask import Response, abort, jsonify, request, session

from ..original_ascii import CHARACTERS, HTML, JS, digest, reference_routes
from ..reference_view import ReferenceView
from ..themes import theme_routes


STAGE = "reference-stage/"
WRAPPER = STAGE + "index.html"
RUNTIME = STAGE + "pocket-pi-reference-runtime.js"
BRIDGE = STAGE + "pocket-pi-bridge.js"
ASSETS = Path(__file__).with_name("static") / "characters"
POCKET_WEB = Path(__file__).resolve().parents[1] / "three_d_web"
WRAPPER_POLICY = ReferenceView.content_security_policy.replace(
    "frame-ancestors 'none'", "frame-ancestors 'self'"
)
WEB_STAGE_BACKGROUND = (
    b"<style>html,body{color-scheme:dark;background:radial-gradient(ellipse at 50% 38%,"
    b"#30433e 0%,#1b2b2a 62%,#172323 100%);}"
    b"html[data-composite],html[data-composite] body{background:transparent;}"
    b"html[data-composite] #reference-room{visibility:hidden;}"
    b"html[data-composite] #reference-room:empty + #reference-art{visibility:hidden;}</style>"
)
UNAVAILABLE = b'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Original ASCII unavailable</title></head>
<body data-unavailable="true"><p>Original ASCII unavailable</p>
<script type="module" src="pocket-pi-bridge.js"></script></body></html>'''
EXHIBIT_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self'; "
    "base-uri 'none'; frame-ancestors 'self'; form-action 'none'"
)
# hh00oo/desk-mate at 91dcd2fbd71ce93c349475621f3072604ff6adf5, with LF for Windows checkouts.
EXHIBIT_SOURCES = {
    "character.mjs": "5c6fcc4bc24af1d028a6a513f6d01ab01fc5d60aa7240fbfec28a3ca11a8ff53",
    "character-stage.mjs": "d713a941c3a5bda3f36877c7fc8d16a48a67dd82fe84e6049cf7dc54d77c4c04",
    "character-model.mjs": "f5a3992504144ae9543248fe50f3471bb1fd083e2e06195f40daf66eb0126fc4",
    "winter-tree.mjs": "d7560b4ee7e864524327cb1b6129b4efc733d84806fb0798d64f1a2d435b8832",
}


def _scene_stage(source):
    return (source
            .replace(b'interaction = canvas.closest(".character-touch"))',
                     b'interaction = canvas.closest(".character-touch"), isAnimated = () => true)')
            .replace(b"const time = reduced.matches ? 0 : elapsed;",
                     b"const time = reduced.matches || !isAnimated() ? 0 : elapsed;")
            .replace(b"if (!reduced.matches || pianoNotes.length || (current.replay && "
                     b"now - started < 3000) || now < current.starAt) {",
                     b"if (isAnimated() && (!reduced.matches || pianoNotes.length || "
                     b"(current.replay && now - started < 3000) || now < current.starAt)) {")
            + b"\nexport { winter };\n")


def _response(kind, body, policy=WRAPPER_POLICY, status=200):
    return Response(body, status, content_type=kind, headers={
        "Cache-Control": "no-store",
        "Content-Security-Policy": policy,
        "X-Content-Type-Options": "nosniff",
    })


def _exhibit_sources():
    modules = {}
    for name, expected in EXHIBIT_SOURCES.items():
        path = ASSETS / "desk-mate" / name
        with path.open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536 or digest(data.replace(b"\r\n", b"\n")) != expected:
            raise ValueError("Desk Mate source differs from the reviewed checkout")
        modules[name] = data
    return modules


def register(app, desk):
    """Keep one checked byte snapshot per character for the lifetime of the server."""
    lock = Lock()
    checked = {}
    shared = {}
    exhibit = {}
    closed = False

    def close():
        nonlocal closed
        with lock:
            closed = True
            checked.clear()
            shared.clear()
            exhibit.clear()

    desk.on_close(close)

    @app.get("/desk-mate-exhibit/<asset>")
    def exhibit_asset(asset):
        query = request.query_string
        if query and (asset != "character-model.mjs" or query != b"v=studio"):
            abort(404)
        with lock:
            if closed:
                abort(503)
            if asset in ("index.html", "exhibit-frame.mjs", "season-layout.mjs"):
                name = "exhibit.html" if asset == "index.html" else asset
                return _response(HTML if asset == "index.html" else JS,
                                 (ASSETS / name).read_bytes(), EXHIBIT_POLICY)
            if asset not in EXHIBIT_SOURCES and asset not in ("season-renderer.mjs", "ambient-winter-tree.mjs"):
                abort(404)
            if not exhibit:
                try:
                    exhibit.update(_exhibit_sources())
                except (OSError, ValueError) as error:
                    app.logger.info("Desk Mate exhibit unavailable (%s)", type(error).__name__)
                    abort(503)
            if asset == "season-renderer.mjs":
                body = _scene_stage(exhibit["character-stage.mjs"])
            elif asset == "ambient-winter-tree.mjs":
                body = (exhibit["winter-tree.mjs"]
                        .replace(b"snowField(ctx, time)", b"snowField(ctx, time, showMoon)")
                        .replace(b"drawWinterTree(ctx, time, growth, lit)", b"drawWinterTree(ctx, time, growth, lit, showMoon = true)")
                        .replace(b"y = -7; y <= 7;", b"y = -7; showMoon && y <= 7;"))
            else:
                body = exhibit[asset]
            return _response(JS, body, EXHIBIT_POLICY)

    @app.get("/characters/<character>/<path:asset>")
    def character_asset(character, asset):
        if character not in CHARACTERS:
            abort(404)
        source = f"reference/{character}/index.html"
        if request.query_string != (b"export" if asset == source else b""):
            abort(404)

        with lock:
            if closed:
                abort(503)
            if asset == BRIDGE:
                if BRIDGE not in shared:
                    shared[BRIDGE] = JS, (ASSETS / "bridge.mjs").read_bytes()
                return _response(*shared[BRIDGE])
            # Read only fixed paths from the reviewed host and the verified asset map.
            if not shared.get(RUNTIME):
                shared.update(theme_routes(STAGE))
                shared[RUNTIME] = JS, (POCKET_WEB / "reference_runtime.js").read_bytes()
            if asset in shared:
                return _response(*shared[asset])
            if not app.config.get("ORIGINALS_ROOT"):
                if asset == WRAPPER:
                    return _response(HTML, UNAVAILABLE, status=503)
                abort(404)
            if asset not in (WRAPPER, STAGE + "stage.js", source):
                abort(404)
            if character not in checked:
                try:
                    routes = reference_routes(app.config["ORIGINALS_ROOT"], character)
                except (OSError, ValueError) as error:
                    # The HTTP response identifies the failure without exposing private paths.
                    if asset == WRAPPER:
                        app.logger.info("Original ASCII unavailable for %s (%s)",
                                        character, type(error).__name__)
                        return _response(HTML, UNAVAILABLE, status=503)
                    abort(404)
                kind, wrapper = routes[WRAPPER]
                script = b'<script type="module" src="pocket-pi-reference-runtime.js"></script>'
                wrapper = wrapper.replace(b"</head>", WEB_STAGE_BACKGROUND + b"</head>", 1)
                routes[WRAPPER] = kind, wrapper.replace(b"</body>", script + b"</body>", 1)
                checked[character] = {name: routes[name] for name in (WRAPPER, STAGE + "stage.js", source)}
            payload = checked[character][asset]
        policy = ReferenceView.export_security_policy if asset == source else WRAPPER_POLICY
        return _response(*payload, policy=policy)

    @app.post("/api/characters/event")
    def character_event():
        event = request.get_json(silent=True)
        if (not isinstance(event, dict) or event.keys() != {"type", "character_id", "generation", "inputEpoch"}
                or event["type"] != "touch" or event["character_id"] not in CHARACTERS
                or type(event["generation"]) is not int or type(event["inputEpoch"]) is not int):
            return jsonify(error="올바르지 않은 캐릭터 입력입니다."), 400

        # Keep hover/tap presentation local. The server only authorizes a touch
        # against the live generation and preserves active speech and sensor states.
        sid = session.get("desk")
        accepted = False

        def check_input():
            nonlocal accepted
            state = desk.snapshot(sid)
            accepted = (state["character_id"] == event["character_id"]
                        and state["inputEpoch"] == event["inputEpoch"]
                        and state["activity"] in ("idle", "touch", "sleep", "sleeping")
                        and state["animation"])

        if not sid or not desk.when_current(sid, event["generation"], check_input) or not accepted:
            return jsonify(accepted=False), 409
        return jsonify(accepted=True)
