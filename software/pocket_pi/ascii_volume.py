"""Render the authorized Chiikawa Volume v3 master for comparison and baking."""
import hashlib
import json
import math
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .ascii_cache import VOLUME_BACKGROUND

CHIIKAWA_SHA256 = 'c152b9315aafc682dbfab7d3e8cc442fb2ce64ff4d34d81474536dd3a472bd71'
RASTER_SIZE = 270
FPS = 16
GRID = (135, 90)
STATES = {
    'idle': 'Idle', 'blink': 'Blink', 'touch': 'Wave', 'happy': 'Wave',
    'calm': 'Idle', 'surprised': 'Hop', 'tilt': 'Hop', 'hop': 'Hop',
    'turn': 'Turn', 'motion_tiny_hop': 'Hop', 'motion_startle': 'Hop',
    'motion_peek': 'Turn', 'motion_shy_sway': 'Listen', 'motion_nod': 'Listen',
    'motion_drowsy': 'Sleep', 'listen': 'Listen', 'think': 'Listen',
    'speak': 'Talk', 'sleepy': 'Sleep', 'dark': 'Sleep',
    'excited': 'Hop', 'proud': 'Wave', 'grateful': 'Listen', 'affectionate': 'Wave',
    'curious': 'Listen', 'playful': 'Hop', 'shy': 'Blink', 'worried': 'Listen',
    'sad': 'Idle', 'disappointed': 'Blink', 'frustrated': 'Hop', 'relieved': 'Idle',
}


def _matrix(translation, rotation, scale):
    x, y, z, w = rotation / np.linalg.norm(rotation)
    result = np.eye(4, dtype=np.float32)
    result[:3, :3] = np.array([
        [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)],
    ]) * scale
    result[:3, 3] = translation
    return result


def _sample(times, values, step, t, rotation):
    i = max(0, int(np.searchsorted(times, t, side='right')) - 1)
    a = values[i]
    if step or t <= times[i] or i == len(times) - 1:
        return a
    b = values[i+1]
    f = (t-times[i]) / (times[i+1]-times[i])
    if rotation:
        dot = np.dot(a, b)
        if dot < 0:
            b, dot = -b, -dot
        if dot < .9995:
            angle = math.acos(dot)
            return (math.sin((1-f)*angle)*a + math.sin(f*angle)*b) / math.sin(angle)
    return a + (b-a)*f


