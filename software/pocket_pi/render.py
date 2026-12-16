"""Original-source image rendering. Never invents facial features."""
import math
import json
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
from .state import CHARACTERS, Mood
from .themes import THEME_DIR, THEME_LABELS, draw_christmas_tree
from .ascii_cache import AsciiCache, DEFAULT_CACHE, VOLUME_BACKGROUND
from .motions import expression_pose, names as motion_names, select as select_motion, offset as motion_offset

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


def bounded_size(size):
    w, h = size
    scale = min(1, 1600/w, 1200/h)
    return max(1, round(w*scale)), max(1, round(h*scale))


@lru_cache(maxsize=2)
def _theme_source(theme):
    if theme == 'classic' or theme not in THEME_LABELS:
        return None
    path = THEME_DIR / (theme + '.webp')
    try:
        with Image.open(path) as source:
            return source.convert('RGB')
    except (OSError, ValueError):
        return None


@lru_cache(maxsize=2)
def _backdrop(theme, size):
    return ImageOps.fit(_theme_source(theme), size, Image.Resampling.LANCZOS)


def _scene_background(theme, size, seconds):
    image = _backdrop(theme, size).copy()
    if theme == 'christmas':
        draw_christmas_tree(image, seconds)
    return image


def _remove_ascii_matte(art, color):
    # PNGs baked before themes have antialiased ink blended into an opaque
    # matte. Recover premultiplied ink before rotation or resizing.
    matte = Image.new('RGB', art.size, color)
    red, green, blue = ImageChops.difference(art, matte).split()
    delta = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    alpha = delta.point(lambda value: min(255, value * 4))
    ink = [ImageChops.subtract(channel, alpha.point(lambda a: round(bg*(255-a)/255)))
           for channel, bg in zip(art.split(), color)]
    strokes = Image.merge('RGBa', (*ink, alpha)).convert('RGBA')

    # Restore contrast inside the character's outline. Bridge the small gaps
    # between printed glyphs on a coarse grid, then exclude exterior space.
    cells = alpha.resize((90, 90), Image.Resampling.BOX).point(lambda a: 255 if a >= 8 else 0)
    joined = cells.filter(ImageFilter.MaxFilter(3))
    exterior = ImageOps.expand(joined, border=1)
    ImageDraw.floodfill(exterior, (0, 0), 128)
    holes = exterior.crop((1, 1, 91, 91)).point(lambda a: 255 if a == 0 else 0)
    full_scene = exterior.histogram()[128] <= cells.width*cells.height*.12
    if not full_scene:
        support = ImageChops.lighter(joined, holes).filter(ImageFilter.MinFilter(3))
    else:
        # Full-scene legacy art can have glyphs all the way into its corners.
        # Tint its enclosed white areas, leaving the spaces between strokes open.
        support = holes.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(5))
    support = support.resize(art.size, Image.Resampling.BILINEAR).point(lambda a: round(a*.87))
    halo_strength = .12 if full_scene else .48
    halo = alpha.filter(ImageFilter.MaxFilter(3)).point(lambda a: round(a*halo_strength))
    backing = matte.convert('RGBA')
    backing.putalpha(ImageChops.lighter(support, halo))
    backing.alpha_composite(strokes)
    return backing


def decode_dimensions(width, height, limit, pixel_budget):
    scale = min(1, limit[0]/width, limit[1]/height)
    if round(width*scale)*round(height*scale) <= pixel_budget:
        return max(1, round(width*scale)), max(1, round(height*scale))
    # Keep large clips renderable within the existing cache byte budget.
    scale = min(scale, math.sqrt(pixel_budget/(width*height)))
    return max(1, int(width*scale)), max(1, int(height*scale))


