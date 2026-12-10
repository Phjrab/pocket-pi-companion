import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from flask import Flask

from pocket_pi.web.devices import register
from pocket_pi.web.hardware import selftest
from pocket_pi.web.hardware.outputs import Outputs
from pocket_pi.web.state import DeskState


class Clock:
    now = 100.

    def __call__(self):
        return self.now


class SelfTestTests(unittest.TestCase):
    def make(self, mode="fake"):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        app = Flask(__name__, template_folder=str(Path(selftest.__file__).parents[1] / "templates"))
        app.config.update(TESTING=True, SECRET_KEY="generated-test-only", DEVICE_MODE=mode, DEVICE_AUTOSTART=False,
                          DEVICE_CLOCK=Clock(), SELFTEST_DIR=self.folder.name)
        desk = DeskState()
        register(app, desk)
        self.addCleanup(desk.close)
        return app.test_client(), app.extensions["devices"]

    def fake(self, client, device, kind, **data):
        self.assertEqual(200, client.post("/api/devices/fake", json=dict(device_id=device, type=kind, data=data)).status_code)

    def test_page_and_monitor_keep_presses_between_polls(self):
        client, _ = self.make()
        self.assertIn("하드웨어 자가진단", client.get("/selftest").get_data(as_text=True))
        for key in (0, 5):
            self.fake(client, "keypad", "keypad", keys=[key])
            self.fake(client, "keypad", "keypad", keys=[])
        self.fake(client, "joystick_button", "button", pressed=True)
        self.fake(client, "joystick_button", "button", pressed=False)
        for raw in (600, 250):
            self.fake(client, "light_relative", "light_relative", percent=raw / 10.23, raw=raw)
        for raw_y in (512, 3, 1020):
            self.fake(client, "joystick", "joystick", x=None, raw_x=None, y=(raw_y - 512) / 512, raw_y=raw_y)
        seen = client.get("/api/selftest/status").json["seen"]
        self.assertEqual(seen["keys"], [0, 5])
        self.assertEqual(seen["buttons"], ["joystick_button"])
        self.assertEqual(seen["light"], {"min": 250, "max": 600, "delta": 350})
        self.assertEqual(seen["axes"], {"y": {"min": 3, "max": 1020}})
        self.assertEqual(200, client.post("/api/selftest/reset", json={}).status_code)
        self.assertEqual(client.get("/api/selftest/status").json["seen"],
                         {"keys": [], "buttons": [], "light": None, "axes": {}})

    def test_outputs_need_live_ready_devices(self):
        client, _ = self.make()
        response = client.post("/api/selftest/output", json={"device": "buzzer"})
        self.assertEqual(409, response.status_code)

    def test_live_outputs_use_existing_queue_led_window_and_oled_override(self):
        _, service = self.make("none")
        service.mode = "live"
        service.hardware = {name: {"state": "ready", "reason": ""} for name in ("buzzer", "led", "oled")}
        self.assertEqual(service.selftest_output("buzzer")["device"], "buzzer")
        self.assertEqual(service.outputs.queue[0][1], "selftest")
        with self.assertRaises(BlockingIOError):
            service.selftest_output("buzzer")
        service.selftest_output("led")
        self.assertEqual(service.outputs.led_until, 100 + selftest.OUTPUT_SECONDS)
        service.selftest_output("oled")
        outputs = Outputs(Mock())
        outputs.selftest_frame, outputs.selftest_until = selftest.checkerboard(), 5
        live = Mock()
        live.output.side_effect = lambda name: [] if name == "buzzer" else Mock()
        self.assertEqual(outputs.advance(live, 4), selftest.checkerboard())
        self.assertNotEqual(outputs.advance(live, 6), selftest.checkerboard())
        with self.assertRaises(PermissionError):
            service.hardware["led"] = {"state": "disabled", "reason": ""}
            service.selftest_output("led")

    def test_results_are_validated_and_saved_with_commit_and_profile(self):
        client, _ = self.make()
        results = {"buzzer": {"status": "PASS", "detail": "사람 확인: 예"}, "dht11": {"status": "DISABLED", "detail": ""}}
        saved = client.post("/api/selftest/result", json={"results": results})
        self.assertEqual(200, saved.status_code, saved.json)
        path = Path(saved.json["saved"])
        self.assertEqual(path.parent, Path(self.folder.name))
        self.assertRegex(path.name, r"^selftest-\d{8}-\d{6}\.json$")
        record = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(record["results"], results)
        self.assertEqual(record["mode"], "fake")
        self.assertIn("commit", record)
        self.assertIn("hardware", record)
        for bad in ({"buzzer": {"status": "OK"}}, {"speaker": {"status": "PASS"}}, {}):
            self.assertEqual(400, client.post("/api/selftest/result", json={"results": bad}).status_code)

    def test_checkerboard_and_revision_file(self):
        frame = selftest.checkerboard()
        self.assertEqual(len(frame), 1024)
        self.assertEqual((frame[0], frame[8], frame[128], frame[136]), (0xFF, 0, 0, 0xFF))
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "REVISION").write_text("b298c9ec5b296b23e29b3c7e04dcd80000cf40cd\n")
            package = Path(root) / "software" / "pocket_pi" / "web" / "hardware"
            package.mkdir(parents=True)
            self.assertEqual(selftest.revision(package / "selftest.py"), "b298c9ec5b296b23e29b3c7e04dcd80000cf40cd")
