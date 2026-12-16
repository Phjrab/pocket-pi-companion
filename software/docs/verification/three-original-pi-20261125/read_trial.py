"""Summarize a preserved Pocket Pi acceptance run using Python's standard library."""

import argparse
from bisect import bisect_right
from collections import defaultdict
import gzip
import json
from math import ceil
from pathlib import Path
from statistics import median


def read_rows(folder, profile, kind):
    with gzip.open(folder / f"{profile}-{kind}.jsonl.gz", "rt", encoding="utf-8") as source:
        return [json.loads(line) for line in source]


def timing(rows, field):
    values = sorted(row[field] for row in rows if row.get(field) is not None)
    if values:
        return {"n": len(values), "p50_s": round(median(values), 3),
                "p95_s": round(values[ceil(len(values) * 0.95) - 1], 3)}


def idle_memory(events, resources):
    """Group idle app RSS in ten-minute windows by the latest completed selection."""
    selected = [event for event in events if event["event"] == "selected"]
    times = [event["at_s"] for event in selected]
    groups = defaultdict(list)
    for sample in resources:
        phase = sample["phase"]
        if phase["name"] != "idle" or not sample["same_phase_as_previous"]:
            continue
        index = bisect_right(times, sample["at_s"]) - 1
        if index < 0 or phase["mode"] != selected[index]["mode"]:
            continue
        bucket_minute = int(sample["at_s"] // 600) * 10
        key = (bucket_minute, phase["mode"], selected[index]["character"])
        groups[key].append(sample["app"]["rss_kib"] / 1024)
    return [
        {"minute": minute, "mode": mode, "character": character,
         "n": len(values), "median_mib": round(median(values), 2)}
        for (minute, mode, character), values in sorted(groups.items())
    ]


def summarize(folder, profile):
    events = read_rows(folder, profile, "events")
    resources = read_rows(folder, profile, "resources")
    requests = [e for e in events if e["event"] == "request" and e["status"] != "profile_deadline"]
    replies = [e for e in requests if e["passed"] and not e["cancel_requested"]]
    cancelled = [e for e in requests if e["passed"] and e["cancel_requested"]]
    return {
        "result": json.loads((folder / f"{profile}-result.json").read_text(encoding="utf-8")),
        "answered": len(replies),
        "cancelled": len(cancelled),
        "failed": sum(not e["passed"] for e in requests),
        "first_feedback": timing(requests, "first_feedback_s"),
        "completed_reply_on_screen": timing(replies, "reply_widget_s"),
        "cancellation_on_screen": timing(cancelled, "cancel_feedback_s"),
        "max_temperature_c": max(r["thermal_zone0_celsius"] for r in resources
                                 if r.get("thermal_zone0_celsius") is not None),
        "throttle_flags": sorted({r["throttled"] for r in resources if r.get("throttled")}),
        "idle_app_rss": idle_memory(events, resources),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=("smoke", "30m", "2h"))
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent,
                        help="Directory containing the selected run's result and compressed logs")
    args = parser.parse_args()
    print(json.dumps(summarize(args.folder, args.profile), indent=2))
