"""Offline original-art → structure-matched colored ASCII compiler."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .ascii_cache import ART_SIZE, DEFAULT_CACHE, MAX_FRAMES, MAX_INDEX_BYTES, SCHEMA, VOLUME_INDEX
from .state import CHARACTERS, Mood

COLS, ROWS = 90, 54
CW, CH = 6, 10
ALPHABET = " .',:;~=+!?()[]{}<>^v_/|\\oxcOQ0Z%&W#@M"


class GlyphMatcher:
    """The matching and color rules from the Hachiware comparison."""
    def __init__(self, font_path):
        import numpy as np  # Offline VM extra only; runtime never imports it.
        self.np = np
        self.font = ImageFont.truetype(font_path, 10)
        masks = []
        for glyph in ALPHABET:
            cell = Image.new('L', (CW, CH))
            ImageDraw.Draw(cell).text((CW / 2, CH / 2), glyph, font=self.font,
                                      anchor='mm', fill=255)
            masks.append(np.asarray(cell, dtype=np.float32).ravel() / 255)
        self.masks = np.array(masks, dtype=np.float32)
        self.coverage = self.masks.mean(1)
        self.squared = np.einsum('ij,ij->i', self.masks, self.masks)

    def convert(self, image):
        np = self.np
        # Reuse one fitted full animation canvas, not a crop per pose.
        fitted = ImageOps.contain(image, (ART_SIZE, ART_SIZE), Image.Resampling.LANCZOS)
        art = Image.new('RGB', (ART_SIZE, ART_SIZE), 'white')
        fitted = fitted.convert('RGBA')
        art.paste(fitted, ((ART_SIZE - fitted.width) // 2, (ART_SIZE - fitted.height) // 2),
                  fitted.getchannel('A'))
        rgb = np.asarray(art, dtype=np.float32)
        shape = ((255 - rgb.min(2)) / 255) ** .70
        cells = shape.reshape(ROWS, CH, COLS, CW).transpose(0, 2, 1, 3).reshape(ROWS * COLS, CW * CH)
        mean = cells.mean(1)
        active = np.flatnonzero(mean >= .029)
        cells = cells[active]
        structure = cells @ self.masks.T
        energy = np.einsum('ij,ij->i', cells, cells)
        match = 2 * structure / (self.squared[None, :] + energy[:, None] + .4)
        match -= .22 * np.abs(self.coverage[None, :] - .80 * mean[active, None])
        choice = match.argmax(1)
        choice = np.where((mean[active] > .09) & (choice == 0), 2, choice)
        colors = rgb.reshape(ROWS, CH, COLS, CW, 3).transpose(0, 2, 1, 3, 4)
        colors = colors.reshape(ROWS * COLS, CW * CH, 3)[active]
        weight = cells ** 2
        ink = np.einsum('ij,ijk->ik', weight, colors) / (weight.sum(1, keepdims=True) + 1e-6)
        ink = np.clip(255 - (255 - ink) * 1.18, 0, 255).astype('uint8')
        art = Image.new('RGB', (ART_SIZE, ART_SIZE), 'white')
        draw = ImageDraw.Draw(art)
        for cell, code, tint in zip(active, choice, ink):
            if code:
                y, x = divmod(int(cell), COLS)
                draw.text((x * CW + CW / 2, y * CH + CH / 2), ALPHABET[code],
                          font=self.font, anchor='mm', fill=tuple(map(int, tint)))
        return art


def _bounded(root, path):
    path = path.resolve()
    if not path.is_relative_to(root):
        raise ValueError('Source path escapes character directory')
    return path


def _states(root):
    manifest = _bounded(root, root / 'animation.json')
    if manifest.is_file():
        if manifest.stat().st_size > 65_536:
            raise ValueError('Manifest too large')
        states = json.loads(manifest.read_text())['states']
        if not isinstance(states, dict):
            raise ValueError('Invalid character state manifest')
        # Match the normal renderer: a manifest idle is the fallback for moods
        # without an explicit entry. Do not advertise implicit files in that case.
        if 'idle' in states:
            return states
    else:
        states = {}
    for mood in Mood:
        for ext in ('gif', 'png'):
            name = mood.value + '.' + ext
            if mood.value not in states and _bounded(root, root / name).is_file():
                states[mood.value] = {'frames': [name]}
    return states


def _frame_plan(paths, interval):
    # A multi-file descriptor is a sequence of stills. A single file may
    # be an animated GIF/APNG or still. Preserve the original animation timing.
    plan = []
    max_width = max_height = 0
    for path in paths:
        with Image.open(path) as image:
            count = getattr(image, 'n_frames', 1)
            start = int(bool(image.info.get('default_image', False)))
            if len(paths) > 1 and count != 1:
                raise ValueError('Multi-file descriptors require still frames')
            if not start < count <= MAX_FRAMES or image.width * image.height * count > 40_000_000:
                raise ValueError('Animation exceeds offline limits')
            max_width = max(max_width, image.width)
            max_height = max(max_height, image.height)
            for idx in range(start, count):
                image.seek(idx)
                delay = interval if len(paths) > 1 else image.info.get('duration', interval)
                if type(delay) not in (int, float) or not math.isfinite(delay):
                    raise ValueError('Invalid source duration')
                if delay == 0:  # Some encoders leave a frame delay unspecified.
                    delay = interval
                if not 0 < delay <= 60_000:
                    raise ValueError('Invalid source duration')
                plan.append((path, idx, delay))
    if not 0 < len(plan) <= MAX_FRAMES or max_width * max_height * len(plan) > 40_000_000:
        raise ValueError('Aggregate clip exceeds offline limits')
    return plan, (max_width, max_height)


def build(source, output, font_path):
    source, output = source.expanduser().resolve(), output.expanduser().resolve()
    if source.is_relative_to(output) or output.is_relative_to(source):
        raise ValueError('Source and cache must be separate directories')
    output.mkdir(parents=True, exist_ok=True)
    generation = Path(tempfile.mkdtemp(prefix='frames-', dir=output))
    matcher = GlyphMatcher(font_path)
    result = {'schema': SCHEMA, 'grid': [COLS, ROWS],
              'font_sha256': hashlib.sha256(Path(font_path).read_bytes()).hexdigest(),
              'states': {}, 'clips': {}, 'unavailable': {}}
    for character in CHARACTERS:
        compiled = {}
        result['states'][character] = compiled
        result['unavailable'][character] = {}
        try:
            root = _bounded(source, source / character)
            states = _states(root)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            result['unavailable'][character]['idle'] = str(exc)
            continue
        if not states:
            result['unavailable'][character]['idle'] = 'no source descriptor or implicit frames'
        for state, spec in sorted(states.items()):
            compiled[state] = None
            try:
                names, interval = spec['frames'], spec.get('frame_ms', 250)
                if not isinstance(names, list) or not 0 < len(names) <= 120:
                    raise ValueError('Invalid frames list')
                if type(interval) is not int or not 20 <= interval <= 10_000:
                    raise ValueError('Invalid fixed source duration')
                paths = [_bounded(root, root / name) for name in names]
                if not all(p.is_file() for p in paths):
                    missing = [p.name for p in paths if not p.is_file()]
                    raise ValueError('missing source: ' + ', '.join(missing))
                hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
                # Distinguish source paths in provenance even when bytes match.
                provenance = list(zip(names, hashes))
                key = hashlib.sha256(json.dumps([character, provenance, interval]).encode()).hexdigest()
                if key not in result['clips']:
                    plan, extent = _frame_plan(paths, interval)
                    dest = generation / key
                    dest.mkdir()
                    frames, duration = [], []
                    active = None
                    try:
                        for index, (path, frame_idx, delay) in enumerate(plan):
                            if active is None or path != active_path:
                                if active is not None:
                                    active.close()
                                active = Image.open(path)
                                active_path = path
                            active.seek(frame_idx)
                            decoded = active.convert('RGBA')
                            canvas = Image.new('RGBA', extent)
                            canvas.paste(decoded, ((extent[0] - decoded.width) // 2,
                                                   (extent[1] - decoded.height) // 2))
                            filename = dest / f'{index:03}.png'
                            matcher.convert(canvas).save(filename, compress_level=3)
                            frames.append(filename.relative_to(output).as_posix())
                            duration.append(delay)
                    finally:
                        if active is not None:
                            active.close()
                    result['clips'][key] = {'frames': frames, 'duration_ms': duration, 'source': provenance}
                compiled[state] = key
            except (OSError, ValueError, TypeError, KeyError, Image.DecompressionBombError) as exc:
                result['unavailable'][character][state] = str(exc)
    _publish(result, output / 'index.json')
    return result


def _publish(result, index):
    payload = json.dumps(result, ensure_ascii=False, indent=2).encode()
    if len(payload) > MAX_INDEX_BYTES:
        raise ValueError('ASCII cache index exceeds 2 MiB')
    with tempfile.NamedTemporaryFile(prefix='.index-', dir=index.parent, delete=False) as fp:
        fp.write(payload)
    os.replace(fp.name, index)


def build_volume(model, output, font_path):
    from .ascii_volume import ChiikawaScene, FPS, GRID, STATES, VolumeGlyphs

    model, output = model.expanduser().resolve(), output.expanduser().resolve()
    if model.is_relative_to(output):
        raise ValueError('Keep the source GLB outside the cache directory')
    scene, glyphs = ChiikawaScene(model), VolumeGlyphs(font_path)
    output.mkdir(parents=True, exist_ok=True)
    generation = Path(tempfile.mkdtemp(prefix='chiikawa-volume-', dir=output))
    result = {
        'schema': SCHEMA, 'grid': list(GRID), 'fps': FPS,
        'source_sha256': scene.source_sha256,
        'font_sha256': hashlib.sha256(Path(font_path).read_bytes()).hexdigest(),
        'states': {'chiikawa': STATES}, 'clips': {},
    }
    written = {}
    for action in dict.fromkeys(STATES.values()):
        names = []
        for step in range(3 * FPS):
            art = glyphs.convert(scene.render(action, step / FPS))
            signature = hashlib.sha256(art.tobytes()).hexdigest()
            if signature not in written:
                png = generation / (signature + '.png')
                art.save(png, compress_level=3)
                written[signature] = png.relative_to(output).as_posix()
            names.append(written[signature])
        result['clips'][action] = {'frames': names, 'duration_ms': [1000 / FPS] * len(names)}
    _publish(result, output / VOLUME_INDEX)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--assets', type=Path, help='Authorized local 2D source root')
    source.add_argument('--chiikawa-glb', type=Path, help='Authorized Chiikawa Volume v3 GLB')
    parser.add_argument('--output', default=DEFAULT_CACHE, type=Path,
                        help=f'Private ASCII cache, separate from the assets (default: {DEFAULT_CACHE})')
    parser.add_argument('--font', required=True, type=Path, help='Locally installed monospaced TTF')
    args = parser.parse_args(argv)
    if args.chiikawa_glb:
        result = build_volume(args.chiikawa_glb, args.output, args.font)
        print(json.dumps({'index': str(args.output.expanduser() / VOLUME_INDEX),
                          'clips': list(result['clips']), 'fps': result['fps']}, indent=2))
        return 0
    result = build(args.assets, args.output, args.font)
    print(json.dumps({'characters': {name: {'states_converted': sum(bool(v) for v in states.values()),
                                          'idle_available': bool(states.get('idle')),
                                          'unavailable': result['unavailable'][name]}
                                     for name, states in result['states'].items()},
                      'unique_clips': len(result['clips'])}, ensure_ascii=False, indent=2))
    return 0 if all(states.get('idle') for states in result['states'].values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
