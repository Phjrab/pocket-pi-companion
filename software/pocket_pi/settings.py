import json, os, tempfile
from pathlib import Path
DEFAULTS={'character':'usagi','volume':60,'brightness':70,'animation':True,'dialogue':True,'pixel':False,'reaction':70,'sleep_seconds':120,'favorites':{}}

def validate(data):
    if not isinstance(data,dict):raise ValueError('Settings must be an object')
    out=dict(DEFAULTS)
    for k,v in data.items():
        if k not in out:raise ValueError('Unknown setting:'+k)
        if k=='character' and v not in ('usagi','chiikawa','speaki'):raise ValueError('Unknown character')
        if k in ('volume','brightness','reaction') and (type(v) is not int or not 0<=v<=100):raise ValueError('Level must be0..100 integer')
        if k in ('animation','dialogue','pixel') and type(v) is not bool:raise ValueError('Toggle must be boolean')
        if k=='sleep_seconds' and (type(v) is not int or v not in (0,30,60,120,300)):raise ValueError('Invalid sleep interval')
        if k=='favorites':
            if not isinstance(v,dict) or any(c not in ('usagi','chiikawa','speaki') or not isinstance(m,str) or not m.replace('_','').isalnum() or len(m)>40 for c,m in v.items()):raise ValueError('Invalid favorites')
            v=dict(v)
        out[k]=v
    return out

class Settings:
    def __init__(self,path):
        self.path=Path(path).expanduser();self.values=dict(DEFAULTS)
        if self.path.exists():self.values=validate(json.loads(self.path.read_text()))
    def update(self,**changes):
        values=validate({**self.values,**changes});self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix='.settings-',dir=self.path.parent)
        try:
            with os.fdopen(fd,'w') as f:json.dump(values,f,indent=2);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path);self.values=values
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
