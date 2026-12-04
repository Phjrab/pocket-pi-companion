#!/usr/bin/env python3
"""Open or raise the Pi's dedicated fullscreen Pocket Pi window."""
import json
from pathlib import Path
import subprocess
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

HOME_URL = "http://127.0.0.1:8802/"
PROFILE = Path.home() / ".local/share/pocket-pi-web/chromium"


def main():
    subprocess.run(["systemctl", "--user", "start", "pocket-pi-demo-local-886e89a.service",
                    "pocket-desk-live-ui.service", "pocket-desk-home.service"], check=True)
    client = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        try:
            port = int((PROFILE / "DevToolsActivePort").read_text().splitlines()[0])
            debugger = f"http://127.0.0.1:{port}"
            with client.open(debugger + "/json/list", timeout=2) as response:
                pages = json.load(response)
            for page in pages:
                if page["type"] == "page" and page["url"].split("#", 1)[0] == HOME_URL:
                    with client.open(debugger + "/json/activate/" + page["id"], timeout=2):
                        return
        except (OSError, ValueError, IndexError, URLError):
            pass  # Chromium may still be creating its window and port file.
        time.sleep(.25)
    raise SystemExit("Pocket Pi 전시 창을 찾지 못했습니다. pocket-desk-home.service 로그를 확인하세요.")


if __name__ == "__main__":
    main()
