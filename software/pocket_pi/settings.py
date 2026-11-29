import json, os, tempfile
from pathlib import Path
from .state import CHARACTERS
from .themes import DEFAULT_THEME, THEME_LABELS
DEFAULTS={'character':'usagi','volume':60,'brightness':70,'animation':True,'dialogue':True,'pixel':False,'reaction':70,'sleep_seconds':120,'favorites':{},'visual_mode':'2d','three_d_favorites':{},'ascii_favorites':{}}

DEFAULTS['theme'] = DEFAULT_THEME

_RETIRED = ('kurimanju', 'speaki')
_FAVORITES = ('favorites', 'three_d_favorites', 'ascii_favorites')


def _read_saved_settings(path):
    data = json.loads(path.read_text())
    if isinstance(data, dict):
        if data.get('character') in _RETIRED:
            data['character'] = 'chiikawa'
        for key in _FAVORITES:
            favorites = data.get(key)
            if isinstance(favorites, dict):
                for character in _RETIRED:
                    favorites.pop(character, None)
    return validate(data)


def validate(data):
    if not isinstance(data,dict):raise ValueError('Settings must be an object')
    out=dict(DEFAULTS)
    for k,v in data.items():
        if k not in out:raise ValueError('Unknown setting:'+k)
        if k=='character' and v not in CHARACTERS:raise ValueError('Unknown character')
        if k == 'theme' and (not isinstance(v, str) or v not in THEME_LABELS):
            raise ValueError('Unknown background theme')
        if k=='visual_mode' and v not in ('2d','ascii','3d'):raise ValueError('Unknown visual mode')
        if k in ('volume','brightness','reaction') and (type(v) is not int or not 0<=v<=100):raise ValueError('Level must be0..100 integer')
        if k in ('animation','dialogue','pixel') and type(v) is not bool:raise ValueError('Toggle must be boolean')
        if k=='sleep_seconds' and (type(v) is not int or v not in (0,30,60,120,300)):raise ValueError('Invalid sleep interval')
        if k in _FAVORITES:
            if not isinstance(v,dict) or any(c not in CHARACTERS or not isinstance(m,str) or not m.replace('_','').isalnum() or len(m)>40 for c,m in v.items()):raise ValueError('Invalid favorites')
            v=dict(v)
            if k=='three_d_favorites' and any(m not in ('wave','hop') for m in v.values()):raise ValueError('Invalid 3D favorite')
        out[k]=v
    if 'ascii_favorites' not in data:
        out['ascii_favorites'] = dict(out['favorites'])
    return out

class Settings:
    def __init__(self,path):
        self.path=Path(path).expanduser();self.values=dict(DEFAULTS)
        if self.path.exists():
            self.values = _read_saved_settings(self.path)
    def update(self,**changes):
        values=validate({**self.values,**changes});self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix='.settings-',dir=self.path.parent)
        try:
            with os.fdopen(fd,'w') as f:json.dump(values,f,indent=2);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path);self.values=values
        finally:
            if os.path.exists(tmp):os.unlink(tmp)

