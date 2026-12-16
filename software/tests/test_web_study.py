import base64
from concurrent.futures import CancelledError
from io import BytesIO
import json
import threading
import unittest
from unittest.mock import patch

from flask import Flask, jsonify
from PIL import Image

from pocket_pi.web.camera import ServerCamera, _jpeg_frames, camera_commands
from pocket_pi.web.ocr import available_language
from pocket_pi.web.state import DeskState
from pocket_pi.web.study import register
from pocket_pi.web.study_provider import OpenAIStudy, StudyProviderError


def photo_data(size=(40, 24)):
    buffer = BytesIO()
    metadata = Image.Exif()
    metadata[305] = "synthetic-photo-metadata"
    Image.new("RGB", size, "white").save(buffer, format="PNG", exif=metadata)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def lines(response):
    return [json.loads(line) for line in response.data.splitlines()]


class FakeProvider:
    def __init__(self):
        self.calls = []
        self.failure = None

    def stream(self, messages, cancel):
        self.calls.append((messages, cancel))
        yield "두 값의 합은 "
        if self.failure:
            raise self.failure
        yield "$4$입니다."


class FakeCamera:
    def __init__(self):
        self.owner = None
        self.frames = 0
        self.closed = False
        buffer = BytesIO()
        Image.new("RGB", (40, 24), "white").save(buffer, format="JPEG")
        self.photo = buffer.getvalue()

    def start(self, owner):
        if self.owner and self.owner != owner:
            return False
        self.owner = owner
        return True

    def frame(self, owner):
        if owner != self.owner:
            return None, "expired"
        self.frames += 1
        return self.photo, "ready"

    def stop(self, owner):
        if owner == self.owner:
            self.owner = None

    def invalidate(self, sid, generation):
        if self.owner and self.owner[:2] == (sid, generation):
            self.owner = None

    def close(self):
        self.closed = True
        self.owner = None


