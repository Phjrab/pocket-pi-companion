#!/usr/bin/env python3
"""Read-only GLB v2 inventory; not a conformance, visual, license or FPS validator."""
import argparse
import hashlib
import json
import struct
from pathlib import Path


def inspect(path):
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError('64 MiB inspection limit exceeded')
    raw = path.read_bytes()
    magic, version, length = struct.unpack_from('<4sII', raw)
    if magic != b'glTF' or version != 2 or length != len(raw):
        raise ValueError('invalid GLB v2 header')
    chunks, offset = [], 12
    while offset < length:
        size, kind = struct.unpack_from('<II', raw, offset)
        offset += 8
        if size % 4 or offset + size > length:
            raise ValueError('invalid chunk bounds/alignment')
        chunks.append((kind, raw[offset:offset + size]))
        offset += size
    if not chunks or chunks[0][0] != 0x4E4F534A:
        raise ValueError('missing JSON chunk')
    doc = json.loads(chunks[0][1])
    acc, nodes = doc.get('accessors', []), doc.get('nodes', [])
    bins = [data for kind, data in chunks if kind == 0x004E4942]
    for buf in doc.get('buffers', []):
        if 'uri' not in buf and (not bins or buf['byteLength'] > len(bins[0])):
            raise ValueError('embedded buffer exceeds BIN')
    for view in doc.get('bufferViews', []):
        if view.get('byteOffset', 0) < 0 or view['byteLength'] < 0 or view.get('byteOffset', 0) + view['byteLength'] > doc['buffers'][view['buffer']]['byteLength']:
            raise ValueError('bufferView out of bounds')
    meshes = []
    for mesh in doc.get('meshes', []):
        primitives = []
        for p in mesh['primitives']:
            count = acc[p['indices']]['count'] if 'indices' in p else acc[p['attributes']['POSITION']]['count']
            primitives.append({'triangles': count // 3 if p.get('mode', 4) == 4 else None,
                               'vertices': acc[p['attributes']['POSITION']]['count'],
                               'morph_targets': len(p.get('targets', [])),
                               'skinning_attributes': all(k in p['attributes'] for k in ('JOINTS_0', 'WEIGHTS_0'))})
        meshes.append({'name': mesh.get('name'), 'target_names': mesh.get('extras', {}).get('targetNames', []), 'primitives': primitives})
    clips = []
    for clip in doc.get('animations', []):
        channels = []
        for channel in clip['channels']:
            sampler = clip['samplers'][channel['sampler']]
            target = channel['target']
            channels.append({'node': nodes[target['node']].get('name', target['node']), 'path': target['path'],
                             'keys': acc[sampler['input']]['count'],
                             'time_min': acc[sampler['input']].get('min'), 'time_max': acc[sampler['input']].get('max')})
        clips.append({'name': clip.get('name'), 'channels': channels})
    return {'file': path.name, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
            'asset': doc.get('asset'), 'meshes': meshes, 'materials': len(doc.get('materials', [])),
            'skins': [{'joints': [nodes[j].get('name', j) for j in s['joints']]} for s in doc.get('skins', [])],
            'animations': clips, 'extensions_required': doc.get('extensionsRequired', []),
            'external_uris': [r['uri'] for key in ('buffers', 'images') for r in doc.get(key, []) if 'uri' in r],
            'limits': 'Static inventory only; accessor payloads, deformation, playback, licenses and FPS are not validated.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('models', type=Path, nargs='+')
    args = parser.parse_args()
    try:
        result = [inspect(path) for path in args.models]
    except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error) as exc:
        parser.exit(1, f'inspection failed: {exc}\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
