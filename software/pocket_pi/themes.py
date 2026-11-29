"""Scene backgrounds shared by the HDMI and software renderers."""
from pathlib import Path
from functools import lru_cache
from PIL import Image

DEFAULT_THEME = 'attic'
THEME_LABELS = {
    'attic': '다락방',
    'christmas': '크리스마스 트리',
    'garden': '봄 정원',
    'seaside': '노을 바닷가',
    'classic': '기본 배경',
}
THEME_DIR = Path(__file__).with_name('three_d_web') / 'themes'


def theme_routes(prefix=''):
    routes = {
        f'{prefix}themes/{key}.webp': ('image/webp', (THEME_DIR / f'{key}.webp').read_bytes())
        for key in THEME_LABELS if key != 'classic'
    }
    routes[prefix+'themes/tree-spin.webp'] = ('image/webp', (THEME_DIR/'tree-spin.webp').read_bytes())
    routes[prefix+'scene-tree.js'] = ('text/javascript; charset=utf-8', (THEME_DIR.parent/'scene-tree.js').read_bytes())
    return routes


def snapshot_theme(value):
    return value if isinstance(value, str) and value in THEME_LABELS else 'classic'


@lru_cache(maxsize=1)
def _tree_atlas():
    with Image.open(THEME_DIR/'tree-spin.webp') as source:
        return source.convert('RGBA')


@lru_cache(maxsize=2)
def _tree_tile(frame, width, height):
    x, y = (frame % 12)*256, (frame // 12)*320
    tile = _tree_atlas().crop((x,y,x+256,y+320))
    return tile.resize((width,height),Image.Resampling.BILINEAR)


def draw_christmas_tree(image, seconds):
    """Draw the shared 8-second loop onto a writable room image before the pet."""
    w, h = image.size
    height = max(1, round(min(h*.84, w*.35*1.25)))
    width = max(1, round(height*.8))
    x, y = round(w*.025), round(h*.89)-height
    tree = _tree_tile(int(max(0,seconds)*12) % 96, width, height)
    if image.mode == 'RGBA':
        image.alpha_composite(tree,(x,y))
    else:
        image.paste(tree,(x,y),tree)