class StudyRoutesTests(unittest.TestCase):
    def setUp(self):
        self.provider = FakeProvider()
        self.camera = FakeCamera()
        self.app, self.desk = self.make_app(STUDY_PROVIDER=self.provider, STUDY_CAMERA=self.camera,
                                           STUDY_OCR=lambda photo: "2+2=?", STUDY_API_KEY=None)
        self.client = self.app.test_client()
        self.client.get("/state")

    def make_app(self, **config):
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="study-test")
        app.config.update(config)
        desk = DeskState()
        self.addCleanup(desk.close)

        @app.get("/state")
        def state():
            return jsonify(desk.snapshot(desk.session_id()))

        register(app, desk)
        return app, desk

    def post(self, route, client=None, generation=1, **data):
        client = client or self.client
        return client.post("/api/study/" + route, json={"generation": generation, **data})

    def solve(self, request_id, client=None, **data):
        return self.post("solve", client, request_id=request_id, **data)

    def test_configuration_status_does_not_open_camera_or_call_provider(self):
        status = self.client.get("/api/study/status").json
        self.assertEqual(status, dict(ready=True, error=None, camera="ready", camera_auto=False, ocr=True, models=[], default_model=None))
        self.assertIsNone(self.camera.owner)
        self.assertFalse(self.provider.calls)
        app, _ = self.make_app(STUDY_API_KEY=None, STUDY_MODEL=None, STUDY_OCR=False)
        client = app.test_client()
        self.assertFalse(client.get("/api/study/status").json["ready"])
        response = self.solve("no-key", client, text="2+2=?")
        self.assertEqual((response.status_code, response.json["code"]), (503, "not_configured"))

    @patch("pocket_pi.web.ocr.shutil.which", return_value="/bin/tesseract")
    @patch("pocket_pi.web.ocr.subprocess.run")
    def test_ocr_selects_installed_languages_and_honors_explicit_selection(self, run, which):
        run.return_value.stdout = "Installed languages (3):\neng\nkor\nosd\n"
        self.assertEqual(available_language(), "kor+eng")
        self.assertEqual(available_language("eng"), "eng")
        run.return_value.stdout = "kor\nosd\n"
        self.assertEqual(available_language(), "kor")
        self.assertIsNone(available_language("kor+eng"))
        run.return_value.stdout = "osd\n"
        self.assertIsNone(available_language())
        which.return_value = None
        self.assertIsNone(available_language())

    def test_model_choice_is_per_submission_and_follow_up_keeps_context(self):
        sol, astra, legacy = FakeProvider(), FakeProvider(), FakeProvider()
        with patch("pocket_pi.web.study.OpenAIStudy", side_effect=[sol, astra, legacy]):
            app, _ = self.make_app(STUDY_API_KEY="test-key", STUDY_MODEL="legacy", STUDY_OCR=False)
        client = app.test_client()
        client.get("/state")
        status = client.get("/api/study/status").json
        self.assertEqual(status["models"], ["gpt-6.2-sol", "gpt-6.2-astra", "legacy"])
        self.assertEqual(status["default_model"], "legacy")
        for invalid in ("unlisted", []):
            self.assertEqual(self.solve("first", client, text="1+1", model=invalid).json["code"], "invalid_model")
        solved = lines(self.solve("first", client, text="1+1", model="gpt-6.2-astra"))[-1]
        follow = self.post("follow-up", client, request_id="again", problem_id=solved["problem_id"],
                           text="왜?", model="gpt-6.2-sol")
        self.assertTrue(lines(follow)[-1]["done"])
        self.assertEqual(len(astra.calls), 1)
        self.assertEqual(len(sol.calls[0][0]), 3)
        lines(self.solve("default", client, text="2+2"))
        self.assertEqual(len(legacy.calls), 1)

    def test_photo_only_and_follow_up_with_ocr_unavailable(self):
        app, _ = self.make_app(STUDY_PROVIDER=self.provider, STUDY_OCR=False)
        client = app.test_client()
        client.get("/state")
        status = client.get("/api/study/status").json
        self.assertTrue(status["ready"])
        self.assertFalse(status["ocr"])
        self.assertFalse(self.provider.calls)
        solved = lines(self.solve("photo-only", client, image=photo_data()))[-1]
        self.assertTrue(solved["done"])
        follow = self.post("follow-up", client, request_id="follow", problem_id=solved["problem_id"], text="왜?")
        self.assertTrue(lines(follow)[-1]["done"])
        self.assertEqual(len(self.provider.calls), 2)

    @patch("pocket_pi.web.study.camera_commands")
    def test_auto_camera_detects_late_attachment_without_opening_it(self, commands):
        commands.return_value = ()
        app, _ = self.make_app(CAMERA_DEVICE="auto", STUDY_OCR=False)
        client = app.test_client()
        client.get("/state")
        with patch("pocket_pi.web.camera.subprocess.Popen") as capture:
            self.assertEqual(client.get("/api/study/status").json["camera"], "unavailable")
            self.assertTrue(self.post("camera/start", client, camera_id="waiting").json["ok"])
            commands.return_value = (["ffmpeg", "-i", "/dev/video4"],)
            self.assertEqual(client.get("/api/study/status").json["camera"], "ready")
            commands.return_value = ()
            self.assertEqual(client.get("/api/study/status").json["camera"], "unavailable")
            capture.assert_not_called()

    def test_preview_ocr_and_camera_close_are_local(self):
        uri = "/api/study/camera/frame?generation=1&camera_id=preview"
        self.assertEqual(self.client.get(uri).status_code, 409)
        self.assertEqual(self.post("camera/start", camera_id="preview").status_code, 200)
        self.assertEqual(self.camera.frames, 0)
        with self.client.get(uri) as frame:
            self.assertEqual(frame.content_type, "image/jpeg")
            self.assertEqual(frame.headers["Cache-Control"], "no-store")
        other = self.app.test_client()
        other.get("/state")
        self.assertEqual(self.post("camera/start", other, camera_id="other").status_code, 409)
        self.assertEqual(self.post("ocr", image=photo_data()).json, {"text": "2+2=?"})
        self.assertFalse(self.provider.calls)
        self.assertEqual(self.post("camera/stop", camera_id="preview").status_code, 200)
        self.assertIsNone(self.camera.owner)
        self.assertEqual(self.client.get(uri).status_code, 409)
        self.post("camera/start", camera_id="next")
        self.desk.close()
        self.assertTrue(self.camera.closed)

    def test_text_image_and_follow_up_stay_in_problem_context(self):
        first = lines(self.solve("text", text="2+2=?", history=["do not send this"]))
        self.assertTrue(first[-1]["done"])
        self.assertEqual(first[-1]["answer"], "두 값의 합은 $4$입니다.")
        self.assertEqual(self.provider.calls[0][0], [{"role": "user", "content": [
            {"type": "input_text", "text": "2+2=?"}
        ]}])
        second = lines(self.solve("photo", image=photo_data()))
        problem = second[0]["problem_id"]
        self.assertNotEqual(first[0]["problem_id"], problem)
        original = self.provider.calls[1][0][0]["content"][0]
        self.assertEqual(original["type"], "input_image")
        self.assertEqual(original["detail"], "high")
        jpeg = base64.b64decode(original["image_url"].split(",")[1])
        with Image.open(BytesIO(jpeg)) as decoded:
            self.assertEqual((decoded.format, decoded.size), ("JPEG", (40, 24)))
            self.assertNotIn("exif", decoded.info)
        old = self.post("follow-up", request_id="old", problem_id=first[0]["problem_id"], text="왜?")
        self.assertEqual(old.json["code"], "unknown_problem")
        other = self.app.test_client()
        other.get("/state")
        foreign = self.post("follow-up", other, request_id="foreign", problem_id=problem, text="왜?")
        self.assertEqual(foreign.json["code"], "unknown_problem")
        result = self.post("follow-up", request_id="follow", problem_id=problem, text="왜?")
        self.assertTrue(lines(result)[-1]["done"])
        history = self.provider.calls[-1][0]
        self.assertEqual(history[0]["content"], [original])
        self.assertEqual([message["role"] for message in history], ["user", "assistant", "user"])
        self.assertEqual(history[-1]["content"][0]["text"], "왜?")
        self.post("reset", problem_id=problem)
        after_reset = self.post("follow-up", request_id="reset", problem_id=problem, text="왜?")
        self.assertEqual(after_reset.json["code"], "unknown_problem")
        self.assertEqual(len(self.provider.calls), 3)

    def test_rejects_invalid_inputs_before_provider(self):
        cases = [
            ("missing", {}, 400),
            ("format", {"image": photo_data().replace("image/png", "image/jpeg")}, 400),
            ("decode", {"image": "data:image/jpeg;base64,/9j/2Q=="}, 400),
            ("pixels", {"image": photo_data((4001, 3000))}, 413),
            ("body", {"image": "x" * 4_300_000}, 413),
            ("text", {"text": "가" * 4001}, 400),
        ]
        for request_id, data, status in cases:
            with self.subTest(request_id=request_id):
                result = self.solve(request_id, **data)
                self.assertEqual(result.status_code, status)
        self.assertFalse(self.provider.calls)

    def test_duplicate_cancel_and_disconnect(self):
        response = self.solve("delayed", text="문제")
        iterator = iter(response.response)
        problem = json.loads(next(iterator))["problem_id"]
        next(iterator)
        self.assertEqual(self.solve("delayed", text="다른 글").json["code"], "duplicate")
        self.assertEqual(self.solve("different", text="다른 글").json["code"], "busy")
        self.post("cancel", request_id="delayed")
        self.assertTrue(self.provider.calls[-1][1].is_set())
        terminal = [json.loads(line) for line in iterator]
        response.close()
        self.assertEqual(terminal[-1]["code"], "cancelled")
        self.assertEqual(self.post("follow-up", request_id="invalid", problem_id=problem,
                                   text="왜?").json["code"], "unknown_problem")
        self.post("cancel", request_id="preempt")
        self.assertEqual(self.solve("preempt", text="문제").json["code"], "duplicate")
        abandoned = self.solve("disconnect", text="문제")
        abandoned.close()
        self.assertTrue(lines(self.solve("next", text="문제"))[-1]["done"])
        self.assertEqual(len(self.provider.calls), 2)

    def test_generation_change_rejects_old_output_and_camera(self):
        response = self.solve("in-flight", text="문제")
        iterator = iter(response.response)
        problem = json.loads(next(iterator))["problem_id"]
        next(iterator)
        self.post("camera/start", camera_id="preview")
        sid = self.client.get("/state").json["session_id"]
        self.desk.change(sid, {"character_id": "usagi"})
        self.assertIsNone(self.camera.owner)
        self.assertTrue(self.provider.calls[-1][1].is_set())
        self.assertEqual([json.loads(line) for line in iterator][-1]["code"], "cancelled")
        response.close()
        self.assertEqual(self.solve("stale", text="문제").json["code"], "stale")
        self.assertEqual(self.post("follow-up", request_id="isolated", problem_id=problem,
                                   text="왜?", generation=2).json["code"], "unknown_problem")
        self.assertTrue(lines(self.solve("in-flight", text="새 문제", generation=2))[-1]["done"])

    def test_provider_failure_can_never_commit_partial(self):
        self.provider.failure = StudyProviderError("incomplete", "synthetic truncation")
        result = lines(self.solve("partial", text="문제"))
        self.assertIn("delta", result[1])
        self.assertEqual(result[-1]["code"], "incomplete")
        self.assertFalse(any(row.get("done") for row in result))
        next_turn = self.post("follow-up", request_id="no-problem", problem_id=result[0]["problem_id"], text="왜?")
        self.assertEqual(next_turn.json["code"], "unknown_problem")
        self.provider.failure = ValueError("secret-provider-body")
        result = lines(self.solve("fault", text="문제"))
        self.assertNotIn("secret-provider-body", str(result))

    def test_rate_limit_does_not_call_provider_twice(self):
        for i in range(6):
            self.assertTrue(lines(self.solve(str(i), text="문제"))[-1]["done"])
        result = self.solve("limited", text="문제")
        self.assertEqual((result.status_code, result.json["code"]), (429, "rate_limit"))
        self.assertEqual(len(self.provider.calls), 6)


