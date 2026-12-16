#!/usr/bin/env python3
"""Preflight and supervise a foreground Pocket Pi web demonstration."""

import argparse
import http.client
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MODES = ("none", "fake", "replay", "live")
PATH_KEYS = ("originals_root", "profile", "settings", "device_profile", "replay")
MAX_RESPONSE = 256 * 1024


def report(level, message):
    print(f"[{level}] {message}", flush=True)


def read_object(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("JSON object required")
    return data


def absolute_path(value, base):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("Invalid file path")
    # Keep the final path component intact so the originals verifier can reject symlinks.
    return base / Path(value).expanduser()


def load_config(path):
    data = read_object(path)
    extra = {"devices", "port", "camera_device", "llama"}
    if data.keys() - (set(PATH_KEYS) | extra) or not {"originals_root", "profile"} <= data.keys():
        raise ValueError("Required originals_root and profile, or unknown option")
    config = {"devices": "none", "port": 8802, **data}
    for key in PATH_KEYS:
        value = config.get(key)
        config[key] = absolute_path(value, path.parent) if value is not None else None
    for key in ("originals_root", "profile"):
        if config[key] is None:
            raise ValueError(f"{key} is required")
    if config["devices"] not in MODES or type(config["port"]) is not int or not 1 <= config["port"] <= 65535:
        raise ValueError("Invalid devices or port")
    for mode, key in (("replay", "replay"), ("live", "device_profile")):
        if (config["devices"] == mode) != (config[key] is not None):
            raise ValueError(f"{key} is required only for devices={mode}")
    camera = config.get("camera_device")
    if camera is not None and (not isinstance(camera, str) or not camera or "\0" in camera):
        raise ValueError("Invalid camera_device")
    llama = config.get("llama")
    if llama is not None:
        if not isinstance(llama, dict) or llama.keys() != {"executable", "model_file"}:
            raise ValueError("llama requires executable and model_file")
        config["llama"] = {key: absolute_path(value, path.parent) for key, value in llama.items()}
    return config


def read_http(host, port, path):
    """Bounded direct loopback GET, without proxy, redirects or a generation request."""
    connection = http.client.HTTPConnection(host, port, timeout=0.5)
    try:
        connection.request("GET", path, headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status == 200:
            body = response.read(MAX_RESPONSE + 1)
            if len(body) <= MAX_RESPONSE:
                data = json.loads(body)
                if isinstance(data, dict):
                    return data
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        pass
    finally:
        connection.close()
    return {}


def port_available(host, port):
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def serves_model(endpoint):
    models = read_http(endpoint.host, endpoint.port, "/v1/models").get("data")
    return isinstance(models, list) and any(
        isinstance(model, dict) and model.get("id") == endpoint.model for model in models
    )


def readable_file(path):
    return path.is_file() and os.access(path, os.R_OK) and path.stat().st_size > 0


def audio_listed(command, device):
    """Inspect ALSA names without recording, playing, or opening a PCM stream."""
    try:
        result = subprocess.run([command, "-L"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                errors="replace", timeout=4, check=True)
    except (OSError, subprocess.SubprocessError):
        return False
    for line in result.stdout.splitlines():
        if line == device or (line.startswith(device + ",DEV=") and ":CARD=" in device and ",DEV=" not in device):
            return True
    return False


class Preflight:
    def __init__(self):
        self.failed = False

    def check(self, success, label, detail):
        report("OK" if success else "FAIL", f"{label}: {detail}")
        self.failed |= not success

    def profile(self, config):
        from pocket_pi.settings import DEFAULTS, Settings
        from pocket_pi.voice import LocalLLM, validate_text_chat_config, validate_voice_config

        profile = read_object(config["profile"])
        text = profile.get("text_chat", {})
        voice, audio = profile.get("voice", {}), profile.get("audio", {})
        text_on = validate_text_chat_config(text)
        voice_on = validate_voice_config(voice, audio)
        preferences = Settings(config["settings"]).values if config["settings"] else DEFAULTS
        if config["settings"]:
            self.check(config["settings"].is_file(), "Settings", "explicit, existing Pocket preferences file")
        report("OK", f"Voice profile: text {'enabled' if text_on or voice_on else 'disabled'}, "
                     f"microphone {'enabled' if voice_on else 'disabled'}")

        endpoints = {}
        if text_on:
            local = LocalLLM(endpoint=text["endpoint"])
            endpoints[(local.host, local.port, local.model)] = local
        if voice_on:
            local = LocalLLM(endpoint=voice.get("llm_endpoint", "http://127.0.0.1:8080/v1/chat/completions"),
                             model=voice.get("llm_model", "local"))
            endpoints[(local.host, local.port, local.model)] = local
            self.audio(voice, audio, preferences)
        return list(endpoints.values())

    def audio(self, voice, audio, preferences):
        from pocket_pi.voice import VoiceError, playback_device

        self.check(shutil.which(voice["whisper_executable"]) is not None,
                   "Whisper", "configured executable on PATH or an executable path")
        for key, label in (("whisper_model", "Whisper model"), ("whisper_vad_model", "Whisper VAD")):
            if key in voice:
                self.check(readable_file(Path(voice[key])), label, "readable, nonempty file")
        self.check(shutil.which(voice["tts_command"][0]) is not None,
                   "TTS", "configured wrapper executable")
        tts_voice = Path(voice["tts_voice"])
        if tts_voice.suffix == ".onnx" or "/" in voice["tts_voice"]:
            self.check(readable_file(tts_voice), "TTS voice", "readable, nonempty file")
        capture = audio.get("capture_device", "default")
        self.check(audio_listed("arecord", capture), "Microphone", "configured device listed by arecord -L")
        try:
            output = playback_device(audio.get("playback_device", "default"))
        except VoiceError:
            output = None
        self.check(bool(output and audio_listed("aplay", output) and preferences["volume"]),
                   "Audio output", "configured device listed by aplay -L and Pocket volume above zero")

    def devices(self, config):
        from pocket_pi.web.camera import camera_commands
        from pocket_pi.web.hardware.input import LogReplay
        from pocket_pi.web.hardware.profile import load_profile

        mode = config["devices"]
        report("OK", f"Device mode: {mode}")
        enabled = {}
        if mode == "replay":
            self.check(bool(LogReplay(config["replay"]).rows), "Replay", "valid JSONL with at least one sample")
        if mode == "live":
            enabled = load_profile(config["device_profile"])
            self.check(bool(enabled), "Device profile", "validated I²C addresses, BCM pins and selected devices")
            if "adc" in enabled:
                adc = enabled["adc"]
                node = f'/dev/spidev{adc["bus"]}.{adc["cs"]}'
                self.check(os.access(node, os.R_OK | os.W_OK), "SPI", "configured adapter accessible")
            buses = {spec["bus"] for spec in enabled.values() if "address" in spec}
            for bus in sorted(buses):
                self.check(os.access(f"/dev/i2c-{bus}", os.R_OK | os.W_OK), "I²C",
                           f"bus {bus} accessible")
            packages = set()
            if "adc" in enabled:
                packages.add("spidev")
            if buses:
                packages.add("smbus2")
            if {"question_button", "joystick_button", "keypad", "buzzer", "led"} & enabled.keys():
                packages.update(("gpiozero", "lgpio"))
                gpio = any(os.access(node, os.R_OK | os.W_OK) for node in Path("/dev").glob("gpiochip*"))
                self.check(gpio, "GPIO", "at least one accessible gpiochip")
            if "dht11" in enabled:
                packages.update(("board", "adafruit_dht"))
            for package in sorted(packages):
                self.check(importlib.util.find_spec(package) is not None, "Driver", package)
            report("INFO", "Actual live device status is checked after startup without opening devices twice.")
        camera = config.get("camera_device")
        if camera:
            supported = bool(camera_commands(camera))
            accessible = camera == "rpicam" or os.access(camera, os.R_OK | os.W_OK)
            self.check(supported and accessible, "Camera", "capture tool and configured device access")
        else:
            report("SKIP", "Camera: disabled")
        return tuple(enabled)

    def study(self):
        from pocket_pi.chat_provider import validate_key, validate_selection
        from pocket_pi.web.ocr import available_language

        study_model = os.getenv("STUDY_MODEL") or os.getenv("POCKET_STUDY_MODEL")
        study_key = os.getenv("STUDY_API_KEY") or os.getenv("OPENAI_API_KEY")
        if not study_model or not study_key:
            report("SKIP", "Study API: key or model missing; local OCR can run independently")
        else:
            try:
                validate_key(study_key)
                validate_selection("openai", study_model)
            except ValueError:
                report("CHECK", "Study API: check the key or model format in the server environment")
            else:
                report("OK", "Study API: key and model format accepted; API access was not tested")

        requested = os.getenv("POCKET_STUDY_OCR_LANG")
        language = available_language(requested)
        if language and requested:
            report("OK", "Local OCR: requested language data available")
        elif language == "kor+eng":
            report("OK", "Local OCR: Korean and English language data available (kor+eng)")
        elif language in ("kor", "eng"):
            report("CHECK", f"Local OCR: {language} available; install both kor and eng for bilingual OCR")
        elif not shutil.which("tesseract"):
            report("SKIP", "Local OCR: Tesseract missing; use direct photo submission if the Study API is set up")
        else:
            report("CHECK", "Local OCR: check installed language data and POCKET_STUDY_OCR_LANG")

    def models(self, config, endpoints):
        managed = config.get("llama")
        planned = None
        if managed and len(endpoints) != 1:
            self.check(False, "Managed model", "one shared text/voice endpoint is required")
            return None
        for endpoint in endpoints:
            same_port = endpoint.port == config["port"]
            if same_port:
                self.check(False, "Model", "web and local model must use different ports")
            elif serves_model(endpoint):
                report("OK", "Local model: configured alias found; reuse existing server")
            elif not managed or not port_available(endpoint.host, endpoint.port):
                self.check(False, "Model", "configured alias is absent; check the existing server and port")
            else:
                exe = managed["executable"]
                self.check(exe.is_file() and os.access(exe, os.X_OK), "llama-server", "executable available")
                self.check(readable_file(managed["model_file"]), "Model weights", "readable, nonempty file")
                planned = endpoint
        return planned

    def run(self, config):
        from pocket_pi.original_ascii import verify

        try:
            verify(config["originals_root"])
        except (OSError, ValueError):
            self.check(False, "Originals", "verify the private creator archive and all three character folders")
        else:
            report("OK", "Originals: all three characters verified")
        self.check(port_available("127.0.0.1", config["port"]), "Web port",
                   f"127.0.0.1:{config['port']} must be free")
        endpoints = self.profile(config)
        devices = self.devices(config)
        self.study()
        return self.models(config, endpoints), devices


def web_command(config):
    command = [sys.executable, "-m", "pocket_pi.web.application", "--port", str(config["port"]),
               "--devices", config["devices"]]
    for key in (*PATH_KEYS, "camera_device"):
        if value := config.get(key):
            command.extend(("--" + key.replace("_", "-"), str(value)))
    return command


def model_command(config, endpoint):
    llama = config["llama"]
    return [str(llama["executable"]), "-m", str(llama["model_file"]), "--host", endpoint.host,
            "--port", str(endpoint.port), "--alias", endpoint.model, "-ngl", "0", "-t", "3",
            "-tb", "3", "-c", "2048", "-np", "1", "--jinja", "--chat-template-kwargs",
            '{"enable_thinking":false}', "--no-webui"]


def stop(process, grace):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


class Demo:
    def __init__(self):
        self.stopping = False
        self.reset = False

    def interrupt(self, signum, _frame):
        if signum == signal.SIGQUIT:
            self.reset = True
        else:
            self.stopping = True

    def until(self, process, check, timeout):
        deadline = time.monotonic() + timeout
        while not self.stopping and process.poll() is None and time.monotonic() < deadline:
            if check():
                return True
            time.sleep(0.15)
        return False

    def start(self, command, env):
        return subprocess.Popen(command, cwd=ROOT, env=env, start_new_session=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def run(self, config, endpoint, devices):
        if self.stopping:
            return 0
        env = {key: value for key, value in os.environ.items()
               if key not in {"POCKET_ORIGINALS_ROOT", "POCKET_PROFILE", "POCKET_SETTINGS", "PYTHONPATH"}}
        env["PYTHONPATH"] = str(ROOT)
        port = config["port"]
        model = web = None
        try:
            if endpoint and not serves_model(endpoint):
                if not port_available(endpoint.host, endpoint.port):
                    report("FAIL", "Local model port was claimed during startup.")
                    return 1
                model_env = {key: value for key, value in env.items()
                             if key not in {"OPENAI_API_KEY", "STUDY_API_KEY"}}
                model_env.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
                report("INFO", "Starting dedicated llama-server (up to 90 seconds).")
                model = self.start(model_command(config, endpoint), model_env)
                if not self.until(model, lambda: serves_model(endpoint), 90):
                    if not self.stopping:
                        report("FAIL", "Dedicated local model did not become ready.")
                    return 0 if self.stopping else 1
            while not self.stopping:
                self.reset = False
                if not port_available("127.0.0.1", port):
                    report("FAIL", "Web port unavailable; check the existing process.")
                    return 1
                web = self.start(web_command(config), env)
                if not self.until(web, lambda: "stage_character" in read_http("127.0.0.1", port, "/api/state"), 20):
                    if not self.stopping:
                        report("FAIL", "Web app did not become ready.")
                    return 0 if self.stopping else 1
                if devices:
                    status = read_http("127.0.0.1", port, "/api/devices/status")
                    hardware = status.get("hardware", {})
                    pending = [name for name in devices if hardware.get(name, {}).get("state") != "ready"]
                    if pending:
                        report("CHECK", "Review selected devices in Sensors: " + ", ".join(pending))
                    else:
                        report("OK", "Selected live drivers report ready; check physical input in the browser.")
                report("READY", f"http://127.0.0.1:{port}/  Ctrl+C: stop  Ctrl+\\: restart web")
                while not (self.stopping or self.reset):
                    if web.poll() is not None or (model is not None and model.poll() is not None):
                        report("FAIL", "A managed process exited; see the recovery instructions.")
                        return 1
                    time.sleep(0.2)
                stop(web, grace=10)
                web = None
            return 0
        finally:
            try:
                stop(web, grace=10)
            finally:
                stop(model, grace=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("doctor", "run"))
    parser.add_argument("--config", type=Path, required=True, help="Path to the private demo JSON")
    args = parser.parse_args()
    try:
        if importlib.util.find_spec("flask") is None or importlib.util.find_spec("PIL") is None:
            report("FAIL", "Use a Python environment with the Pocket Pi web extras installed.")
            return 1
        config = load_config(args.config.expanduser().absolute())
        preflight = Preflight()
        endpoint, devices = preflight.run(config)
        if preflight.failed:
            return 1
        if args.action == "doctor":
            report("OK", "Preflight complete. Live inputs, camera frames and audible playback require a rehearsal.")
            return 0
        demo = Demo()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGQUIT, signal.SIGHUP):
            signal.signal(sig, demo.interrupt)
        return demo.run(config, endpoint, devices)
    except (ValueError, TypeError, OSError, ImportError, RecursionError):
        # User configuration and child outputs can contain private paths or credentials.
        report("FAIL", "Could not read, validate, or start the demo; check the configuration against the runbook.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
