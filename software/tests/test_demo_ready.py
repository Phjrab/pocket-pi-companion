import contextlib
import io
import json
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import demo_ready as demo


class DemoReadyTests(unittest.TestCase):
    def test_config_paths_are_relative_to_config_and_live_is_explicit(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "demo.json"
            raw = {"originals_root": "originals", "profile": "voice.json"}
            path.write_text(json.dumps(raw))
            config = demo.load_config(path)
            self.assertEqual(config["originals_root"], path.parent / "originals")
            self.assertEqual(config["devices"], "none")

            for extra in ({"devices": "live"}, {"device_profile": "wiring.json"},
                          {"devices": "replay"}, {"port": True}, {"OPENAI_API_KEY": "sentinel"}):
                with self.subTest(extra=extra):
                    path.write_text(json.dumps({**raw, **extra}))
                    with self.assertRaises(ValueError):
                        demo.load_config(path)

    def test_audio_accepts_a_real_listed_name_only(self):
        listing = "default\n    System device\nplughw:CARD=C920,DEV=0\n    USB Audio\n"
        with patch.object(demo.subprocess, "run", return_value=Mock(stdout=listing)) as run:
            self.assertTrue(demo.audio_listed("arecord", "plughw:CARD=C920,DEV=0"))
            self.assertFalse(demo.audio_listed("arecord", "plughw:CARD=C920,DEV=1"))
            self.assertFalse(demo.audio_listed("arecord", "USB Audio"))
        self.assertEqual(run.call_args.args[0], ["arecord", "-L"])

    def test_occupied_model_is_reused_only_when_alias_matches(self):
        endpoint = Mock(host="127.0.0.1", port=18080, model="local")
        config = {"port": 8802, "llama": {"executable": Path("unused"), "model_file": Path("unused")}}
        with contextlib.redirect_stdout(io.StringIO()), patch.object(demo, "port_available", return_value=False):
            with patch.object(demo, "read_http", return_value={"data": [{"id": "local"}]}):
                check = demo.Preflight()
                self.assertIsNone(check.models(config, [endpoint]))
                self.assertFalse(check.failed)

            with patch.object(demo, "read_http", return_value={"data": [{"id": "different"}]}):
                check = demo.Preflight()
                self.assertIsNone(check.models(config, [endpoint]))
                self.assertTrue(check.failed)

    def test_reset_only_restarts_owned_web_and_stop_releases_owned_model(self):
        supervisor = demo.Demo()
        children = [Mock(), Mock(), Mock()]
        for child in children:
            child.poll.return_value = None
        endpoint = Mock(host="127.0.0.1", port=18080)
        config = {"port": 8802, "devices": "none"}

        def advance(_seconds):
            if start.call_count == 2:
                supervisor.interrupt(signal.SIGQUIT, None)
            else:
                supervisor.interrupt(signal.SIGTERM, None)

        with (
            patch.object(supervisor, "start", side_effect=children) as start,
            patch.object(supervisor, "until", return_value=True),
            patch.object(demo, "serves_model", return_value=False),
            patch.object(demo, "port_available", return_value=True),
            patch.object(demo, "model_command", return_value=["fake-model"]),
            patch.object(demo.time, "sleep", side_effect=advance),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(supervisor.run(config, endpoint, ()), 0)
        self.assertEqual(start.call_count, 3)
        for child in children:
            child.terminate.assert_called_once_with()

    def test_hung_owned_child_is_reaped(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("child", 0), 0]
        demo.stop(child, grace=0)
        child.terminate.assert_called_once_with()
        child.kill.assert_called_once_with()
        self.assertEqual(child.wait.call_count, 2)
