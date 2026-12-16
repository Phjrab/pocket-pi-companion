#!/usr/bin/env python3
"""Measure a running Pocket Pi web demo without saving conversations or images."""
import argparse
from contextlib import closing, suppress
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
from http.cookies import SimpleCookie
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import uuid4

from check_original_ascii_stage import browser


CHARACTERS = ("chiikawa", "hachiware", "usagi")
VOICE_TIMINGS = ("recording", "asr", "dialogue", "tts", "playback", "total")

# Observe bounded windows directly from the visible renderer. The sample ID
# counts new timing objects, which outlive individual draw-counter updates.
INSTALL_PROBE = """(() => {
    let timing, windowId = 0;
    window.pocketDemoSample = () => {
        const stage = document.querySelector('#character-stage');
        const original = stage?.querySelector('.pocket-render-layer iframe[data-character]');
        const status = original?.parentElement?.dataset.stageStatus;
        const data = original?.contentWindow?.pocketPiReference;
        if (data?.frameTiming !== timing) { timing = data?.frameTiming; windowId++; }
        return {
            character: data?.character ?? null, status: status ?? null,
            visible: !document.hidden && status === 'ready' && data?.visible === true &&
                original.getClientRects().length > 0 && getComputedStyle(original).opacity === '1',
            animation: data?.animation ?? null, frames: data?.frames ?? 0,
            timing: timing ?? null, windowId,
            originals: stage?.querySelectorAll('.pocket-render-layer iframe').length ?? 0,
            creatorFrames: original?.contentDocument?.querySelectorAll('iframe').length ?? 0,
            exhibitFrames: stage?.querySelectorAll('.desk-render-layer iframe').length ?? 0,
        };
    };
    return true;
})()"""


def loopback_origin(value):
    parsed = urlsplit(value)
    try:
        valid = (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")
                 and parsed.username is None and parsed.path in ("", "/")
                 and not parsed.query and not parsed.fragment and parsed.port != 0)
    except ValueError:
        valid = False
    if not valid:
        raise argparse.ArgumentTypeError("use a loopback HTTP origin such as http://127.0.0.1:8802")
    return parsed


def process_memory(profile, server_pid):
    if not Path("/proc/self/smaps_rollup").exists():
        return {"available": False, "reason": "Linux smaps_rollup unavailable"}
    processes = subprocess.check_output(["ps", "-eo", "pid=,ppid=,args="], text=True)
    parents = {}
    root = None
    for row in processes.splitlines():
        pid, parent, command = row.split(None, 2)
        parents[int(pid)] = int(parent)
        args = command.split()
        if f"--user-data-dir={profile}" in args and not any(arg.startswith("--type=") for arg in args):
            root = int(pid)

    def group(pids):
        values = {"rss_kib": 0, "pss_kib": 0, "uss_kib": 0}
        missing = 0
        for pid in pids:
            try:
                lines = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
                fields = {key: int(value.split()[0]) for key, _, value in
                          (line.partition(":") for line in lines)
                          if key in ("Rss", "Pss", "Private_Clean", "Private_Dirty", "Private_Hugetlb")}
                rss, pss = fields["Rss"], fields["Pss"]
                uss = fields["Private_Clean"] + fields["Private_Dirty"] + fields.get("Private_Hugetlb", 0)
            except (OSError, KeyError, ValueError):
                missing += 1
            else:
                values["rss_kib"] += rss
                values["pss_kib"] += pss
                values["uss_kib"] += uss
        if missing or not pids:
            values = dict.fromkeys(values)
        return {"processes": len(pids), "missing": missing, **values}

    children = {root} if root is not None else set()
    while children:
        expanded = children | {pid for pid, parent in parents.items() if parent in children}
        if expanded == children:
            break
        children = expanded
    result = {"available": bool(children), "chromium": group(children)}
    if server_pid:
        result["server"] = group((server_pid,))
    return result


def wait_until(check, seconds=25):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        result = check()
        if result:
            return result
        sleep(.15)
    raise TimeoutError("Pocket Pi controls or visible original draws did not become ready")


