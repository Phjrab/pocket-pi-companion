"""Original-source image rendering. Never invents facial features."""
import math
import json
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .state import Mood

PALETTES={'usagi':('#f8ce62','#fff3c0'), 'chiikawa':('#efadc6','#fff9ef'), 'speaki':('#b4a0df','#fff0d9')}

@lru_cache(maxsize=16)
def font(size):
    for p in ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(p).exists(): return ImageFont.truetype(p,size)
    return ImageFont.load_default()

def rgb565(image):
    raw=image.convert('RGB').tobytes(); out=bytearray(len(raw)//3*2)
    for i in range(0,len(raw),3):
        n=((raw[i]&248)<<8)|((raw[i+1]&252)<<3)|(raw[i+2]>>3)
        out[i//3*2]=n>>8;out[i//3*2+1]=n&255
    return bytes(out)

class Renderer:
    def __init__(self, asset_dir=None, pixel=False, cache_bytes=32*1024*1024):
        self.assets = Path(asset_dir).resolve() if asset_dir else None
        self.pixel = pixel
        self.cache={};self.expression_fallback=False
        self.frame_cache=OrderedDict();self.cache_bytes=cache_bytes;self.cached_bytes=0
    def sprite(self, character, mood, elapsed=0, emotion=None):
        if not self.assets:return None
        root=(self.assets/character).resolve()
        if not root.is_relative_to(self.assets):raise ValueError('Asset path escapes root')
        manifest=(root/'animation.json').resolve()
        if not manifest.is_relative_to(self.assets):raise ValueError('Manifest path escapes root')
        if manifest.is_file():
            if manifest not in self.cache:
                if manifest.stat().st_size>65536:raise ValueError('Manifest too large')
                self.cache[manifest]=json.loads(manifest.read_text())
            states=self.cache[manifest].get('states',{})
            spec=states.get(emotion) if emotion and emotion!='neutral' else None
            self.expression_fallback=bool(emotion and emotion!='neutral' and not spec)
            spec=spec or states.get(mood.value,states.get('idle'))
            if spec:
                frames=spec['frames'];duration=spec.get('frame_ms',250)
                if not isinstance(frames,list) or not 1<=len(frames)<=120:raise ValueError('Expected1..120 frames')
                if type(duration) is not int or not 20<=duration<=10000:raise ValueError('Invalid frame duration')
                name=frames[int(max(0,elapsed)*1000/duration)%len(frames)]
                return self.load_frame(root/name,elapsed)
        for state in (mood.value,'idle'):
            for ext in ('gif','png'):
                p=root/(state+'.'+ext)
                if p.is_file():return self.load_frame(p,elapsed)
        return None
    def load_frame(self,path,elapsed):
        p=path.resolve()
        if not p.is_relative_to(self.assets):raise ValueError('Asset path escapes root')
        if p not in self.frame_cache:
            frames=[];durations=[]
            with Image.open(p) as im:
                count=getattr(im,'n_frames',1)
                start=1 if im.info.get('default_image',False) else 0
                if count>240 or im.width*im.height*count>40_000_000:raise ValueError('Animation too large')
                scale=min(1,172/im.width,146/im.height)
                estimate=(count-start)*max(1,round(im.width*scale))*max(1,round(im.height*scale))*4
                if estimate>self.cache_bytes:raise ValueError('Animation exceeds frame cache budget')
                while self.frame_cache and self.cached_bytes+estimate>self.cache_bytes:
                    _,(_,_,size)=self.frame_cache.popitem(last=False);self.cached_bytes-=size
                for i in range(start,count):
                    # Pillow composites APNG disposal/blend before convert; never flatten alpha.
                    im.seek(i);frame=im.convert('RGBA');frame.thumbnail((172,146),Image.Resampling.LANCZOS)
                    frames.append(frame);durations.append(max(20,int(im.info.get('duration',100))))
            size=sum(f.width*f.height*4 for f in frames)
            while self.frame_cache and self.cached_bytes+size>self.cache_bytes:
                _,(_,_,old)=self.frame_cache.popitem(last=False);self.cached_bytes-=old
            if size>self.cache_bytes:raise ValueError('Animation exceeds frame cache budget')
            self.frame_cache[p]=(frames,durations,size);self.cached_bytes+=size
        self.frame_cache.move_to_end(p)
        frames,durations,_=self.frame_cache[p];position=max(0,elapsed)*1000%sum(durations)
        for frame,duration in zip(frames,durations):
            if position<duration:return frame.copy()
            position-=duration
        return frames[-1].copy()
    def draw(self, state, elapsed=0):
        im=Image.new('RGB',(320,240),'#152235'); d=ImageDraw.Draw(im)
        accent,fill=PALETTES[state.character]
        d.rounded_rectangle((8,8,312,33),8,fill='#24344a')
        d.text((17,13),state.character.upper(),font=font(12),fill=accent)
        d.text((230,14),state.mood.value.upper(),font=font(10),fill='#d9e8ee')
        bob=int(math.sin(elapsed*3)*(3+state.intensity*4)); self.expression_fallback=False
        sprite=self.sprite(state.character,state.mood,elapsed,state.emotion)
        if sprite:
            # Preserve all original pixels/aspect ratio, only whole-image motion/scale.
            pulse=1+.025*math.sin(elapsed*5) if state.mood in (Mood.SPEAK,Mood.TOUCH) else 1
            sprite.thumbnail((int(160*pulse),int(136*pulse)),Image.Resampling.NEAREST if self.pixel else Image.Resampling.LANCZOS)
            im.paste(sprite,((320-sprite.width)//2,43+bob),sprite)
            d.text((80,178),('BASE ART / '+state.emotion.upper()) if self.expression_fallback else ('SOURCE ART / '+state.emotion.upper()),font=font(10),fill='#97a5b8')
        else:
            d.text((73,92),'ORIGINAL ASSET REQUIRED',font=font(12),fill=accent)
            d.text((70,115),'No substitute character drawing',font=font(11),fill='#a9bbce')
            d.text((133,145),'.'*(int(elapsed*3)%3+1),font=font(18),fill=accent)
        if state.intensity:
            d.rectangle((10,37,10+int(100*state.intensity),39),fill=accent)
        # Wrap without silently overflowing the tiny screen; latest 2-line preview only.
        text=' '.join(state.message.splitlines()); lines=[]; line=''
        for c in text:
            if d.textlength(line+c,font=font(11))>288: lines.append(line);line=''
            line+=c
        lines.append(line)
        for n,line in enumerate(lines[:2]): d.text((16,194+n*14),line,font=font(11),fill='#e8edf4')
        d.text((16,226),'SPACE: talk  TAB: skin  ESC: cancel',font=font(9),fill='#91a4b8')
        if self.pixel: im=im.resize((160,120),Image.Resampling.NEAREST).resize((320,240),Image.Resampling.NEAREST)
        return im
