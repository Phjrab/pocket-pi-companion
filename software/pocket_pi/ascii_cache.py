"""Read precomputed, local-only RGB ASCII artwork without running a converter."""
from bisect import bisect_right
from collections import OrderedDict
from itertools import accumulate
import json
import math
from pathlib import Path

from PIL import Image

DEFAULT_CACHE = "~/.cache/pocket-pi/.ascii-cache"
ART_SIZE = 540
SCHEMA = 1
MAX_FRAMES = 240
MAX_INDEX_BYTES = 2 * 1024 * 1024


class AsciiCache:
    def __init__(self, root, limit=8 * 1024 * 1024):
        self.root = Path(root).expanduser().resolve() if root else None
        self.limit = limit // (ART_SIZE * ART_SIZE * 3)
        self.frames = OrderedDict()
        self.clips = {}
        self.states = {}
        if not self.root:
            return
        try:
            p = (self.root / 'index.json').resolve()
            if not p.is_relative_to(self.root) or p.stat().st_size > MAX_INDEX_BYTES:
                return
            index = json.loads(p.read_text())
            if index.get('schema') != SCHEMA:
                return
            states = index['states']
            if not isinstance(states, dict):
                return
            for key, clip in index['clips'].items():
                names, delays = clip['frames'], clip['duration_ms']
                if not isinstance(names, list) or not isinstance(delays, list):
                    continue
                if not 0 < len(names) == len(delays) <= MAX_FRAMES:
                    continue
                if any(type(t) not in (int, float) or not math.isfinite(t)
                       or not 0 < t <= 60_000 for t in delays):
                    continue
                paths = [(self.root / name).resolve() for name in names]
                if all(path.is_relative_to(self.root) for path in paths):
                    self.clips[key] = paths, list(accumulate(delays))
            self.states = states
        except (OSError, KeyError, AttributeError, ValueError, TypeError):
            self.clips.clear()

    def has_idle(self, character):
        return self._clip(character, 'idle', None) is not None

    def _clip(self, character, mood, emotion):
        states = self.states.get(character, {})
        if not isinstance(states, dict):
            return None
        selected = next((states[key] for key in (emotion, mood, 'idle')
                         if key != 'neutral' and key in states), None)
        return self.clips.get(selected) if isinstance(selected, str) else None

    def frame(self, character, mood, emotion, elapsed):
        clip = self._clip(character, mood, emotion)
        if not clip:
            return None
        paths, ends = clip
        path = paths[bisect_right(ends, max(0, elapsed) * 1000 % ends[-1])]
        if path in self.frames:
            self.frames.move_to_end(path)
            return self.frames[path]
        try:
            # Check again before opening in case a local cache link was replaced.
            path = path.resolve()
            if not path.is_relative_to(self.root):
                return None
            with Image.open(path) as image:
                if image.size != (ART_SIZE, ART_SIZE) or image.format != 'PNG':
                    return None
                frame = image.convert('RGB')
        except (OSError, ValueError, Image.DecompressionBombError):
            return None
        if self.limit:
            while len(self.frames) >= self.limit:
                self.frames.popitem(last=False)
            self.frames[path] = frame
        return frame
