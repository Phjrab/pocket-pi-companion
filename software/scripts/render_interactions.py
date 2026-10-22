"""Reproducible source-image animation demo, no real sensor/model claims."""
from pathlib import Path
from PIL import Image
from pocket_pi.render import Renderer
from pocket_pi.state import Companion
root=Path(__file__).resolve().parents[1]
r=Renderer(root/'assets/private_characters');frames=[];tiles=[]
for character,emotions in [('usagi',('happy','sad','excited')),('chiikawa',('happy','sad','sleepy')),('speaki',('happy','surprised','calm','curious','touched','excited'))]:
    for emotion in emotions:
        s=Companion(character=character,emotion=emotion,intensity=.8,message='SOURCE CUTOUT / '+emotion)
        for i in range(20):frames.append(r.draw(s,i/10))
        tiles.append(frames[-15])
frames[0].save(root/'docs/demo/interactive-emotions.gif',save_all=True,append_images=frames[1:],duration=100,loop=0)
sheet=Image.new('RGB',(960,960))
for i,im in enumerate(tiles):sheet.paste(im,((i%3)*320,(i//3)*240))
sheet.save(root/'docs/demo/interactive-emotions.png')
print('Rendered12 original emotion clips,24seconds; no hardware accessed.')
