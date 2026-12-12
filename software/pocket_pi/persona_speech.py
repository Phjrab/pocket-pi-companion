"""Authored stage reactions and the shared boundary for ordinary Usagi calls."""
from dataclasses import dataclass
from importlib.resources import files
import json
import random
import unicodedata

from .usagi_calls import CallGrammar


_EXPRESSIONS = json.loads(
    files("pocket_pi").joinpath("config/expressions.json").read_text(encoding="utf-8")
)
_INTENTS = {
    utterance: intent for intent, situation in _EXPRESSIONS.items()
    for utterance in situation["utterances"]
}
AUTHORED_USAGI_CALLS = frozenset(
    text for situation in _EXPRESSIONS.values()
    for text, _, _ in situation["usagi"]["choices"] if text
)
_CALLS = CallGrammar(json.loads(
    files("pocket_pi").joinpath("config/usagi_vocab.json").read_text(encoding="utf-8")
))
USAGI_REPLY_GRAMMAR = _CALLS.gbnf


def is_usagi_call(text):
    return _CALLS.match(text) is not None


if not all(map(is_usagi_call, AUTHORED_USAGI_CALLS)):
    raise ValueError("Usagi vocabulary must cover the authored stage reactions")


def _unambiguous_expression_emotions():
    meanings = {}
    for situation in _EXPRESSIONS.values():
        for character in ('chiikawa', 'hachiware', 'usagi'):
            for text, _, emotion in situation[character]['choices']:
                if text:
                    meanings.setdefault(text, set()).add(emotion)
    return {text: next(iter(ids)) for text, ids in meanings.items() if len(ids) == 1}


_REPLY_EMOTIONS = _unambiguous_expression_emotions()


def expression_emotion(text):
    """Preserve ambiguous authored emotions, including None, before new combinations."""
    if text in AUTHORED_USAGI_CALLS or text in _REPLY_EMOTIONS:
        return _REPLY_EMOTIONS.get(text)
    return _CALLS.emotion(text)


@dataclass(frozen=True)
class Expression:
    text: str
    emotion: str
    duration: float


def immediate_intent(text):
    """Recognize only a whole, unambiguous social cue; leave full requests to dialogue."""
    cue = " ".join(unicodedata.normalize("NFKC", text).split()).rstrip(" .!~…")
    return _INTENTS.get(cue)


def choose_expression(character, intent, *, seed=None, recent=(), allow_silent=False):
    """Choose a weighted reaction. Recent display strings are oldest first.

    A silent result is a local stage direction only. The caller owns history
    and the main-loop priority check, so cancelled turns cannot consume choices.
    """
    situation = _EXPRESSIONS[intent]
    profile = situation[character]
    candidates = [row for row in profile["choices"] if row[0] or allow_silent]
    # Preserve the newest exclusions first if a small pool was exhausted.
    for previous in reversed(tuple(recent)[-situation["cooldown_turns"]:]):
        remaining = [row for row in candidates if row[0] != previous]
        if remaining:
            candidates = remaining
    rng = random.Random(seed)
    text, _, emotion = rng.choices(candidates, weights=[row[1] for row in candidates])[0]
    return Expression(text, emotion, profile["duration"])


def speech_text(character, reply):
    """Validate the full ordinary reply before display, memory or synthesis."""
    if character != "usagi":
        return reply
    if not is_usagi_call(reply):
        raise ValueError("Usagi reply must be a valid combination of enabled calls")
    return reply
