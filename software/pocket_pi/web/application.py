"""Run the shared Pocket Pi web candidate without starting the Tk application."""
import argparse
import os
from pathlib import Path
import secrets
import signal
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, render_template, request, send_file, session

from ..settings import Settings
from .state import DeskState, StaleGeneration


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=secrets.token_bytes(32), SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_HTTPONLY=True, MAX_CONTENT_LENGTH=12 * 1024 * 1024,
        TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"],
        ORIGINALS_ROOT=os.getenv("POCKET_ORIGINALS_ROOT"), POCKET_PROFILE=os.getenv("POCKET_PROFILE"),
        POCKET_SETTINGS=os.getenv("POCKET_SETTINGS"), DEVICE_MODE="none", DEVICE_PROFILE=None,
        CAMERA_DEVICE=None, REPLAY_PATH=None,
        STUDY_API_KEY=os.getenv("STUDY_API_KEY") or os.getenv("OPENAI_API_KEY"),
        STUDY_GATEWAY=os.getenv("STUDY_GATEWAY", "openai"),
        BAZE_API_KEY=os.getenv("BAZE_API_KEY"),
        BAZE_STUDY_MODELS=os.getenv("BAZE_STUDY_MODELS", ""),
        STUDY_MODEL=os.getenv("STUDY_MODEL") or os.getenv("POCKET_STUDY_MODEL"),
        STUDY_OCR_LANG=os.getenv("POCKET_STUDY_OCR_LANG"),
    )
    if config:
        app.config.update(config)
    settings = app.config["POCKET_SETTINGS"]
    preferences = Settings(settings).values if settings and Path(settings).expanduser().is_file() else {}
    desk = DeskState(preferences)
    app.extensions["desk"] = desk

    @app.before_request
    def protect_local_actions():
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("Origin")
            expected = urlsplit(request.host_url)
            if origin and urlsplit(origin)[:2] != expected[:2]:
                abort(403)
            if request.headers.get("Sec-Fetch-Site") == "cross-site":
                abort(403)
            if not request.is_json:
                abort(415)

    score_dir = Path(__file__).resolve().parents[3] / "docs/demos/mini-stage"
    scores = {"hitorigoto": ("혼잣말 v2", "hachiware-hitorigoto-stage.json"),
              "pajama": ("파자마 파티스 (초기 추출본)", "pajama-parties-score.json")}

    @app.get("/api/music-library/<key>")
    def installed_score(key):
        if key not in scores or not (path := score_dir / scores[key][1]).is_file():
            abort(404)
        return send_file(path, mimetype="application/json")

    @app.get("/")
    def index():
        desk.session_id()
        return render_template("index.html", installed_scores=[(key, label) for key, (label, filename) in scores.items()
                                                               if (score_dir / filename).is_file()])

    @app.route("/api/state", methods=["GET", "POST"])
    def state():
        sid = desk.session_id()
        if request.method == "GET":
            snapshot = desk.snapshot(sid)
            preview = app.extensions["companion"].voice_preview(sid, snapshot["generation"])
            if preview:
                snapshot["voice_preview"] = preview
            return jsonify(snapshot)
        try:
            return jsonify(desk.change(sid, request.get_json()))
        except StaleGeneration as exc:
            return jsonify(error=str(exc)), 409
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

    @app.post("/api/session/close")
    def close_session():
        sid = session.pop("desk", None)
        if sid:
            desk.end_session(sid)
        return jsonify(closed=True)

    @app.after_request
    def prevent_stale_responses(response):
        if request.path.startswith("/api/") or request.path == "/":
            response.headers["Cache-Control"] = "no-store"
        if request.path == "/static/hand/worker.js":
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'"
            )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    from . import characters, companion, devices, study

    try:
        for module in (devices, characters, companion, study):
            module.register(app, desk)
    except Exception:
        desk.close()
        raise
    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pocket Pi 웹 후보")
    parser.add_argument("--port", type=int, default=8802)
    parser.add_argument("--profile", default=os.getenv("POCKET_PROFILE"))
    parser.add_argument("--settings", default=os.getenv("POCKET_SETTINGS"))
    parser.add_argument("--originals-root", default=os.getenv("POCKET_ORIGINALS_ROOT"))
    parser.add_argument("--devices", choices=("none", "fake", "replay", "live"), default="none")
    parser.add_argument("--replay")
    parser.add_argument("--device-profile")
    parser.add_argument("--camera-device")
    args = parser.parse_args(argv)
    app = create_app(dict(
        POCKET_PROFILE=args.profile, POCKET_SETTINGS=args.settings, ORIGINALS_ROOT=args.originals_root,
        DEVICE_MODE=args.devices, REPLAY_PATH=args.replay, DEVICE_PROFILE=args.device_profile,
        CAMERA_DEVICE=args.camera_device or ("auto" if args.devices == "live" else None),
    ))
    def terminate(_signum, _frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        app.run(host="127.0.0.1", port=args.port, threaded=True, use_reloader=False)
    finally:
        try:
            app.extensions["desk"].close()
        finally:
            signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    main()
