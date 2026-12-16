"""Study routes and in-memory, generation-scoped problem context."""
from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from collections import deque
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from io import BytesIO
import json
import re
import subprocess
import threading
import time
from uuid import uuid4

from flask import Blueprint, Response, jsonify, request
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.exceptions import RequestEntityTooLarge

from .camera import ServerCamera, camera_commands
from .ocr import available_language
from .study_provider import MAX_ANSWER_BYTES, OpenAIStudy, StudyProviderError

_MAX_IMAGE_BYTES = 3 * 1024 * 1024
_MAX_JSON_BYTES = 4 * ((_MAX_IMAGE_BYTES + 2) // 3) + 24 * 1024
_MAX_PIXELS = 12_000_000
_MAX_TEXT_BYTES = 12_000
_MAX_SESSIONS = 16
_MAX_REQUEST_IDS = 128
_IDLE_SECONDS = 1800
_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
_IMAGE_HEADER = re.compile(r"data:image/(jpeg|png|webp);base64")
_CANCELLED = "풀이 요청이 취소됐어요."


class StudyError(ValueError):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def _body(limit=4096):
    if not request.is_json:
        raise StudyError("invalid_json", "JSON 요청이 필요해요.", 415)
    try:
        if request.content_length is not None and request.content_length > limit:
            raise RequestEntityTooLarge()
        raw = request.stream.read(limit + 1)
        if len(raw) > limit:
            raise RequestEntityTooLarge()
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except RequestEntityTooLarge:
        raise StudyError("too_large", "보낼 수 있는 사진이나 글의 크기를 초과했어요.", 413) from None
    except (ValueError, RecursionError):
        pass
    raise StudyError("invalid_json", "요청 내용을 확인해 주세요.")


def _identifier(data, name):
    value = data.get(name)
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise StudyError("invalid_input", "요청 식별자를 확인해 주세요.")
    return value


def _text(data, required=False):
    value = data.get("text", "")
    try:
        if isinstance(value, str) and len(value.encode("utf-8")) <= _MAX_TEXT_BYTES:
            value = value.strip()
            if value or not required:
                return value
    except UnicodeError:
        pass
    raise StudyError("invalid_text", "문제 또는 후속 질문을 입력하고 글의 길이를 확인해 주세요.")


def _image(value):
    """Decode, bound and sanitize an explicitly submitted image in memory."""
    if not isinstance(value, str):
        raise StudyError("invalid_image", "JPEG, PNG 또는 WebP 사진을 선택해 주세요.")
    header, _, content = value.partition(",")
    match = _IMAGE_HEADER.fullmatch(header)
    if not match:
        raise StudyError("invalid_image", "JPEG, PNG 또는 WebP 사진을 선택해 주세요.")
    if len(content) > 4 * ((_MAX_IMAGE_BYTES + 2) // 3):
        raise StudyError("too_large", "3MB 이하인 사진을 선택해 주세요.", 413)
    try:
        raw = b64decode(content, validate=True)
        if len(raw) > _MAX_IMAGE_BYTES:
            raise StudyError("too_large", "3MB 이하인 사진을 선택해 주세요.", 413)
        formats = [match[1].upper()]
        with Image.open(BytesIO(raw), formats=formats) as photo:
            if photo.width * photo.height > _MAX_PIXELS:
                raise StudyError("too_large", "1,200만 픽셀 이하인 사진을 선택해 주세요.", 413)
            if getattr(photo, "is_animated", False):
                raise StudyError("invalid_image", "한 장으로 된 사진을 선택해 주세요.")
            photo.verify()
        with Image.open(BytesIO(raw), formats=formats) as source:
            photo = ImageOps.exif_transpose(source).convert("RGBA")
            photo.thumbnail((2400, 2400))
            rgb = Image.new("RGB", photo.size, "white")
            rgb.paste(photo, mask=photo.getchannel("A"))
            output = BytesIO()
            rgb.save(output, format="JPEG", quality=92)
            if output.tell() > _MAX_IMAGE_BYTES:
                raise StudyError("too_large", "사진을 더 작게 잘라서 보내 주세요.", 413)
            return output.getvalue()
    except StudyError:
        raise
    except (Base64Error, UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError,
            OverflowError, SyntaxError):
        raise StudyError("invalid_image", "사진 형식을 확인하거나 다시 선택해 주세요.") from None


def _message(role, text, image=None):
    if role == "assistant":
        return {"role": role, "content": text}
    content = []
    if text:
        content.append({"type": "input_text", "text": text})
    if image:
        content.append({"type": "input_image", "image_url": image, "detail": "high"})
    return {"role": role, "content": content}


def _ocr_reader(requested):
    language = available_language(requested)
    if not language:
        return None

    def read(photo):
        result = subprocess.run(["tesseract", "stdin", "stdout", "-l", language], input=photo,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10, check=True)
        return result.stdout.decode("utf-8", errors="replace")[:3000].strip()

    return read


@dataclass
class _Problem:
    id: str
    original: dict
    solution: str
    follow_ups: deque = field(default_factory=lambda: deque(maxlen=4))


@dataclass
class _Job:
    id: str
    problem_id: str
    previous: _Problem | None
    cancel: threading.Event = field(default_factory=threading.Event)


@dataclass
class _StudySession:
    seen: set = field(default_factory=set)
    problem: _Problem | None = None
    active: _Job | None = None
    recent: deque = field(default_factory=deque)
    touched: float = field(default_factory=time.monotonic)


class _Study:
    def __init__(self, desk, camera):
        self.desk = desk
        self.camera = camera
        self.lock = threading.Lock()
        self.sessions = {}
        self.closed = False
        desk.on_invalidate(self.invalidate)
        desk.on_close(self.close)

    def current(self, key, action):
        result = []
        if not self.desk.when_current(*key, lambda: result.append(action())):
            raise StudyError("stale", "캐릭터가 바뀌었어요. 현재 화면에서 다시 시작해 주세요.", 409)
        return result[0]

    def _session(self, key):
        now = time.monotonic()
        for old_key, item in tuple(self.sessions.items()):
            if item.active is None and now - item.touched >= _IDLE_SECONDS:
                del self.sessions[old_key]
        if key not in self.sessions:
            if len(self.sessions) >= _MAX_SESSIONS:
                raise StudyError("busy", "공부 도구가 사용 중이에요. 잠시 후 다시 시도해 주세요.", 429)
            self.sessions[key] = _StudySession()
        self.sessions[key].touched = now
        return self.sessions[key]

    def admit(self, key, request_id, problem_id):
        with self.lock:
            if self.closed:
                raise StudyError("closed", "공부 도구가 종료됐어요.", 503)
            session = self._session(key)
            if request_id in session.seen:
                raise StudyError("duplicate", "이미 접수했거나 취소한 요청이에요.", 409)
            if len(session.seen) >= _MAX_REQUEST_IDS:
                raise StudyError("rate_limit", "이 세션의 요청 한도에 도달했어요.", 429)
            if session.active:
                raise StudyError("busy", "진행 중인 풀이를 마치거나 취소해 주세요.", 409)
            if sum(item.active is not None for item in self.sessions.values()) >= 4:
                raise StudyError("busy", "공부 도구가 사용 중이에요. 잠시 후 다시 시도해 주세요.", 429)
            previous = session.problem if problem_id else None
            if problem_id and (previous is None or previous.id != problem_id):
                raise StudyError("unknown_problem", "이 문제의 풀이를 먼저 완료해 주세요.", 409)
            while session.recent and session.touched - session.recent[0] >= 60:
                session.recent.popleft()
            if len(session.recent) >= 6:
                raise StudyError("rate_limit", "풀이 요청이 많아요. 잠시 후 다시 요청해 주세요.", 429)
            session.seen.add(request_id)
            session.recent.append(session.touched)
            job = _Job(request_id, problem_id or uuid4().hex, previous)
            session.active = job
            if not previous:
                session.problem = None
            return job

    def cancel(self, key, request_id):
        with self.lock:
            if self.closed:
                return
            session = self._session(key)
            if session.active and session.active.id == request_id:
                session.active.cancel.set()
                session.active = None
            elif len(session.seen) < _MAX_REQUEST_IDS:
                # Cancellation can reach the server before the submission body.
                session.seen.add(request_id)

    def reset(self, key, problem_id):
        with self.lock:
            session = self.sessions.get(key)
            if session is None:
                return
            if session.active and session.active.problem_id == problem_id:
                session.active.cancel.set()
                session.active = None
            if session.problem and session.problem.id == problem_id:
                session.problem = None

    def _complete(self, key, job, original, answer):
        with self.lock:
            session = self.sessions.get(key)
            if session is None or session.active is not job or job.cancel.is_set():
                raise CancelledError()
            if job.previous:
                job.previous.follow_ups.append((original, _message("assistant", answer)))
            else:
                session.problem = _Problem(job.problem_id, original, answer)
            session.active = None
            session.touched = time.monotonic()

    def finish(self, key, job):
        job.cancel.set()
        with self.lock:
            session = self.sessions.get(key)
            if session is not None and session.active is job:
                session.active = None
                session.touched = time.monotonic()

    def stream(self, key, job, original, provider):
        ids = {"request_id": job.id, "problem_id": job.problem_id}

        def line(**fields):
            return json.dumps({**ids, **fields}, ensure_ascii=False) + "\n"

        upstream = None
        try:
            yield line()
            if job.cancel.is_set():
                raise CancelledError()
            history = []
            if job.previous:
                history.extend((job.previous.original, _message("assistant", job.previous.solution)))
                for turn in job.previous.follow_ups:
                    history.extend(turn)
            upstream = iter(provider.stream([*history, original], job.cancel))
            parts = []
            size = 0
            for delta in upstream:
                if job.cancel.is_set():
                    raise CancelledError()
                if not isinstance(delta, str):
                    raise ValueError("Invalid Study delta")
                if not delta:
                    continue
                size += len(delta.encode("utf-8"))
                if size > MAX_ANSWER_BYTES:
                    raise ValueError("Study answer too large")
                parts.append(delta)
                yield line(delta=delta)
            answer = "".join(parts).strip()
            if not answer:
                raise StudyProviderError("incomplete", "풀이가 끝나기 전에 응답이 끊겼어요.")
            self.current(key, lambda: self._complete(key, job, original, answer))
            yield line(done=True, answer=answer)
        except (CancelledError, StudyError):
            yield line(error=_CANCELLED, code="cancelled")
        except StudyProviderError as error:
            if job.cancel.is_set():
                yield line(error=_CANCELLED, code="cancelled")
            else:
                yield line(error=str(error), code=error.code)
        except Exception:
            yield line(error="풀이 응답을 처리하지 못했어요.", code="upstream")
        finally:
            try:
                close = getattr(upstream, "close", None)
                if close:
                    close()
            finally:
                self.finish(key, job)

    def invalidate(self, sid, generation):
        with self.lock:
            session = self.sessions.pop((sid, generation), None)
            if session and session.active:
                session.active.cancel.set()
        if self.camera:
            self.camera.invalidate(sid, generation)

    def close(self):
        with self.lock:
            self.closed = True
            for session in self.sessions.values():
                if session.active:
                    session.active.cancel.set()
            self.sessions.clear()
        if self.camera:
            self.camera.close()


def register(app, desk):
    blue = Blueprint("study", __name__, url_prefix="/api/study")
    provider = app.config.get("STUDY_PROVIDER")
    key, model = app.config.get("STUDY_API_KEY"), app.config.get("STUDY_MODEL")
    gateway = app.config.get("STUDY_GATEWAY", "openai")
    choices = ("gpt-6.2-sol", "gpt-6.2-astra", model)
    if gateway == "baze":
        key = app.config.get("BAZE_API_KEY")
        choices = tuple(app.config.get("BAZE_STUDY_MODELS", "").split())
        model = next(iter(choices), None)
    models = {}
    setup_error = None
    if provider is None:
        if key and model:
            try:
                models = {
                    name: OpenAIStudy(key, name, gateway=gateway, timeout=app.config.get("STUDY_TIMEOUT", 90))
                    for name in dict.fromkeys(choices)
                }
                provider = models[model]
            except ValueError:
                setup_error = "서버의 풀이 API 키, 모델 또는 시간 제한 설정을 확인해 주세요."
        else:
            setup_error = ("서버에서 BAZE_API_KEY와 BAZE_STUDY_MODELS를 설정해 주세요." if gateway == "baze"
                           else "서버에서 STUDY_API_KEY와 STUDY_MODEL을 설정하면 풀이를 요청할 수 있어요.")
    camera = app.config.get("STUDY_CAMERA")
    device = app.config.get("CAMERA_DEVICE")
    if camera is None and device:
        commands = (lambda: camera_commands("auto")) if device == "auto" else camera_commands(device)
        if commands:
            camera = ServerCamera(commands)

    ocr = app.config.get("STUDY_OCR", None)
    if ocr is None:
        ocr = _ocr_reader(app.config.get("STUDY_OCR_LANG"))
    ocr_lock = threading.Lock()
    service = _Study(desk, camera)

    @blue.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @blue.errorhandler(StudyError)
    def handle(error):
        return jsonify(error=str(error), code=error.code), error.status

    def scope(data):
        generation = data.get("generation")
        if type(generation) is not int or not 0 <= generation <= 2**53 - 1:
            raise StudyError("invalid_input", "현재 화면의 요청 세대를 확인해 주세요.")
        return desk.session_id(), generation

    @blue.get("/status")
    def status():
        detected = camera and (device != "auto" or camera_commands("auto"))
        return jsonify(ready=provider is not None, error=setup_error, ocr=bool(ocr),
                       models=list(models), default_model=model if models else None,
                       camera_auto=device == "auto", camera="ready" if detected else "unavailable" if device else "disabled")

    def submit(follow_up):
        if provider is None:
            raise StudyError("not_configured", setup_error, 503)
        data = _body(_MAX_JSON_BYTES if not follow_up else _MAX_TEXT_BYTES * 2 + 4096)
        selected = provider
        if "model" in data:
            name = data["model"]
            if not isinstance(name, str) or name not in models:
                raise StudyError("invalid_model", "설정에서 풀이 모델을 선택해 주세요.")
            selected = models[name]
        context = scope(data)
        service.current(context, lambda: None)
        request_id = _identifier(data, "request_id")
        text = _text(data, required=follow_up)
        problem_id = _identifier(data, "problem_id") if follow_up else None
        image = None
        if not follow_up and "image" in data:
            image = "data:image/jpeg;base64," + b64encode(_image(data["image"])).decode("ascii")
        if not (text or image):
            raise StudyError("invalid_input", "문제 글을 입력하거나 사진을 선택해 주세요.")
        original = _message("user", text, image)
        job = service.current(context, lambda: service.admit(context, request_id, problem_id))
        response = Response(service.stream(context, job, original, selected), mimetype="application/x-ndjson")
        response.headers["X-Accel-Buffering"] = "no"
        response.call_on_close(lambda: service.finish(context, job))
        return response

    @blue.post("/solve")
    def solve():
        return submit(False)

    @blue.post("/follow-up")
    def follow_up():
        return submit(True)

    @blue.post("/cancel")
    def cancel():
        data = _body()
        context, request_id = scope(data), _identifier(data, "request_id")
        service.current(context, lambda: service.cancel(context, request_id))
        return jsonify(ok=True)

    @blue.post("/reset")
    def reset():
        data = _body()
        context, problem_id = scope(data), _identifier(data, "problem_id")
        service.current(context, lambda: service.reset(context, problem_id))
        return jsonify(ok=True)

    def camera_owner(data):
        if camera is None:
            raise StudyError("camera_unavailable", "서버 카메라를 사용할 수 없어요.", 503)
        context = scope(data)
        return context + (_identifier(data, "camera_id"),)

    @blue.post("/camera/start")
    def camera_start():
        owner = camera_owner(_body())
        if not service.current(owner[:2], lambda: camera.start(owner)):
            raise StudyError("camera_busy", "다른 화면에서 서버 카메라를 사용 중이에요.", 409)
        return jsonify(ok=True)

    @blue.post("/camera/stop")
    def camera_stop():
        owner = camera_owner(_body())
        camera.stop(owner)
        return jsonify(ok=True)

    @blue.get("/camera/frame")
    def camera_frame():
        owner = camera_owner({"generation": request.args.get("generation", type=int),
                              "camera_id": request.args.get("camera_id")})
        photo, state = service.current(owner[:2], lambda: camera.frame(owner))
        if photo:
            return Response(photo, mimetype="image/jpeg")
        if state == "expired":
            raise StudyError("camera_expired", "미리보기가 종료됐어요. 카메라를 다시 켜 주세요.", 409)
        if state == "unavailable":
            raise StudyError("camera_unavailable", "웹캠 연결을 기다리는 중이에요. 연결되면 미리보기가 시작돼요." if device == "auto" else "서버 카메라 연결이나 접근 권한을 확인해 주세요.", 503)
        return jsonify(status=state), 202

    @blue.post("/ocr")
    def read_text():
        if not ocr:
            raise StudyError("ocr_unavailable", "로컬 글자 인식에 필요한 Tesseract와 언어 데이터를 확인해 주세요.", 503)
        data = _body(_MAX_JSON_BYTES)
        context = scope(data)
        service.current(context, lambda: None)
        if not ocr_lock.acquire(blocking=False):
            raise StudyError("ocr_busy", "사진 글자 인식이 진행 중이에요.", 429)
        try:
            photo = _image(data.get("image"))
            try:
                text = ocr(photo)
            except (OSError, subprocess.SubprocessError, ValueError):
                raise StudyError("ocr_failed", "글자를 읽지 못했어요. 직접 입력하거나 사진을 제출할 수 있어요.", 422) from None
            service.current(context, lambda: None)
            return jsonify(text=text)
        finally:
            ocr_lock.release()

    app.register_blueprint(blue)
