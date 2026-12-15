"""An explicit, expiring lease for the single server-side camera."""
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import threading
import time

_LEASE_SECONDS = 5
_MAX_FRAME_BYTES = 3 * 1024 * 1024


def usb_webcam():
    for folder in ("by-id", "by-path"):
        for link in sorted((Path("/dev/v4l") / folder).glob("*usb*-video-index0")):
            if link.is_char_device():
                return str(link)
    # Some minimal installations omit the udev symlinks.
    for node in sorted(Path("/sys/class/video4linux").glob("video*")):
        try:
            if ((node / "device/driver").resolve().name == "uvcvideo"
                    and (node / "index").read_text().strip() == "0"):
                device = Path("/dev") / node.name
                if device.is_char_device():
                    return str(device)
        except OSError:
            continue
    return None


def camera_commands(device):
    if device == "auto":
        device = usb_webcam()
    if os.name != "posix":
        return ()
    if device == "rpicam":
        program = shutil.which("rpicam-vid")
        if program:
            return ([program, "--timeout", "0", "--nopreview", "--codec", "mjpeg",
                     "--width", "1280", "--height", "960", "--framerate", "5", "--output", "-"],)
    if isinstance(device, str) and re.fullmatch(r"/dev/(?:video\d+|v4l/(?:by-id|by-path)/[^/\0]+)", device):
        program = shutil.which("ffmpeg")
        if program:
            start = [program, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "v4l2"]
            source = ["-i", str(Path(device)), "-an"]
            output = ["-f", "image2pipe", "pipe:1"]
            # Request native 720p MJPEG. Probe a single packet and flush each
            # JPEG as soon as it arrives. Keep the CPU encoder as a fallback.
            return (
                [*start, "-probesize", "32", "-analyzeduration", "1", "-fpsprobesize", "0",
                 "-input_format", "mjpeg", "-video_size", "1280x720", "-framerate", "30",
                 *source, "-c:v", "copy", "-bsf:v", "mjpeg2jpeg", "-flush_packets", "1", *output],
                [*start, *source, "-vf", "fps=5", "-c:v", "mjpeg", "-q:v", "3", *output],
            )
    return ()


def _jpeg_frames(buffer, chunk):
    buffer.extend(chunk)
    while True:
        start = buffer.find(b"\xff\xd8")
        if start < 0:
            del buffer[:-1]
            return
        del buffer[:start]
        end = buffer.find(b"\xff\xd9", 2)
        if end < 0:
            if len(buffer) > _MAX_FRAME_BYTES:
                del buffer[:-1]
            return
        size = end + 2
        if size <= _MAX_FRAME_BYTES:
            yield bytes(buffer[:size])
        del buffer[:size]


class ServerCamera:
    def __init__(self, commands):
        self._commands = commands
        self._lock = threading.Lock()
        self._owner = self._worker = self._stop = self._latest = None
        self._expires = self._frame_at = self._retry_at = 0
        self._mode = 0
        self._closed = False

    def start(self, owner):
        now = time.monotonic()
        with self._lock:
            if self._closed:
                return False
            if now >= self._expires:
                self._release()
            if self._owner not in (None, owner):
                return False
            self._owner, self._expires = owner, now + _LEASE_SECONDS
            return True

    def frame(self, owner):
        now = time.monotonic()
        with self._lock:
            if self._closed or self._owner != owner or now >= self._expires:
                return None, "expired"
            self._expires = now + _LEASE_SECONDS
            if self._worker is None and now >= self._retry_at:
                self._stop = threading.Event()
                self._worker = threading.Thread(target=self._capture, args=(owner, self._stop),
                                                name="study-camera", daemon=True)
                self._worker.start()
            if self._latest is not None and now - self._frame_at < 2:
                return self._latest, "ready"
            return None, "unavailable" if now < self._retry_at else "starting"

    def _release(self):
        self._owner = self._latest = None
        self._expires = self._retry_at = 0
        self._mode = 0
        if self._stop:
            self._stop.set()

    def stop(self, owner):
        with self._lock:
            if self._owner == owner:
                self._release()

    def invalidate(self, sid, generation):
        with self._lock:
            if self._owner and self._owner[:2] == (sid, generation):
                self._release()

    def close(self):
        with self._lock:
            self._closed = True
            self._release()
            worker = self._worker
        if worker:
            worker.join(timeout=3)

    def _capture(self, owner, stop):
        process = None
        failed = False
        last_frame = time.monotonic()
        buffer = bytearray()
        try:
            with self._lock:
                commands = self._commands() if callable(self._commands) else self._commands
                if not commands:
                    raise OSError("Waiting for webcam")
                command = commands[self._mode % len(commands)]
            if stop.is_set():
                return
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
            fd = process.stdout.fileno()
            while not stop.is_set():
                now = time.monotonic()
                with self._lock:
                    if self._owner != owner or now >= self._expires:
                        break
                if now - last_frame > 8:
                    raise OSError("Camera frame timed out")
                if not select.select([fd], [], [], .2)[0]:
                    continue
                chunk = os.read(fd, 65536)
                if not chunk:
                    raise OSError("Camera stopped")
                for frame in _jpeg_frames(buffer, chunk):
                    last_frame = time.monotonic()
                    with self._lock:
                        if self._owner == owner and not stop.is_set():
                            self._latest, self._frame_at = frame, last_frame
        except (OSError, ValueError):
            failed = True
        finally:
            try:
                if process is not None:
                    if process.poll() is None:
                        process.terminate()
                    try:
                        process.wait(timeout=.8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=.8)
            except (OSError, subprocess.TimeoutExpired):
                pass
            finally:
                if process is not None:
                    process.stdout.close()
                with self._lock:
                    self._worker = self._stop = None
                    if self._owner == owner and not stop.is_set():
                        self._latest = None
                        self._retry_at = time.monotonic() + 3 if failed else 0
                        if failed:
                            self._mode += 1
