"""Deterministic character-first UI preview using unchanged private source assets."""
from pathlib import Path
from PIL import Image
from pocket_pi.render import Renderer
from pocket_pi.state import Companion
root=Path(__file__).resolve().parents[1];out=root/'docs/demo/character-focus';out.mkdir(parents=True,exist_ok=True)
r=Renderer(root/'assets/private_characters');frames=[];tiles=[]
for character,emotion in [('usagi','excited'),('chiikawa','happy'),('speaki','curious')]:
    s=Companion(character=character,emotion=emotion,intensity=.8,message='')
    clip=[r.draw(s,i/10) for i in range(40)];frames.extend(clip);tiles.append(clip[5]);clip[5].save(out/(character+'.png'))
frames[0].save(out/'preview.gif',save_all=True,append_images=frames[1:],duration=100,loop=0)
sheet=Image.new('RGB',(960,240))
for i,im in enumerate(tiles):sheet.paste(im,(320*i,0))
sheet.save(out/'contact-sheet.png')