class ChiikawaScene:
    def __init__(self, path):
        with Path(path).open('rb') as file:
            raw = file.read(445017)
        self.source_sha256 = hashlib.sha256(raw).hexdigest()
        # Scope the reader to the checked master. Its mesh is untextured and has
        # no external buffers or interleaved vertex attributes.
        if self.source_sha256 != CHIIKAWA_SHA256:
            raise ValueError('Expected the supplied Chiikawa Volume v3 GLB')
        length = struct.unpack_from('<I', raw, 12)[0]
        gltf = json.loads(raw[20:20+length])
        buffer = memoryview(raw)[28+length:]

        def read(index):
            accessor = gltf['accessors'][index]
            width = {'SCALAR': 1, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[accessor['type']]
            dtype = {5121: 'u1', 5123: '<u2', 5126: '<f4'}

            def read_view(spec, component, count, columns):
                view = gltf['bufferViews'][spec['bufferView']]
                offset = view.get('byteOffset', 0) + spec.get('byteOffset', 0)
                return np.frombuffer(buffer, dtype[component], count*columns, offset).reshape(-1, columns)

            component, count = accessor['componentType'], accessor['count']
            data = (read_view(accessor, component, count, width) if 'bufferView' in accessor
                    else np.zeros((count, width), dtype=dtype[component]))
            sparse = accessor.get('sparse')
            if sparse:
                indices = sparse['indices']
                index = read_view(indices, indices['componentType'], sparse['count'], 1).ravel()
                data = data.copy()
                data[index] = read_view(sparse['values'], component, sparse['count'], width)
            return data

        defaults = {'translation': (0, 0, 0), 'rotation': (0, 0, 0, 1), 'scale': (1, 1, 1)}
        self.nodes = [({key: np.asarray(node.get(key, default), dtype=np.float32)
                        for key, default in defaults.items()}, node.get('children', []))
                      for node in gltf['nodes']]
        self.roots = gltf['scenes'][gltf['scene']]['nodes']
        skin = gltf['skins'][0]
        self.bones = skin['joints']
        self.inverse_bind = read(skin['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
        mesh = gltf['meshes'][0]
        self.rest_morph = np.array(mesh['weights'], dtype=np.float32)
        self.blink_index = mesh['extras']['targetNames'].index('Blink')
        parts = mesh['primitives']
        self.attributes = {
            name: np.concatenate([read(p['attributes'][name]) for p in parts])
            for name in ('POSITION', 'NORMAL', 'JOINTS_0', 'WEIGHTS_0')
        }
        self.targets = {
            name: np.concatenate([np.stack([read(t[name]) for t in p['targets']], axis=1)
                                  for p in parts])
            for name in ('POSITION', 'NORMAL')
        }
        triangles, tints = [], []
        first = 0
        for part in parts:
            indices = read(part['indices']).reshape(-1, 3).astype(np.int32)
            triangles.append(indices + first)
            first += gltf['accessors'][part['attributes']['POSITION']]['count']
            params = gltf['materials'][part['material']]['pbrMetallicRoughness']
            tints.extend([params.get('baseColorFactor', [1, 1, 1, 1])[:3]] * len(indices))
        self.triangles = np.concatenate(triangles)
        self.tints = np.array(tints, dtype=np.float32)
        self.clips = {}
        for clip in gltf['animations']:
            channels = []
            for channel in clip['channels']:
                sampler = clip['samplers'][channel['sampler']]
                target = channel['target']
                times = read(sampler['input']).ravel()
                values = read(sampler['output']).reshape(len(times), -1)
                channels.append((target['node'], target['path'], times, values,
                                 sampler['interpolation'] == 'STEP'))
            self.clips[clip['name']] = channels
        self.start = min(float(channel[2][0]) for channel in self.clips['Idle'])
        neutral, _ = self.pose('Idle', 0)
        low, high = neutral.min(0), neutral.max(0)
        self.pivot = (high+low)/2
        self.floor = float(low[1])
        self.scale = RASTER_SIZE*.73 / float(high[1]-low[1])
        self.baseline = RASTER_SIZE*.90
        y, x = np.ogrid[:RASTER_SIZE, :RASTER_SIZE]
        shadow = np.exp(-((x-RASTER_SIZE/2)/42)**2 - ((y-self.baseline-1)/4)**2)
        self.background = np.zeros((RASTER_SIZE, RASTER_SIZE, 4), dtype=np.uint8)
        self.background[:, :, :3] = (116, 120, 128)
        self.background[:, :, 3] = np.uint8(np.rint(75*shadow))

    def pose(self, action, elapsed):
        """Return deformed positions and normals with the authored rig applied."""
        clip = 'Idle' if action in ('Blink', 'Turn') else action
        t = self.start + max(0, elapsed) % 3
        local = [transform.copy() for transform, _ in self.nodes]
        morph = self.rest_morph
        for i, key, times, values, step in self.clips[clip]:
            value = _sample(times, values, step, t, key == 'rotation')
            if key == 'weights':
                morph = value
            else:
                local[i][key] = value
        if action == 'Blink':
            morph = morph.copy()
            morph[self.blink_index] = max(0, 1-abs(elapsed % 1.5-.375)/.12)
        world = np.empty((len(self.nodes), 4, 4), dtype=np.float32)

        def visit(i, parent):
            world[i] = parent @ _matrix(**local[i])
            for child in self.nodes[i][1]:
                visit(child, world[i])

        for root in self.roots:
            visit(root, np.eye(4, dtype=np.float32))
        skin = world[self.bones] @ self.inverse_bind
        blend = np.einsum('ij,ijkl->ikl', self.attributes['WEIGHTS_0'],
                          skin[self.attributes['JOINTS_0']])
        posed = []
        for name in ('POSITION', 'NORMAL'):
            value = self.attributes[name] + np.einsum('j,ijk->ik', morph, self.targets[name])
            posed.append(np.einsum('ijk,ik->ij', blend[:, :3, :3], value))
        posed[0] += blend[:, :3, 3]
        return tuple(posed)

    def render(self, action, elapsed):
        """Project the rig with one orthographic camera and resolve depth per pixel."""
        pos, normals = self.pose(action, elapsed)
        turn = elapsed % 3 / 3
        angle = math.tau * turn**2 * (3-2*turn) if action == 'Turn' else 0
        c, s = math.cos(angle), math.sin(angle)
        view = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]], dtype=np.float32)
        pos = (pos-self.pivot) @ view.T
        normals = normals @ view.T
        pos[:, 0] = pos[:, 0]*self.scale + RASTER_SIZE/2
        pos[:, 1] = self.baseline - (pos[:, 1]+self.pivot[1]-self.floor)*self.scale
        return self._rasterize(pos, normals)

    def _rasterize(self, pos, normals):
        triangle = pos[self.triangles]
        xy = triangle[:, :, :2]
        low = np.maximum(np.floor(xy.min(1)).astype(np.int32), 0)
        high = np.minimum(np.ceil(xy.max(1)).astype(np.int32), RASTER_SIZE-1)
        width, height = np.maximum(high-low+1, 0).T
        counts = width*height
        ids = np.repeat(np.arange(len(triangle), dtype=np.int32), counts)
        offset = np.arange(len(ids), dtype=np.int32) - np.repeat(
            counts.cumsum(dtype=np.int32)-counts, counts)
        px = low[ids, 0] + offset % width[ids]
        py = low[ids, 1] + offset // width[ids]
        point = np.stack((px, py), axis=1).astype(np.float32) + .5 - xy[ids, 0]
        a, b = (xy[:, 1]-xy[:, 0])[ids], (xy[:, 2]-xy[:, 0])[ids]
        determinant = a[:, 0]*b[:, 1]-b[:, 0]*a[:, 1]
        with np.errstate(divide='ignore', invalid='ignore'):
            u = (point[:, 0]*b[:, 1]-b[:, 0]*point[:, 1]) / determinant
            v = (a[:, 0]*point[:, 1]-point[:, 0]*a[:, 1]) / determinant
        valid = (u >= 0) & (v >= 0) & (u+v <= 1)
        ids, u, v = ids[valid], u[valid], v[valid]
        pixels = (py*RASTER_SIZE+px)[valid]
        weights = np.stack((1-u-v, u, v), axis=1)
        depth = np.einsum('ij,ij->i', triangle[ids, :, 2], weights)
        # Most positive Z is closest. Sort by pixel, then by descending depth.
        ordered = np.lexsort((-depth, pixels))
        sorted_pixels = pixels[ordered]
        unique = np.r_[True, sorted_pixels[1:] != sorted_pixels[:-1]]
        visible = ordered[unique]
        visible_ids = ids[visible]
        normals = np.einsum('ijk,ij->ik', normals[self.triangles[visible_ids]], weights[visible])
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-6)
        light = np.clip(normals @ np.array([-.56, .60, .57], dtype=np.float32), 0, 1)
        # Three tonal bands make the surface read after the mesh is sampled by
        # small glyphs. Keep a little continuous shading within each band.
        bands = np.select((light < .35, light < .73), (.22, .54), default=.91)
        illumination = bands + .09 * light
        # A nearer surface darkens the farther side of a depth seam. This
        # preserves the separations between the head, shoulders and feet.
        z = np.full(RASTER_SIZE**2, -np.inf, dtype=np.float32)
        z[pixels[visible]] = depth[visible]
        z = z.reshape(RASTER_SIZE, RASTER_SIZE)
        radius = 2
        padded = np.pad(z, radius, constant_values=-np.inf)
        near = np.maximum.reduce([
            padded[y:y+RASTER_SIZE, x:x+RASTER_SIZE]
            for y, x in ((0, radius), (2*radius, radius), (radius, 0), (radius, 2*radius))
        ]).ravel()[pixels[visible]]
        occlusion = np.clip((near-depth[visible]-.035)/.11, 0, 1)
        illumination *= 1 - .37*occlusion
        linear = np.clip(self.tints[visible_ids]*illumination[:, None], 0, 1)
        colors = np.where(linear <= .0031308, 12.92*linear, 1.055*linear**(1/2.4)-.055)
        image = self.background.copy()
        image.reshape(-1, 4)[pixels[visible], :3] = np.uint8(np.rint(colors*255))
        image.reshape(-1, 4)[pixels[visible], 3] = 255
        return Image.fromarray(image)