def event(kind, **data):
    return ("data: " + json.dumps(dict(type=kind, **data)) + "\r\n\r\n").encode()


class Response(BytesIO):
    status = 200
    getheader = lambda self, name, default: "text/event-stream; charset=utf-8"


class FakeConnection:
    def __init__(self, response):
        self.response = response
        self.closed = False
        self.sock = self
        self.sent = None

    def connect(self):
        pass

    def settimeout(self, timeout):
        pass

    def request(self, method, path, body, headers):
        self.sent = method, path, json.loads(body), headers

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


class StudyTransportTests(unittest.TestCase):
    def stream(self, connection, cancel=None):
        key = "synthetic-key-for-tests-only"
        with patch("pocket_pi.web.study_provider.ssl.create_default_context", return_value=None):
            provider = OpenAIStudy(key, "synthetic-vision-model", connection_factory=lambda *a, **kw: connection)
            return list(provider.stream([{"role": "user", "content": "2+2=?"}], cancel or threading.Event()))

    def test_exhausted_credit_is_reported_without_upstream_message(self):
        failure = dict(code="credit_balance_exhausted", message="private upstream details")
        for record in (event("error", error=failure), event("error", **failure),
                       event("response.failed", response=dict(error=failure))):
            with self.subTest(record=record), self.assertRaises(StudyProviderError) as error:
                self.stream(FakeConnection(Response(record)))
            self.assertEqual(error.exception.code, "billing")
            self.assertNotIn(failure["message"], str(error.exception))

    def test_sse_accepts_only_complete_matching_text(self):
        completion = dict(status="completed", output=[dict(
            type="message", role="assistant", status="completed", content=[dict(type="output_text", text="4")]
        )])
        delta = event("response.output_text.delta", delta="4")
        done = event("response.completed", response=completion)
        response = Response(b": keepalive\r\n\r\n" + delta + done)
        connection = FakeConnection(response)
        self.assertEqual(self.stream(connection), ["4"])
        self.assertTrue(connection.closed and response.closed)
        method, path, payload, headers = connection.sent
        self.assertEqual((method, path), ("POST", "/v1/responses"))
        self.assertEqual(payload["model"], "synthetic-vision-model")
        self.assertTrue(payload["stream"])
        self.assertFalse(payload["store"])
        self.assertEqual(headers["Accept"], "text/event-stream")
        for raw in [delta, delta + done.removesuffix(b"\r\n"), done, delta + event("response.incomplete")]:
            with self.subTest(raw=raw), self.assertRaises(StudyProviderError) as error:
                self.stream(FakeConnection(Response(raw)))
            self.assertEqual(error.exception.code, "incomplete")

    def test_rejects_status_without_reading_raw_error_and_checks_cancel_first(self):
        for status, expected in [(401, "authorization"), (404, "model_or_input"), (429, "rate_limit"),
                                 (504, "timeout"), (502, "upstream")]:
            with self.subTest(status=status), self.assertRaises(StudyProviderError) as error:
                response = Response(b"secret-provider-body")
                response.status = status
                self.stream(FakeConnection(response))
            self.assertEqual(error.exception.code, expected)
            self.assertNotIn("secret-provider-body", str(error.exception))
        token = threading.Event()
        token.set()
        connection = FakeConnection(Response(b""))
        with self.assertRaises(CancelledError):
            self.stream(connection, token)
        self.assertIsNone(connection.sent)

    @patch("pocket_pi.web.camera.shutil.which", return_value="/usr/bin/ffmpeg")
    def test_native_preview_uses_720p_without_reencoding(self, _which):
        fast, fallback = camera_commands("/dev/video0")
        for flag, value in [("-input_format", "mjpeg"), ("-video_size", "1280x720"),
                            ("-framerate", "30"), ("-c:v", "copy"), ("-flush_packets", "1")]:
            self.assertEqual(fast[fast.index(flag) + 1], value)
        self.assertEqual(fast[-1], "pipe:1")
        self.assertNotIn("-input_format", fallback)
        self.assertEqual(fallback[fallback.index("-c:v") + 1], "mjpeg")

    def test_camera_frame_boundaries_can_span_reads(self):
        pending = bytearray()
        self.assertEqual(list(_jpeg_frames(pending, b"garbage\xff")), [])
        self.assertEqual(list(_jpeg_frames(pending, b"\xd8abc\xff")), [])
        self.assertEqual(list(_jpeg_frames(pending, b"\xd9\xff\xd8def\xff\xd9")),
                         [b"\xff\xd8abc\xff\xd9", b"\xff\xd8def\xff\xd9"])

    def test_server_camera_lease_starts_once_and_expires(self):
        camera = ServerCamera((["synthetic-camera-command"],))
        first, second = ("a", 1, "preview"), ("b", 1, "preview")
        with patch("pocket_pi.web.camera.time.monotonic") as now, patch(
            "pocket_pi.web.camera.threading.Thread",
        ) as thread:
            now.return_value = 10
            self.assertTrue(camera.start(first))
            self.assertFalse(camera.start(second))
            thread.assert_not_called()
            self.assertEqual(camera.frame(first), (None, "starting"))
            self.assertEqual(camera.frame(first), (None, "starting"))
            thread.assert_called_once()
            stop = thread.call_args.kwargs["args"][1]
            self.assertFalse(stop.is_set())
            now.return_value = 16
            self.assertEqual(camera.frame(first), (None, "expired"))
            self.assertTrue(camera.start(second))
            self.assertTrue(stop.is_set())
            camera.close()
            thread.return_value.join.assert_called_once_with(timeout=3)


if __name__ == "__main__":
    unittest.main()
