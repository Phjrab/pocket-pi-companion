"""Compare local Chiikawa live ASCII rendering to the corresponding baked HDMI frames."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from pocket_pi.app import App
from pocket_pi.ascii_cache import VOLUME_INDEX, AsciiCache
from pocket_pi.ascii_volume import ChiikawaScene, FPS, GRID, STATES, VolumeGlyphs
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings


def timed(call, timings):
    start = perf_counter()
    value = call()
    timings.append((perf_counter()-start)*1000)
    return value


def stats(timings):
    return {'samples': len(timings), 'median_ms': round(median(timings), 3),
            'p95_ms': round(float(np.percentile(timings, 95)), 3)}


def verified_index(cache_root, font_path, model_sha256):
    index_path = cache_root / VOLUME_INDEX
    index = json.loads(index_path.read_text())
    with font_path.open('rb') as font_file:
        font_sha256 = hashlib.file_digest(font_file, 'sha256').hexdigest()
    if (index['source_sha256'] != model_sha256 or index['grid'] != list(GRID)
            or index['fps'] != FPS):
        raise ValueError('Cache is from a different scene')
    if index.get('font_sha256') != font_sha256:
        raise ValueError('Cache font SHA-256 does not match --font')
    return index, font_sha256


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ('model', 'cache', 'font', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    scene, glyphs = ChiikawaScene(args.model), VolumeGlyphs(args.font)
    index_path = args.cache / VOLUME_INDEX
    index, font_sha256 = verified_index(args.cache, args.font, scene.source_sha256)
    cache = AsciiCache(args.cache)

    render_ms, disk_ms, warm_ms, app_ms = [], [], [], []
    mismatches = []
    evidence = [('front', 'idle', 0), ('blink', 'idle', 24), ('touch', 'touch', 16),
                ('hop', 'hop', 30), ('side', 'turn', 15), ('back', 'turn', 24)]
    selected = {(state, i): label for label, state, i in evidence}
    app_options = {'scene_only': True, 'output_size': (768, 576)}
    images, poses = {}, {}
    with TemporaryDirectory() as folder:
        settings = Settings(Path(folder) / 'settings.json')
        settings.update(character='chiikawa', visual_mode='ascii')
        app = App(settings, {}, {}, Renderer(ascii_cache=args.cache))
        try:
            for state in ('idle', 'blink', 'touch', 'hop', 'turn', 'listen', 'speak', 'sleepy'):
                for i in range(3*FPS):
                    t = i/FPS
                    # Half a sample inside the interval avoids rounding edge ambiguity.
                    playback = (i+.5)/FPS
                    start = perf_counter()
                    pose = scene.render(STATES[state], t)
                    live = glyphs.convert(pose)
                    render_ms.append((perf_counter()-start)*1000)
                    cache.frames.clear()
                    fetch = lambda: cache.frame('chiikawa', 'idle', state, playback)
                    baked = timed(fetch, disk_ms)
                    timed(fetch, warm_ms)
                    if baked is None or ImageChops.difference(live, baked).getbbox():
                        mismatches.append((state, i))
                    app.state.emotion = 'neutral' if state == 'idle' else state
                    app.state.emotion_start = 100
                    with patch('pocket_pi.app.time.monotonic', return_value=100+playback):
                        hdmi = timed(lambda: app.frame(playback, **app_options), app_ms)
                    label = selected.get((state, i))
                    if label:
                        rgba = Image.new('RGB', pose.size, '#f1eeee')
                        rgba.paste(pose, (0, 0), pose.getchannel('A'))
                        images[label] = rgba, live, baked, hdmi
                        bbox = pose.getchannel('A').point(lambda value: 255 if value == 255 else 0).getbbox()
                        poses[label] = {'state': state, 'sample': i, 'seconds': t, 'mesh_bbox_270px': bbox}
        finally:
            app.close()

    if mismatches:
        raise AssertionError(f'Live and baked frames differ: {mismatches}')
    size, band = 290, 22
    sheet = Image.new('RGB', (4*size, (size+band)*len(evidence)), '#152235')
    draw = ImageDraw.Draw(sheet)
    headings = ('GLB / normal shading', 'Live ASCII', 'Baked ASCII', 'HDMI App.frame')
    for row, (label, _, _) in enumerate(evidence):
        for col, (heading, image) in enumerate(zip(headings, images[label])):
            x, y = col*size, row*(size+band)
            draw.text((x+8,y+4), f'{label} / {heading}', fill='white')
            image.thumbnail((size, size), Image.Resampling.LANCZOS)
            sheet.paste(image, (x+(size-image.width)//2, y+band+(size-image.height)//2))
    sheet.save(args.output / 'pose-comparison.png', optimize=True)

    animation = []
    for state in ('idle', 'touch', 'hop', 'turn'):
        for i in range(0, 3*FPS, 2):
            t = i/FPS
            image = Image.new('RGB', (432, 238), '#152235')
            ImageDraw.Draw(image).text((8,4), f'{state} {t:.3f}s      Live ASCII / baked ASCII', fill='white')
            live = glyphs.convert(scene.render(STATES[state], t))
            baked = cache.frame('chiikawa', 'idle', state, (i+.5)/FPS)
            for col, frame in enumerate((live, baked)):
                image.paste(frame.resize((216,216), Image.Resampling.LANCZOS), (col*216,22))
            animation.append(image)
    animation[0].save(args.output / 'live-vs-baked.gif', save_all=True, append_images=animation[1:],
                      duration=125, loop=0)
    result = {
        'platform': platform.platform(), 'python': platform.python_version(), 'grid': GRID,
        'baked_fps': FPS, 'viewport': app_options['output_size'],
        'glb_sha256': scene.source_sha256, 'font_sha256': font_sha256,
        'triangles': len(scene.triangles), 'vertices_including_uv_splits': len(scene.attributes['POSITION']),
        'floor_world_y': scene.floor, 'floor_pixels': scene.baseline,
        'pose_samples': poses, 'pixel_mismatch_count': len(mismatches),
        'live_mesh_and_glyphs': stats(render_ms), 'cold_cache_png': stats(disk_ms),
        'warm_cache_png': stats(warm_ms), 'app_frame_from_cache': stats(app_ms),
        'unique_pngs': len({path for clip in index['clips'].values() for path in clip['frames']}),
        'png_bytes': sum(p.stat().st_size for p in args.cache.glob('chiikawa-volume-*/*.png')),
        'index_sha256': hashlib.sha256(index_path.read_bytes()).hexdigest(),
    }
    (args.output / 'measurement.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