class VolumeGlyphs:
    """Draw the depth-shaded model on a fixed, dark 135 × 90 glyph grid."""

    def __init__(self, font_path):
        self.background = np.array(VOLUME_BACKGROUND, dtype=np.float32)
        self.ramp = ' .:-=+*#%@'
        font = ImageFont.truetype(font_path, 7)
        masks = []
        for glyph in self.ramp:
            tile = Image.new('L', (4, 6))
            ImageDraw.Draw(tile).text((2, 3), glyph, font=font, anchor='mm', fill=255)
            masks.append(np.asarray(tile, dtype=np.float32)/255)
        self.masks = np.stack(masks)

    def convert(self, image):
        samples = np.asarray(image.resize(GRID, Image.Resampling.BOX), dtype=np.float32)
        tint, alpha = samples[:, :, :3], samples[:, :, 3]/255
        value = tint.mean(2)/255
        # Lighten the porcelain glyph strokes while preserving the model's
        # cheek color and cocoa facial features.
        porcelain = (tint.max(2)-tint.min(2) < 22) & (value > .46)
        tint = np.where(porcelain[:, :, None], np.minimum(255, tint*1.26), tint)
        # Shadows and cheek color remain visible. Dark facial features retain
        # their ink color even where the surrounding fur chooses a dense glyph.
        density = np.uint8(np.rint(np.clip(alpha*(.37+.71*value), 0, 1)*(len(self.ramp)-1)))
        coverage = self.masks[density]
        coverage = np.where(porcelain[:, :, None, None], coverage**.45, coverage**.72)
        mask = coverage[:, :, :, :, None] * alpha[:, :, None, None, None]
        grid = self.background + mask*(tint[:, :, None, None, :]-self.background)
        rgb = grid.transpose(0, 2, 1, 3, 4).reshape(540, 540, 3)
        # A dotted floor gives a readable, stationary reference during the hop.
        rgb[492, 64:477:4] = (49, 55, 67)
        return Image.fromarray(np.uint8(np.rint(rgb)))
