"""Regression checks across Flask session state and the web input service."""

import unittest

from web_integration_fixture import Fixture


class DemoIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.fixture = self.enterContext(Fixture(
            DEVICE_MODE="fake", DEVICE_AUTOSTART=False, DEVICE_CLOCK=lambda: self.now,
        ))
        self.client = self.fixture.app.test_client()
        self.state = self.client.get("/api/state").json
        self.assertTrue(self.status()["owns_input"])
        self.addCleanup(lambda: self.assertEqual(self.fixture.external.calls, []))

    def status(self, epoch=1, since=0):
        response = self.client.get("/api/devices/status", query_string={
            "foreground": 1, "client": "tab", "context_epoch": epoch, "since": since,
        })
        self.assertEqual(response.status_code, 200)
        return response.json

    def button(self, pressed):
        response = self.client.post("/api/devices/fake", json={
            "device_id": "joystick_button", "type": "button", "data": {"pressed": pressed},
        })
        self.assertEqual(response.status_code, 200, response.json)
        self.now += 0.06

    def assert_button_event(self, status, action):
        [event] = status["events"]
        self.assertEqual(event["type"], "joystick")
        self.assertEqual(event["value"]["action"], action)
        self.assertEqual(event["value"]["input_seq"], status["readings"]["joystick_button"]["seq"])
        self.assertEqual(event["session_id"], self.state["session_id"])
        self.assertEqual(event["generation"], self.state["generation"])
        self.assertEqual(event["context_epoch"], 1)

    def test_button_release_distinguishes_short_and_long_across_context_change(self):
        self.button(False)
        self.button(True)
        self.assertEqual(self.status()["events"], [])
        self.button(False)
        status = self.status()
        self.assert_button_event(status, "activate")
        cursor = status["cursor"]
        self.button(True)
        self.now += 0.7
        self.assertEqual(self.status(since=cursor)["events"], [])
        self.button(False)
        self.assert_button_event(self.status(since=cursor), "back")

        self.button(True)
        self.assertTrue(self.status(epoch=2)["owns_input"])
        self.button(False)
        self.assertEqual(self.status(epoch=2)["events"], [])