def stage_run(args, report):
    origin = args.origin.geturl().rstrip("/")
    report.update(browser_mode="headed" if args.headed else "headless", theme=args.theme,
                  rounds=args.rounds, sample_seconds=args.sample_seconds, warmup_seconds=args.warmup,
                  idle_seconds=args.idle_seconds)
    with TemporaryDirectory(prefix="pocket-demo-measure-") as temporary:
        logs = Path(temporary) / "chromium.log"
        profile = Path(temporary) / "profile"
        with logs.open("wb") as log, browser(args.chromium, profile, origin + "/", log,
                                              args.size, headed=args.headed) as js:
            wait_until(lambda: js("""location.pathname === '/' &&
                Boolean(document.querySelector('#character-choice:not(:disabled)'))"""))
            js(INSTALL_PROBE)
            report["browser"] = js("navigator.userAgent")

            def select(element, value):
                js(f"""(() => {{ const element = document.getElementById({json.dumps(element)});
                    if (element.value !== {json.dumps(value)}) {{
                        element.value = {json.dumps(value)};
                        element.dispatchEvent(new Event('change', {{bubbles:true}}));
                    }} return true; }})()""")
                wait_until(lambda: js(f"document.getElementById({json.dumps(element)}).value === {json.dumps(value)}"
                                      " && !document.querySelector('#character-choice:disabled')"))

            def sample():
                return js("pocketDemoSample()")

            def ready(character):
                value = sample()
                return (value if value["character"] == character and value["visible"]
                        and value["animation"] and value["frames"] >= 2 else None)

            def measure(character):
                first = wait_until(lambda: ready(character))
                maximum = {key: first[key] for key in ("originals", "creatorFrames", "exhibitFrames")}
                windows = {}
                start = monotonic()
                last = first
                while monotonic() - start < args.sample_seconds:
                    sleep(.2)
                    last = sample()
                    if last["character"] != character or not last["visible"]:
                        raise RuntimeError(f"{character} stopped being visible during sampling")
                    for key in maximum:
                        maximum[key] = max(maximum[key], last[key])
                    if last["timing"] and last["windowId"] > first["windowId"] + 1:
                        windows[last["windowId"]] = last["timing"]
                elapsed = monotonic() - start
                draws = last["frames"] - first["frames"]
                return {"character": character, "seconds": elapsed, "draws": draws,
                        "draws_per_second": draws / elapsed, "draw_interval_windows_ms": list(windows.values()),
                        "max_iframes": maximum, "memory": process_memory(profile, args.server_pid)}

            select("theme-choice", args.theme)
            wait_until(lambda: js(f"document.getElementById('desk').dataset.theme === {json.dumps(args.theme)}"))
            if js("document.getElementById('animation-choice').getAttribute('aria-pressed') === 'false'"):
                js("document.getElementById('animation-choice').click(); true")
            select("character-choice", CHARACTERS[0])
            wait_until(lambda: ready(CHARACTERS[0]))
            sleep(args.warmup)
            report["viewport"] = js("({width: innerWidth, height: innerHeight, devicePixelRatio})")
            report["baseline"] = measure(CHARACTERS[0])
            report["cycles"] = []
            for _ in range(args.rounds):
                for character in (*CHARACTERS[1:], CHARACTERS[0]):
                    select("character-choice", character)
                    report["cycles"].append(measure(character))
            sleep(args.idle_seconds)
            report["after_idle"] = measure(CHARACTERS[0])


def voice_run(args, report):
    with closing(HTTPConnection(args.origin.hostname, args.origin.port, timeout=300)) as connection:
        connection.request("GET", "/api/state")
        response = connection.getresponse()
        session = SimpleCookie(response.getheader("Set-Cookie", ""))
        state = json.load(response)
        if response.status != 200 or "session" not in session:
            raise RuntimeError("Pocket Pi did not create a fresh voice measurement session")
        headers = {"Cookie": session["session"].OutputString(attrs=[]), "Content-Type": "application/json"}
        report["character"] = state["character_id"]
        try:
            input("Press Enter to start one microphone request, then speak the fixed Korean sample. ")
            start = monotonic()
            connection.request("POST", "/api/companion/voice", json.dumps({
                "generation": state["generation"], "request_id": uuid4().hex,
            }), headers)
            response = connection.getresponse()
            data = json.load(response)
            timings = data.get("timings", {})
            report.update(http_status=response.status, request_seconds=monotonic() - start,
                          timings_seconds={key: timings[key] for key in VOICE_TIMINGS if key in timings},
                          text_reply=bool(data.get("reply")), output_warning=bool(data.get("warning")))
        finally:
            # Closing the measurement session also cancels an interrupted turn.
            with suppress(OSError, HTTPException), closing(
                HTTPConnection(args.origin.hostname, args.origin.port, timeout=5)
            ) as cleanup:
                cleanup.request("POST", "/api/session/close", "{}", headers)
                cleanup.getresponse().read()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", type=loopback_origin, default="http://127.0.0.1:8802")
    parser.add_argument("--output", required=True, type=Path)
    runs = parser.add_subparsers(dest="run", required=True)
    stage = runs.add_parser("stage", help="Measure the visible renderer and browser process memory")
    stage.add_argument("--chromium", required=True, type=Path)
    stage.add_argument("--headed", action="store_true")
    stage.add_argument("--theme", default="classic", choices=("classic", "christmas", "evergreen", "tree", "seaside"))
    stage.add_argument("--size", type=int, nargs=2, default=(1280, 800), help="Chromium window width and height")
    stage.add_argument("--sample-seconds", type=int, default=5)
    stage.add_argument("--rounds", type=int, default=6)
    stage.add_argument("--warmup", type=int, default=10)
    stage.add_argument("--idle-seconds", type=int, default=60)
    stage.add_argument("--server-pid", type=int)
    runs.add_parser("voice", help="Explicitly record one real local microphone request")
    args = parser.parse_args()
    if args.run == "stage" and (args.sample_seconds < 3 or min(args.rounds, args.warmup, args.idle_seconds) < 0
                                or min(args.size) < 240):
        parser.error("stage requires at least 3 seconds per sample, a size of 240 or larger, and nonnegative counts")
    report = {"started_utc": datetime.now(timezone.utc).isoformat(), "system": platform.platform(), "run": args.run}
    (stage_run if args.run == "stage" else voice_run)(args, report)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.run == "voice" and report["http_status"] != 200:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
