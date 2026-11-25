#!/usr/bin/env python3
"""Generate Markdown action baseline tables from the checkout and local artifacts."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import struct
from types import SimpleNamespace
from zipfile import ZipFile

from pocket_pi.app import App
from pocket_pi.ascii_cache import AsciiCache
from pocket_pi.display import three_d_emotion
from pocket_pi.render import Renderer
from pocket_pi.state import CHARACTERS, Mood


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pixels(frame):
    return frame.size, sha(frame.tobytes())


def table(columns, rows):
    print('| ' + ' | '.join(columns) + ' |')
    print('| ' + ' | '.join('---' for _ in columns) + ' |')
    for row in rows:
        print('| ' + ' | '.join(map(str, row)) + ' |')
    print()


def inspect_glbs(archive, expected):
    with ZipFile(archive) as bundle:
        for character in CHARACTERS:
            name = f'{character}.glb'
            member = bundle.getinfo(name)
            assert member.file_size < 64 * 1024 * 1024, name
            raw = bundle.read(member)
            assert sha(raw) == expected[name], name
            magic, version, size, length, kind = struct.unpack_from('<4sIIII', raw)
            assert (magic, version, size, kind) == (b'glTF', 2, len(raw), 0x4E4F534A), name
            data = json.loads(raw[20:20 + length])
            clips = {a['name']: len(a['channels']) for a in data['animations']}
            assert set(clips) == {'Idle', 'Wave', 'Hop', 'Listen', 'Talk', 'Sleep'} and all(clips.values()), name
            yield character, ', '.join(f'{k} ({n})' for k, n in sorted(clips.items()))


def verify_ascii(cache, index, character, key, paths, animated):
    clip = index['clips'][index['states'][character][key]]
    names = [[p.name, sha(p.read_bytes())] for p in paths]
    assert clip['source'] == names, (character, key)
    seen, elapsed = set(), 0
    for delay in clip['duration_ms']:
        frame = cache.frame(character, 'idle', key, (elapsed + delay / 2) / 1000)
        assert frame is not None, (character, key, elapsed)
        seen.add(pixels(frame))
        elapsed += delay
    assert (len(seen) > 1) == animated, (character, key)


def inspect_sprites(character, renderer, cache, index):
    root = renderer.assets / character
    states = json.loads((root / 'animation.json').read_text())['states']
    groups, stats = defaultdict(list), {}
    for key, spec in states.items():
        paths = [root / file for file in spec['frames']]
        sequence = []
        for path in paths:
            renderer.load_frame(path, 0)
            frames, delays, _ = renderer.frame_cache[path.resolve()]
            if len(paths) != 1:
                delays = [spec.get('frame_ms', 250)]
            assert len(frames) == len(delays), (character, key)
            sequence.extend((pixels(frame), delay) for frame, delay in zip(frames, delays))
        unique = len({frame for frame, _ in sequence})
        # A different delay does not create another static image.
        groups[tuple(sequence) if unique > 1 else sequence[0][0]].append(key)
        stats[key] = unique, len(sequence), sum(delay for _, delay in sequence)
        verify_ascii(cache, index, character, key, paths, unique > 1)
        assert renderer.sprite(character, Mood.IDLE, 0, key) is not None
    return states, groups, stats


def semantic_rows(states, groups, stats, emotion_map):
    aliases = {key for members in groups.values() for key in members[1:]}
    actions = [('idle', 'idle', 'neutral'), ('pet', 'idle', emotion_map['pet']),
               ('listen', 'listen', 'neutral'), ('think', 'think', 'neutral'),
               ('talk', 'speak', 'neutral'), ('sleep', 'idle', 'sleepy'), ('error', 'error', 'neutral'),
               ('tap', 'touch', emotion_map['tap']), ('doubletap', 'idle', emotion_map['doubletap']),
               ('longpress', 'idle', emotion_map['longpress']), ('tilt', 'tilt', emotion_map['tilt']),
               ('dark', 'dark', emotion_map['dark'])]
    for action, mood, emotion in actions:
        # Renderer.sprite / AsciiCache._clip priority for these semantic inputs.
        keys = (emotion, mood, 'idle') if emotion != 'neutral' else (mood, 'idle')
        key = next(k for k in keys if k in states)
        tag = 'F' if key != keys[0] else 'A' if key in aliases or action in (
            'pet', 'tap', 'doubletap', 'longpress') else 'D'
        if stats[key][0] == 1:
            tag += '/S'
        art = f'{tag} `{key}`'
        # Mirrors three_d_web/app.js chooseClip priority with animation enabled.
        clip = ('Sleep' if action == 'sleep' else 'Listen' if mood == 'listen' else 'Talk' if mood == 'speak'
                else {'wave': 'Wave', 'hop': 'Hop'}.get(three_d_emotion(emotion), 'Idle'))
        clip_tag = ('F' if clip == 'Idle' and action != 'idle'
                    else 'D' if action in ('idle', 'listen', 'talk', 'sleep') else 'A')
        yield action, f'`{mood}/{emotion}`', art, art, f'{clip_tag} `{clip}`'


def selection_rows(states, groups, stats, selected, selected_3d):
    for members in groups.values():
        assert set(members) <= selected
        key = members[0]
        unique, total, duration = stats[key]
        description = ('S' if unique == 1 else 'D') + ' ' + ', '.join(f'`{f}`' for f in states[key]['frames'])
        if unique > 1:
            description += f' ({unique}/{total} 프레임, {duration} ms)'
        if len(members) > 1:
            description += ' / 이후 키 A'
        in_3d = [k for k in members if k in selected_3d]
        three = ', '.join(f'D `{k.title()}` (`{k}`만)' for k in in_3d) or 'U'
        if in_3d and len(in_3d) != len(members):
            three += ' / 나머지 U'
        ascii_tag = 'S' if unique == 1 else 'D'
        if len(members) > 1:
            ascii_tag += '/A'
        ascii_result = ('F `cleaning` 2D 임시 표시' if key == 'cleaning'
                        else f'{ascii_tag} `{key}` 변환')
        yield ', '.join(f'`{k}`' for k in members), description, ascii_result, three
    extras = sorted(selected - states.keys())
    if extras:
        yield ', '.join(f'`{k}`' for k in extras), 'A `idle` + 스프라이트 이동', 'F/S `idle` (이동 없음)', 'U'
    for key in sorted(selected_3d - selected):
        yield f'`{key}`', 'U', 'U', f'D `{key.title()}`'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    parser.add_argument('--glb-zip', type=Path, required=True)
    parser.add_argument('--ascii-cache', type=Path, required=True)
    args = parser.parse_args()
    software = args.repo / 'software'
    verification = software / 'docs/verification'
    index = json.loads((args.ascii_cache / 'index.json').read_text())
    cache = AsciiCache(args.ascii_cache)
    renderer = Renderer(software / 'assets/private_characters')
    app = SimpleNamespace(renderer=renderer)
    personas = json.loads((software / 'pocket_pi/config/personas.json').read_text())
    hashes = json.loads((verification / 'app-3d-20261115/deployed-model-hashes.json').read_text())
    sprites = {c: inspect_sprites(c, renderer, cache, index) for c in CHARACTERS}
    counts, selections = [], {}
    for c, (states, groups, stats) in sprites.items():
        animated = sum(stats[members[0]][0] > 1 for members in groups.values())
        choices = set(App.available_motions(app, c, '2d'))
        assert choices == set(App.available_motions(app, c, 'ascii'))
        selections[c] = choices, set(App.available_motions(app, c, '3d'))
        counts.append((c, len(states), len(groups), animated, len(groups) - animated, len(choices)))
    assert sum(row[1] for row in counts) == 46
    assert sum(len(choice) for choice, _ in selections.values()) == 64
    assert all(choices_3d == {'wave', 'hop'} for _, choices_3d in selections.values())
    print('### 매니페스트와 디코딩 자산\n')
    table(('캐릭터', '상태 키', '고유 자산/시퀀스', '움직이는 시퀀스', '정지 이미지', '2D·ASCII 선택 항목'),
          [*counts, ('합계', *(sum(row[i] for row in counts) for i in range(1, 6)))])
    print('### GLB 애니메이션 이름과 채널 수\n')
    table(('캐릭터', 'ZIP 내부 클립 (채널 수)'), inspect_glbs(args.glb_zip, hashes))
    print('### 청소 액션의 모드 전환\n')
    table(('semantic_action', '캐릭터', '2D', 'ASCII', '3D'), [
        ('`cleaning_intent`', 'speaki', 'D `cleaning`', 'F 2D `cleaning`', 'F 2D `cleaning`'),
        ('`cleaning_intent`', '나머지 4명', 'U', 'U', 'U'),
        ('`screen_clean`', 'speaki', 'D `cleaning` + 청소 안내', 'F 2D `cleaning` + 안내', 'F 2D `cleaning` + 안내'),
        ('`screen_clean`', '나머지 4명', 'F 2D idle + 청소 안내', 'F 2D idle + 안내', 'F 2D idle + 안내'),
    ])
    for c, (states, groups, stats) in sprites.items():
        print(f'### {c}\n')
        table(('semantic_action', '기준 mood/emotion', '2D', 'ASCII¹', '3D²'),
              semantic_rows(states, groups, stats, personas[c]['emotion_map']))
        table(('즐겨찾기 선택 액션', '2D 소스', 'ASCII¹', '3D²'),
              selection_rows(states, groups, stats, *selections[c]))
    print(f'ASCII 실사에서 {sum(len(states) for states in index["states"].values())}개 상태, '
          f'{len(index["clips"])}개 인덱스 클립, '
          f'{sum(len(clip["frames"]) for clip in index["clips"].values())}개 생성 PNG를 확인했다. '
          f'폰트 SHA-256은 `{index["font_sha256"]}`이다.')


if __name__ == '__main__':
    main()
