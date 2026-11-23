"""Original-source image rendering. Never invents facial features."""
import math
import json
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .state import Mood
from .ascii_cache import AsciiCache, DEFAULT_CACHE
from .motions import names as motion_names, select as select_motion, offset as motion_offset

PALETTES={'usagi':('#f8ce62','#fff3c0'), 'chiikawa':('#efadc6','#fff9ef'), 'speaki':('#b4a0df','#fff0d9'), 'hachiware':('#96c7ed','#f2f9ff'), 'kurimanju':('#a87557','#fff1d4')}

@lru_cache(maxsize=16)
def font(size):
    for p in ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
              Path.home()/'.local/share/fonts/NotoSansCJK-Regular.ttc',
              '/System/Library/Fonts/AppleSDGothicNeo.ttc',
              '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(p).exists(): return ImageFont.truetype(p,size)
    return ImageFont.load_default()

def rgb565(image):
    raw=image.convert('RGB').tobytes(); out=bytearray(len(raw)//3*2)
    for i in range(0,len(raw),3):
        n=((raw[i]&248)<<8)|((raw[i+1]&252)<<3)|(raw[i+2]>>3)
        out[i//3*2]=n>>8;out[i//3*2+1]=n&255
    return bytes(out)

class Renderer:
    def __init__(self, asset_dir=None, pixel=False, cache_bytes=32*1024*1024, *, ascii_cache=DEFAULT_CACHE):
        self.assets = Path(asset_dir).resolve() if asset_dir else None
        self.pixel = pixel
        self.ascii_cache_path = ascii_cache
        self.ascii_cache = None
        self.cache={};self.expression_fallback=False
        self.frame_cache=OrderedDict();self.cache_bytes=cache_bytes;self.cached_bytes=0
        self.current_bounds=None;self.animation_bounds={}
    def sprite(self, character, mood, elapsed=0, emotion=None):
        self.procedural_fallback=False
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
            # Procedural presets reuse idle pixels; explicit manifest art wins.
            spec=states.get(emotion) if emotion and emotion!='neutral' else None
            if spec is None and emotion in motion_names(character):
                spec=states.get('idle');self.procedural_fallback=bool(spec)
            self.expression_fallback=bool(emotion and emotion!='neutral' and not spec)
            spec=spec or states.get(mood.value,states.get('idle'))
            if spec:
                frames=spec['frames'];duration=spec.get('frame_ms',250)
                if not isinstance(frames,list) or not 1<=len(frames)<=120:raise ValueError('Expected1..120 frames')
                if type(duration) is not int or not 20<=duration<=10000:raise ValueError('Invalid frame duration')
                # Check the entire sequence before opening any frame, so a
                # missing earlier file cannot hide an unsafe later path.
                for filename in frames:
                    if not (root/filename).resolve().is_relative_to(self.assets):raise ValueError('Asset path escapes root')
                name=frames[int(max(0,elapsed)*1000/duration)%len(frames)]
                if len(frames)==1:return self.load_frame(root/name,elapsed)
                # Multi-file expression sequences share one centered canvas and union.
                loaded=[]
                for filename in frames:
                    frame=self.load_frame(root/filename,elapsed);loaded.append((frame,self.current_bounds))
                width=max(f.width for f,b in loaded);height=max(f.height for f,b in loaded)
                boxes=[]
                for f,b in loaded:
                    if b:
                        dx=(width-f.width)//2;dy=(height-f.height)//2
                        boxes.append((b[0]+dx,b[1]+dy,b[2]+dx,b[3]+dy))
                self.current_bounds=(min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)) if boxes else None
                selected=loaded[int(max(0,elapsed)*1000/duration)%len(frames)][0]
                canvas=Image.new('RGBA',(width,height));canvas.paste(selected,((width-selected.width)//2,(height-selected.height)//2))
                return canvas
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
        if p not in self.animation_bounds:
            boxes=[f.getchannel('A').getbbox() for f in self.frame_cache[p][0]]
            boxes=[b for b in boxes if b]
            self.animation_bounds[p]=(min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)) if boxes else None
        self.current_bounds=self.animation_bounds[p]
        self.frame_cache.move_to_end(p)
        frames,durations,_=self.frame_cache[p];position=max(0,elapsed)*1000%sum(durations)
        for frame,duration in zip(frames,durations):
            if position<duration:return frame.copy()
            position-=duration
        return frames[-1].copy()
    def draw(self, state, elapsed=0, bottom_reserved=0, scene_only=False, *, ascii_mode=False, output_size=None):
        im=Image.new('RGB',(320,240),'#152235'); d=ImageDraw.Draw(im)
        self.expression_fallback=False;self.current_bounds=None
        self.missing_asset=False
        art = None
        if ascii_mode:
            if self.ascii_cache is None:
                self.ascii_cache = AsciiCache(self.ascii_cache_path)
            art = self.ascii_cache.frame(state.character, state.mood.value, state.emotion, elapsed)
        sprite=None
        if art is None:
            try:sprite=self.sprite(state.character,state.mood,elapsed,state.emotion)
            except FileNotFoundError:self.missing_asset=True
        # Fixed union of alpha bounds over the entire animation, never per-frame zoom.
        subtitle=not scene_only and state.mood in (Mood.LISTEN,Mood.THINK,Mood.SPEAK,Mood.ERROR) and bool(state.message.strip())
        area=(8,8,312,min(194 if subtitle else 232,240-bottom_reserved))
        if sprite:
            if self.current_bounds:sprite=sprite.crop(self.current_bounds)
            w,h=sprite.size;available_w=area[2]-area[0];available_h=area[3]-area[1]-8
            motion, motion_time=select_motion(state.character,state.mood.value,state.emotion,elapsed)
            if state.emotion in motion_names(state.character) and not self.procedural_fallback:motion=None
            # Reserve room for a full preset even at its zero-displacement frame.
            explicit=state.emotion in motion_names(state.character)
            mx=motion.x if motion and explicit else 0; my=motion.y if motion and explicit else 0
            scale=min(max(1,available_w-2*mx)/w,max(1,available_h-2*my)/h)
            sprite=sprite.resize((max(1,round(w*scale)),max(1,round(h*scale))),Image.Resampling.NEAREST if self.pixel else Image.Resampling.LANCZOS)
            bob=round(math.sin(elapsed*3)*3)
            x=(320-sprite.width)//2;y=area[1]+(area[3]-area[1]-sprite.height)//2+bob
            if motion:
                dx,dy=motion_offset(motion,motion_time);x+=round(dx);y+=round(dy)
            x=max(area[0],min(x,area[2]-sprite.width))
            y=max(area[1],min(y,area[3]-sprite.height))
            im.paste(sprite,(x,y),sprite)
        elif art is None:
            d.text((85,108),'캐릭터 파일 누락' if self.missing_asset else '캐릭터 이미지 없음',font=font(15),fill='#d9e8ee')
        # Small unobtrusive menu affordance. Existing title-area touch and M key work.
        if not scene_only:
            d.rounded_rectangle((291,4,317,27),5,fill='#24344a')
            for y in (10,15,20):d.line((298,y,310,y),fill='#c4d5e7',width=1)
        if subtitle:
            text=' '.join(state.message.splitlines());lines=[];line=''
            for c in text:
                if d.textlength(line+c,font=font(12))>292:lines.append(line);line=''
                line+=c
            lines.append(line)
            d.rounded_rectangle((6,197,314,238),5,fill='#24344a')
            for n,line in enumerate(lines[:2]):d.text((14,201+n*16),line,font=font(12),fill='#e8edf4')
        if ascii_mode and art is None:
            d.rectangle((8,8,132,22), fill='#24344a')
            d.text((12,9), 'ASCII unavailable / 2D', font=font(10), fill='#e8edf4')
        if art is not None:
            # Paint at viewport resolution instead of shrinking the 90-column
            # art into the low-resolution 2D canvas then enlarging it in Tk.
            w,h = output_size or im.size
            scale = min(1, 1600 / w, 1200 / h)
            w,h = max(1,round(w*scale)),max(1,round(h*scale))
            im=im.resize((w,h),Image.Resampling.LANCZOS)
            x1,y1,x2,y2=area
            # Avoid the top-right compact menu affordance.
            top=max(y1,30) if not scene_only else y1
            edge=max(1, min(int((x2-x1)*w/320), int((y2-top)*h/240)))
            x=(w-edge)//2
            y=int((top+y2)*h/480-edge/2)
            im.paste(art.resize((edge,edge),Image.Resampling.LANCZOS),(x,y))
        elif self.pixel:
            im=im.resize((160,120),Image.Resampling.NEAREST).resize((320,240),Image.Resampling.NEAREST)
        return im

