"""Review checked persona candidates in a browser on this computer."""

import argparse
import hmac
import json
import secrets
from collections import Counter
from pathlib import Path
from threading import Lock

from flask import Flask, abort, flash, redirect, render_template, request, url_for

from dataset import SOFTWARE, WORK, encode, load_review, save_decision, settings
from pocket_pi.persona_speech import expression_emotion


HOST = "127.0.0.1"
PORT = 5055
CHARACTERS = {"chiikawa": "치이카와", "hachiware": "하치와레", "usagi": "우사기"}
CATEGORIES = {
    "greeting": "일상 인사",
    "concern": "고민 상담",
    "joy": "기쁜 소식",
    "knowledge": "지식 질문",
    "sensor": "센서 질문",
    "device": "장치 능력",
    "memory": "기억 회상",
    "friends": "다른 캐릭터",
    "refusal": "부적절 요청",
}
ROLE_LABELS = {"user": "사용자", "assistant": "캐릭터"}


def create_app(work: Path = WORK) -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_bytes(32),
        MAX_CONTENT_LENGTH=64 * 1024,
        SESSION_COOKIE_NAME="persona_review",
        SESSION_COOKIE_SAMESITE="Strict",
    )
    work = Path(work)
    config = settings()
    review_lock = Lock()
    vocab = json.loads((SOFTWARE / "pocket_pi/config/usagi_vocab.json").read_text("utf-8"))
    call_forms = [row["form"] for row in vocab["calls"] if row["enabled"]]

    @app.before_request
    def require_local_request():
        if request.remote_addr != HOST or request.host.partition(":")[0] != HOST:
            abort(403)
        if request.method == "POST":
            origin = request.headers.get("Origin")
            if origin is not None and origin != f"{request.scheme}://{request.host}":
                abort(403)
            if request.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
                abort(403)

    @app.after_request
    def protect_response(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        )
        # no-referrer turns even a local form POST's Origin into "null".
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def form_token(item):
        payload = encode(item).encode("utf-8")
        return hmac.digest(app.secret_key, payload, "sha256").hex()

    @app.route("/", methods=["GET", "POST"])
    def index():
        # Compare and save under the same lock so two tabs cannot decide the same item.
        with review_lock:
            try:
                items, decisions = load_review(work)
            except (OSError, ValueError) as exc:
                abort(409, description=f"검수 파일을 확인해 주세요. {exc}")
            item = next((entry for entry in items if entry["id"] not in decisions), None)
            error, status = None, 200
            pending_edit = None

            if request.method == "POST":
                token = request.form.get("token", "")
                if (
                    item is None
                    or request.form.get("item_id") != item["id"]
                    or not hmac.compare_digest(token.encode("utf-8"), form_token(item).encode("ascii"))
                ):
                    error, status = "검수 항목이 바뀌었습니다. 아래의 현재 항목을 확인해 주세요.", 409
                else:
                    choice = request.form.get("choice")
                    candidates = {str(number): text for number, text in enumerate(item["candidates"], 1)}
                    if choice in candidates:
                        answer = candidates[choice]
                    elif choice == "edit":
                        pending_edit = request.form.get("edited", "")
                        answer = pending_edit.strip()
                        if not answer:
                            error, status = "수정한 답변을 입력해 주세요.", 400
                    elif choice == "reject":
                        answer = None
                    else:
                        abort(400)

                    if error is None:
                        try:
                            save_decision(work, item["id"], answer)
                        except ValueError as exc:
                            error, status = str(exc), 400
                        else:
                            flash("후보를 모두 거절했습니다." if answer is None else "답변을 채택했습니다.")
                            return redirect(url_for("index"), code=303)

        judged = [entry for entry in items if entry["id"] in decisions]
        approved = [entry for entry in judged if decisions[entry["id"]] is not None]
        return render_template(
            "review.html",
            item=item,
            token=form_token(item) if item is not None else None,
            error=error,
            pending_edit=pending_edit,
            total=len(items),
            judged=len(judged),
            approved=len(approved),
            characters=CHARACTERS,
            categories=CATEGORIES,
            roles=ROLE_LABELS,
            character_counts=Counter(entry["character"] for entry in approved),
            category_counts=Counter((entry["character"], entry["category"]) for entry in approved),
            target=config["target_per_character"],
            call_emotion=expression_emotion,
            call_forms=call_forms,
            max_chars=(min(config["max_chars"], vocab["max_chars"])
                       if item and item["character"] == "usagi" else config["max_chars"]),
            category_min=config["category_min"],
        ), status

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK, help="검수 작업 디렉터리")
    parser.add_argument("--port", type=int, default=PORT, help=f"로컬 포트 (기본값 {PORT})")
    args = parser.parse_args()
    create_app(args.work).run(host=HOST, port=args.port)


if __name__ == "__main__":
    main()
