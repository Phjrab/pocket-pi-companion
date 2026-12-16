"""Load and validate persona research sheets."""

import argparse
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

import yaml


SHEETS = Path(__file__).resolve().with_name("sheets")
TRAINING_TARGETS = {"chiikawa": True, "hachiware": True, "usagi": True}
REQUIRED_USAGI_CALLS = {"우나", "우라", "야하", "푸르르르"}
TRAIT_SECTIONS = ("personality", "likes", "dislikes", "relationships", "reactions")
SPEECH_SECTIONS = ("original", "endings", "interjections", "avoid")
CONFIDENCE_LEVELS = {
    "공식",
    "다수 출처 일치",
    "단일 출처·팬 해석",
    "공개 자료에서 미확인",
    "기기 각색",
}


def _text(value, field):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{field}: expected a non-empty string without outer whitespace")


def _items(value, field):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{field}: expected a non-empty list")
    return value


def _mapping(value, field):
    if not isinstance(value, dict) or not value:
        raise ValueError(f"{field}: expected a non-empty mapping")
    return value


def _sources(value):
    sources = _mapping(value, "sources")
    for source, location in sources.items():
        _text(source, "sources ID")
        _text(location, f"sources.{source}")
        url = urlsplit(location)
        if not ((url.scheme in {"http", "https"} and url.netloc) or location.startswith("../")):
            raise ValueError(f"sources.{source}: expected a web URL or relative repository path")
    return sources


def _entries(value, field, sources, text_fields):
    for index, entry in enumerate(_items(value, field), 1):
        label = f"{field}[{index}]"
        entry = _mapping(entry, label)
        for key in (*text_fields, "confidence"):
            _text(entry.get(key), f"{label}.{key}")
        confidence = entry["confidence"]
        if confidence not in CONFIDENCE_LEVELS:
            raise ValueError(f"{label}.confidence: unknown confidence level {confidence!r}")
        references = _items(entry.get("sources"), f"{label}.sources")
        for reference in references:
            _text(reference, f"{label}.sources")
            if reference not in sources:
                raise ValueError(f"{label}.sources: unknown source ID {reference!r}")
        if confidence == "다수 출처 일치" and len({sources[ref] for ref in references}) < 2:
            raise ValueError(f"{label}.sources: use at least two distinct sources for {confidence}")


def _usagi_calls(calls, sources):
    _entries(calls, "calls", sources, ("form", "text"))
    forms = set()
    for index, call in enumerate(calls, 1):
        form = call["form"]
        if not re.fullmatch(r"[가-힣]+", form):
            raise ValueError(f"calls[{index}].form: expected one unpunctuated Hangul call")
        if form in forms:
            raise ValueError(f"calls[{index}].form: duplicate call {form!r}")
        forms.add(form)
        if not isinstance(call.get("enabled"), bool):
            raise ValueError(f"calls[{index}].enabled: expected a boolean")
    enabled = {call["form"] for call in calls if call["enabled"]}
    missing = REQUIRED_USAGI_CALLS - enabled
    if missing:
        raise ValueError(f"calls: required calls must be enabled: {', '.join(sorted(missing))}")
    if len(forms) < 5:
        raise ValueError("calls: document at least five distinct calls")


def load_sheet(path: Path) -> dict:
    """Return a validated sheet, with any error qualified by its file path."""
    try:
        sheet = _mapping(yaml.safe_load(path.read_text(encoding="utf-8")), "sheet")
        character = path.stem
        if character not in TRAINING_TARGETS or sheet.get("character") != character:
            raise ValueError("character: expected a known character matching the file name")
        if sheet.get("training_target") is not TRAINING_TARGETS[character]:
            raise ValueError(f"training_target: expected {TRAINING_TARGETS[character]}")
        for field in ("display_name", "authorship"):
            _text(sheet.get(field), field)

        sources = _sources(sheet.get("sources"))
        for field in TRAIT_SECTIONS:
            _entries(sheet.get(field), field, sources, ("text",))
        speech = _mapping(sheet.get("speech"), "speech")
        for field in SPEECH_SECTIONS:
            _entries(speech.get(field), f"speech.{field}", sources, ("text",))
        if character == "usagi":
            _usagi_calls(sheet.get("calls"), sources)

        forbidden = _items(sheet.get("forbidden"), "forbidden")
        for item in forbidden:
            _text(item, "forbidden")
        if len(forbidden) != len(set(forbidden)):
            raise ValueError("forbidden: duplicate strings")
        _entries(sheet.get("examples"), "examples", sources, ("prompt", "reply"))
        for index, example in enumerate(sheet["examples"], 1):
            if any(item in example["reply"] for item in forbidden):
                raise ValueError(f"examples[{index}].reply: contains a forbidden string")
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    return sheet


def validate_sheets(directory: Path = SHEETS) -> dict[str, dict]:
    """Load all required character sheets."""
    return {character: load_sheet(directory / f"{character}.yaml") for character in TRAINING_TARGETS}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sheets-dir", type=Path, default=SHEETS)
    args = parser.parse_args()
    try:
        sheets = validate_sheets(args.sheets_dir)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Validated {len(sheets)} persona sheets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
