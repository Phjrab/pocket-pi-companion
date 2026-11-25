"""Read precomputed, local-only RGB ASCII artwork without running a converter."""
from bisect import bisect_right
from collections import OrderedDict
from itertools import accumulate
import json
import math
from pathlib import Path

from PIL import Image

from .motions import names as motion_names
from .state import CHARACTERS

DEFAULT_CACHE = "~/.cache/pocket-pi/.ascii-cache"
ART_SIZE = 540
SCHEMA = 1
MAX_FRAMES = 240
MAX_INDEX_BYTES = 2 * 1024 * 1024
VOLUME_INDEX = 'chiikawa-volume.json'
VOLUME_BACKGROUND = (12, 15, 22)


class AsciiCache:
    def __init__(self, root, limit=8 * 1024 * 1024):
        self.root = Path(root).expanduser().resolve() if root else None
        self.limit = limit // (ART_SIZE * ART_SIZE * 3)
        self.frames = OrderedDict()
        self.clips, self.states = self._read_index('index.json')
        self.volume_clips, self.volume_states = self._read_index(VOLUME_INDEX)

    def _read_index(self, filename):
        clips = {}
        if not self.root:
            return clips, {}
        try:
            p = (self.root / filename).resolve()
            if not p.is_relative_to(self.root) or p.stat().st_size > MAX_INDEX_BYTES:
                return clips, {}
            index = json.loads(p.read_text())
            states = index['states']
            if index.get('schema') != SCHEMA or not isinstance(states, dict):
                return clips, {}
            states = {character: states[character] for character in CHARACTERS
                      if isinstance(states.get(character), dict)}
            referenced = {key for actions in states.values() for key in actions.values()
                          if isinstance(key, str)}
            for key, clip in index['clips'].items():
                if key not in referenced:
                    continue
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
                    clips[key] = paths, list(accumulate(delays))
            return clips, states
        except (OSError, KeyError, AttributeError, ValueError, TypeError):
            return {}, {}

    def has_idle(self, character):
        # A cheap index check for display callers. Frame decoding handles
        # missing or corrupt PNGs as they are encountered.
        return any(self._clip(clips, states, 'idle') is not None
                   for clips, states, _ in self._sources(character))

    def _sources(self, character):
        for clips, state_map, volume in ((self.volume_clips, self.volume_states, True),
                                         (self.clips, self.states, False)):
            if volume and character != 'chiikawa':
                continue
            states = state_map.get(character, {})
            if isinstance(states, dict):
                yield clips, states, volume

    @staticmethod
    def _clip(clips, states, key):
        name = states.get(key) if isinstance(states, dict) else None
        return clips.get(name) if isinstance(name, str) else None

    def supported_motions(self, character):
        """Return named actions with local frames, plus playable procedural presets."""
        actions = set()
        has_legacy_idle = False
        for clips, states, volume in self._sources(character):
            present = set()
            for key in states:
                clip = self._clip(clips, states, key)
                if clip and all(path.is_file() for path in set(clip[0])):
                    present.add(key)
            actions.update(present)
            has_legacy_idle |= not volume and 'idle' in present
        if has_legacy_idle:
            actions.update(motion_names(character))
        return sorted(actions)

    def frame(self, character, mood, emotion, elapsed):
        return self.sample(character, mood, emotion, elapsed)[0]

    def sample(self, character, mood, emotion, elapsed):
        """Return the frame, whether it needs procedural motion, and whether it is volumetric."""
        if character not in CHARACTERS:
            return None, False, False
        sources = tuple(self._sources(character))
        procedural = emotion in motion_names(character)
        for key in dict.fromkeys((emotion, mood, 'idle')):
            if key is None or key == 'neutral':
                continue
            if procedural and key != emotion:
                # There is no authored frame for the preset. Use the legacy
                # idle and translate it, even if the volume idle is present.
                idle = self._clip(self.clips, self.states.get(character, {}), 'idle')
                frame = self._frame(idle, elapsed)
                if frame is not None:
                    return frame, True, False
                procedural = False
            for clips, states, volume in sources:
                if key not in states:
                    continue
                frame = self._frame(self._clip(clips, states, key), elapsed)
                if frame is not None:
                    return frame, not volume and key != emotion, volume
                if not volume and key == mood:
                    # A known missing legacy mood renders in ordinary 2D.
                    return None, False, False
        return None, False, False

    def _frame(self, clip, elapsed):
        if not clip:
            return None
        paths, ends = clip
        path = paths[bisect_right(ends, max(0, elapsed) * 1000 % ends[-1])]
        if path in self.frames:
            self.frames.move_to_end(path)
            return self.frames[path]
        try:
            # Check again before opening in case a local cache link was replaced.
            resolved = path.resolve()
            if not resolved.is_relative_to(self.root):
                return None
            with Image.open(resolved) as image:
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