class Renderer:
    def __init__(self, asset_dir=None, pixel=False, cache_bytes=32*1024*1024, *, ascii_cache=DEFAULT_CACHE):
        self.assets = Path(asset_dir).resolve() if asset_dir else None
        self.pixel = pixel
        self.ascii_cache_path = ascii_cache
        self.ascii_cache = None
        self.cache={};self.expression_fallback=False
        self.frame_cache=OrderedDict();self.cache_bytes=cache_bytes;self.cached_bytes=0
        self.current_bounds=None;self.animation_bounds={}
        self.ascii_cutout = None
    def supported_ascii_motions(self, character):
        return self._get_ascii_cache().supported_motions(character)

    def _get_ascii_cache(self):
        if self.ascii_cache is None:
            self.ascii_cache = AsciiCache(self.ascii_cache_path)
        return self.ascii_cache

    def sprite(self, character, mood, elapsed=0, emotion=None, *, decode_size=(172,146)):
        self.procedural_fallback=False
        if not self.assets or character not in CHARACTERS:return None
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
            pose = expression_pose(emotion)
            if spec is None and pose:
                spec = states.get(pose.source) or states.get('idle')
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
                if len(frames)==1:return self.load_frame(root/name,elapsed,decode_size=decode_size)
                # Multi-file expression sequences share one centered canvas and union.
                loaded=[]
                for filename in frames:
                    frame=self.load_frame(root/filename,elapsed,decode_size=decode_size);loaded.append((frame,self.current_bounds))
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
                if p.is_file():return self.load_frame(p,elapsed,decode_size=decode_size)
        return None
    def load_frame(self,path,elapsed,*,decode_size=(172,146)):
        p=path.resolve()
        if not p.is_relative_to(self.assets):raise ValueError('Asset path escapes root')
        # Nearby live resize events reuse a decode rather than reloading the clip.
        if decode_size[0]>304 or decode_size[1]>216:
            decode_size = tuple(max(1, math.ceil(side/64)*64) for side in decode_size)
        key = p, decode_size
        if key not in self.frame_cache:
            frames=[];durations=[]
            with Image.open(p) as im:
                count=getattr(im,'n_frames',1)
                start=1 if im.info.get('default_image',False) else 0
                if not start<count<=240 or im.width*im.height*count>40_000_000:raise ValueError('Animation too large')
                pixels = self.cache_bytes // ((count-start)*4)
                prior_scale = min(1, 172/im.width, 146/im.height)
                prior_pixels = max(1,round(im.width*prior_scale))*max(1,round(im.height*prior_scale))
                if prior_pixels>pixels:raise ValueError('Animation exceeds frame cache budget')
                dimensions = decode_dimensions(im.width, im.height, decode_size, pixels)
                estimate = (count-start)*dimensions[0]*dimensions[1]*4
                while self.frame_cache and self.cached_bytes+estimate>self.cache_bytes:
                    old_key,(_,_,size)=self.frame_cache.popitem(last=False)
                    self.animation_bounds.pop(old_key, None)
                    self.cached_bytes-=size
                for i in range(start,count):
                    # Pillow composites APNG disposal/blend before convert; never flatten alpha.
                    im.seek(i)
                    frame=im.convert('RGBA')
                    if frame.size != dimensions:
                        frame=frame.resize(dimensions,Image.Resampling.LANCZOS)
                    frames.append(frame);durations.append(max(20,int(im.info.get('duration',100))))
            size=sum(f.width*f.height*4 for f in frames)
            while self.frame_cache and self.cached_bytes+size>self.cache_bytes:
                old_key,(_,_,old)=self.frame_cache.popitem(last=False)
                self.animation_bounds.pop(old_key, None)
                self.cached_bytes-=old
            if size>self.cache_bytes:raise ValueError('Animation exceeds frame cache budget')
            self.frame_cache[key]=(frames,durations,size);self.cached_bytes+=size
        if key not in self.animation_bounds:
            boxes=[f.getchannel('A').getbbox() for f in self.frame_cache[key][0]]
            boxes=[b for b in boxes if b]
            self.animation_bounds[key]=(min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)) if boxes else None
        self.current_bounds=self.animation_bounds[key]
        self.frame_cache.move_to_end(key)
        frames,durations,_=self.frame_cache[key];position=max(0,elapsed)*1000%sum(durations)
        for frame,duration in zip(frames,durations):
            if position<duration:return frame.copy()
            position-=duration
        return frames[-1].copy()
    def draw(self, state, elapsed=0, bottom_reserved=0, scene_only=False, *, ascii_mode=False, output_size=None, theme='classic', scene_time=0):
        self.expression_fallback=False;self.current_bounds=None
        self.missing_asset=False
        art, ascii_motion, volume = None, False, False
        pose = None if state.selected_motion else expression_pose(state.emotion)
        if ascii_mode:
            art, ascii_motion, volume = self._get_ascii_cache().sample(
                state.character, pose.source if pose else state.mood.value, state.emotion, elapsed)
        native = bounded_size(output_size) if output_size and scene_only and not (ascii_mode or self.pixel) else None
        sx, sy = (native[0]/320, native[1]/240) if native else (1, 1)
        sprite=None
        if art is None:
            # Keep the standalone sprite API's preview size. The display uses
            # the actual drawing area as the decode target.
            decode_size = max(1,round(304*sx)), max(1,round(216*sy))
            try:sprite=self.sprite(state.character,state.mood,elapsed,state.emotion,decode_size=decode_size)
            except FileNotFoundError:self.missing_asset=True
        themed = theme != 'classic' and _theme_source(theme) is not None
        base_size = native if sprite and native else (320, 240)
        if themed and art is not None:
            im = Image.new('RGBA', base_size)  # Logical overlay for menu and captions.
        elif themed:
            im = _scene_background(theme, base_size, scene_time)
        else:
            im = Image.new('RGB', base_size, VOLUME_BACKGROUND if volume else '#152235')
        d = ImageDraw.Draw(im)
        # Fixed union of alpha bounds over the entire animation, never per-frame zoom.
        subtitle=not scene_only and state.mood in (Mood.LISTEN,Mood.THINK,Mood.SPEAK,Mood.ERROR) and bool(state.message.strip())
        area=(8,8,312,min(194 if subtitle else 232,240-bottom_reserved))
        if sprite:
            if self.current_bounds:sprite=sprite.crop(self.current_bounds)
            if pose and pose.lean:
                sprite = sprite.rotate(pose.lean, Image.Resampling.NEAREST if self.pixel else Image.Resampling.BICUBIC,
                                       expand=True)
            w,h=sprite.size;available_w=area[2]-area[0];available_h=area[3]-area[1]-8
            motion, motion_time=select_motion(state.character,state.mood.value,state.emotion,elapsed)
            if pose:
                motion, motion_time = pose.motion, elapsed
            elif state.emotion in motion_names(state.character) and not self.procedural_fallback:
                motion = None
            # Reserve room for a full preset even at its zero-displacement frame.
            explicit=bool(pose) or state.emotion in motion_names(state.character)
            mx=motion.x if motion and explicit else 0; my=motion.y if motion and explicit else 0
            scale=min(max(1,available_w-2*mx)/w,max(1,available_h-2*my)/h)
            logical_w, logical_h = max(1,round(w*scale)), max(1,round(h*scale))
            sprite=sprite.resize((max(1,round(logical_w*sx)),max(1,round(logical_h*sy))),
                                 Image.Resampling.NEAREST if self.pixel else Image.Resampling.LANCZOS)
            bob = 0 if motion and explicit else round(math.sin(elapsed*3)*3)
            x=(320-logical_w)//2;y=area[1]+(area[3]-area[1]-logical_h)//2+bob
            if motion:
                dx,dy=motion_offset(motion,motion_time);x+=round(dx);y+=round(dy)
            x=max(area[0],min(x,area[2]-logical_w))
            y=max(area[1],min(y,area[3]-logical_h))
            im.paste(sprite,(round(x*sx),round(y*sy)),sprite)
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
            w,h = bounded_size(output_size or im.size)
            if themed:
                background = _scene_background(theme, (w,h), scene_time)
                if not scene_only:
                    overlay = im.resize((w,h),Image.Resampling.LANCZOS)
                    background.paste(overlay, (0,0), overlay)
                im = background
                if self.ascii_cutout is None or self.ascii_cutout[0] is not art or self.ascii_cutout[1] != volume:
                    matte = VOLUME_BACKGROUND if volume else (255, 255, 255)
                    self.ascii_cutout = art, volume, _remove_ascii_matte(art, matte)
                art = self.ascii_cutout[2]
            else:
                im=im.resize((w,h),Image.Resampling.LANCZOS)
            x1,y1,x2,y2=area
            # Avoid the top-right compact menu affordance.
            top=max(y1,30) if not scene_only else y1
            motion, motion_time = (select_motion(state.character, state.mood.value, state.emotion, elapsed)
                                   if ascii_motion else (None, 0))
            if pose:
                motion, motion_time = pose.motion, elapsed
            explicit = pose is not None or (motion and state.emotion in motion_names(state.character))
            mx = math.ceil(motion.x*w/320) if explicit else 0
            my = math.ceil(motion.y*h/240) if explicit else 0
            edge=max(1, min(int((x2-x1)*w/320)-2*mx, int((y2-top)*h/240)-2*my))
            x=(w-edge)//2
            y=int((top+y2)*h/480-edge/2)
            if motion:
                dx, dy = motion_offset(motion, motion_time)
                x += round(dx*w/320)
                y += round(dy*h/240)
            if pose and pose.lean:
                # The precomputed square also contains its opaque backing.
                # Expanding before fitting keeps corner glyphs in the viewport.
                art = art.rotate(pose.lean, Image.Resampling.BICUBIC, expand=True,
                                 fillcolor=None if themed else (VOLUME_BACKGROUND if volume else 'white'))
            art = art.resize((edge,edge),Image.Resampling.LANCZOS)
            # Idle translations can move the edge of the white backing. Keep
            # the compact menu and subtitle outside the paint region.
            first = max(y, math.ceil(top*h/240))
            last = min(y+edge, math.floor(y2*h/240))
            if first < last:
                part = art.crop((0,first-y,edge,last-y))
                im.paste(part, (x,first), part if themed else None)
        elif self.pixel:
            im=im.resize((160,120),Image.Resampling.NEAREST).resize((320,240),Image.Resampling.NEAREST)
        return im

