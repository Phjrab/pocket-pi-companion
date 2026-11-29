import os
from pathlib import Path
import tempfile
import unittest

from flask import Flask, jsonify

from pocket_pi import original_ascii
from pocket_pi.web import characters
from pocket_pi.web.state import DeskState


def make_app(root=None):
    app = Flask("pocket_pi.web")
    app.config.update(TESTING=True, SECRET_KEY="character-tests", ORIGINALS_ROOT=root)
    desk = DeskState()
    app.extensions["desk"] = desk
    characters.register(app, desk)

    @app.get("/test/state")
    def state():
        return jsonify(desk.snapshot(desk.session_id()))

    return app


def stage_url(character, asset="reference-stage/index.html"):
    return f"/characters/{character}/{asset}"


class WebCharacterTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.desk = self.app.extensions["desk"]
        self.client = self.app.test_client()
        self.addCleanup(self.desk.close)

    def test_missing_originals_report_unavailable_with_a_working_bridge(self):
        for character in original_ascii.CHARACTERS:
            with self.subTest(character=character):
                response = self.client.get(stage_url(character))
                self.assertEqual(response.status_code, 503)
                self.assertIn(b'data-unavailable="true"', response.data)
                self.assertIn("frame-ancestors 'self'", response.headers["Content-Security-Policy"])
                self.assertNotIn(b"pocket-pi-reference-runtime", response.data)
        bridge = self.client.get(stage_url("usagi", "reference-stage/pocket-pi-bridge.js"))
        self.assertEqual(bridge.status_code, 200)
        self.assertIn(b"export function createReferenceBridge", bridge.data)
        for name in ("stage.mjs", "bridge.mjs"):
            with self.client.get(f"/static/characters/{name}") as module:
                self.assertEqual(module.status_code, 200)

    def test_missing_invalid_and_other_assets_are_never_exported(self):
        with tempfile.TemporaryDirectory() as folder:
            self.app.config["ORIGINALS_ROOT"] = folder
            self.assertEqual(self.client.get(stage_url("chiikawa")).status_code, 503)
            self.assertEqual(self.client.get(stage_url("robot")).status_code, 404)
            for route in ("reference/chiikawa/index.html?export", "reference/hachiware/index.html?export",
                          "reference/chiikawa/template.html", "reference-stage/../manifest.json"):
                self.assertEqual(self.client.get(stage_url("chiikawa", route)).status_code, 404)

    def test_exhibit_host_is_available_with_no_original_assets(self):
        with self.client.get("/static/characters/exhibit.mjs") as module:
            self.assertEqual(module.status_code, 200)
        frame = self.client.get("/desk-mate-exhibit/index.html")
        self.assertEqual(frame.status_code, 200)
        self.assertIn(b"exhibit-frame.mjs", frame.data)
        self.assertIn("default-src 'none'", frame.headers["Content-Security-Policy"])
        self.assertEqual(self.client.get("/desk-mate-exhibit/character-stage.mjs").status_code, 200)
        self.assertEqual(self.client.get("/desk-mate-exhibit/README.md").status_code, 404)

    def test_exhibit_serves_only_the_bundled_reviewed_modules(self):
        for name, digest in characters.EXHIBIT_SOURCES.items():
            query = "?v=studio" if name == "character-model.mjs" else ""
            response = self.client.get(f"/desk-mate-exhibit/{name}{query}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(original_ascii.digest(response.data.replace(b"\r\n", b"\n")), digest)
        self.assertEqual(self.client.get("/desk-mate-exhibit/desk.mjs").status_code, 404)
        self.assertEqual(self.client.get("/desk-mate-exhibit/winter-tree.mjs?v=other").status_code, 404)

    def test_touch_is_guarded_by_session_generation_epoch_and_activity(self):
        route = "/api/characters/event"
        event = dict(type="touch", character_id="chiikawa", generation=1, inputEpoch=0)
        self.assertEqual(self.client.post(route, json=event).status_code, 409)
        state = self.client.get("/test/state").json
        sid = state["session_id"]
        self.assertEqual(self.client.post(route, json=event).json, {"accepted": True})
        self.assertEqual(self.desk.snapshot(sid), state)
        self.assertEqual(self.client.post(route, json={**event, "inputEpoch": False}).status_code, 400)
        self.assertEqual(self.client.post(route, json={**event, "inputEpoch": 2}).status_code, 409)
        self.desk.apply(sid, 1, activity="speaking")
        self.assertEqual(self.client.post(route, json=event).status_code, 409)
        self.desk.apply(sid, 1, activity="idle")
        self.desk.change(sid, {"animation": False})
        self.assertEqual(self.client.post(route, json=event).status_code, 409)
        new = self.desk.change(sid, {"character_id": "usagi", "animation": True})
        self.assertEqual(self.client.post(route, json=event).status_code, 409)
        current = {key: new[key] for key in ("character_id", "generation", "inputEpoch")}
        self.assertEqual(self.client.post(route, json={"type": "touch", **current}).status_code, 200)
        self.desk.end_session(sid)
        self.assertEqual(self.client.post(route, json={"type": "touch", **current}).status_code, 409)

    @unittest.skipUnless(os.environ.get("POCKET_PI_ORIGINAL_ASCII_ZIP"), "requires reviewed creator archive")
    def test_all_originals_are_verified_and_served_byte_for_byte(self):
        archive = Path(os.environ["POCKET_PI_ORIGINAL_ASCII_ZIP"]).read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "reference"
            original_ascii.install(root, archive)
            self.app.config["ORIGINALS_ROOT"] = root
            for name, digest in original_ascii.HTML_SHA256_BY_CHARACTER.items():
                with self.subTest(character=name):
                    source = f"reference/{name}/index.html"
                    wrapper = self.client.get(stage_url(name))
                    self.assertEqual(wrapper.status_code, 200)
                    self.assertIn(f'data-character="{name}"'.encode(), wrapper.data)
                    self.assertIn(b'pocket-pi-reference-runtime.js', wrapper.data)
                    self.assertEqual(self.client.get(stage_url(name, source)).status_code, 404)
                    export = self.client.get(stage_url(name, source + "?export"))
                    self.assertEqual(export.status_code, 200)
                    self.assertEqual(original_ascii.digest(export.data), digest)
                    self.assertEqual(export.data, (root / name / "index.html").read_bytes())
                    self.assertIn("default-src 'none'", export.headers["Content-Security-Policy"])
                    self.assertEqual(self.client.get(stage_url(name, f"reference/{name}/drawing.js")).status_code, 404)
            runtime = self.client.get(stage_url("chiikawa", characters.RUNTIME))
            self.assertEqual(runtime.data, (characters.POCKET_WEB / "reference_runtime.js").read_bytes())
            self.assertEqual(self.client.get(stage_url("chiikawa", "reference-stage/themes/tree-spin.webp")).status_code, 200)

    @unittest.skipUnless(os.environ.get("POCKET_PI_ORIGINAL_ASCII_ZIP"), "requires reviewed creator archive")
    def test_tampered_installation_can_retry_after_repair(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "reference"
            original_ascii.install(root, Path(os.environ["POCKET_PI_ORIGINAL_ASCII_ZIP"]).read_bytes())
            self.app.config["ORIGINALS_ROOT"] = root
            drawing = root / "usagi" / "drawing.js"
            original = drawing.read_bytes()
            drawing.write_bytes(b"tampered")
            self.assertEqual(self.client.get(stage_url("usagi")).status_code, 503)
            self.assertEqual(self.client.get(stage_url("hachiware")).status_code, 200)
            drawing.write_bytes(original)
            self.assertEqual(self.client.get(stage_url("usagi")).status_code, 200)
            self.desk.close()
            self.assertEqual(self.client.get(stage_url("usagi")).status_code, 503)
