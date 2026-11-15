import faulthandler
faulthandler.dump_traceback_later(30, exit=True)
import json,tempfile,time,subprocess
from pathlib import Path
from tkinter import font as tkfont
from PIL import Image,ImageDraw,ImageTk
from pocket_pi.app import App
from pocket_pi.display import TkDisplay
from pocket_pi.hdmi_ui import TouchUI
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import CHARACTERS,Companion,Mood
out=Path('docs/verification/five-character-2d-20261115');out.mkdir(parents=True,exist_ok=True)
assets=Path('software/assets/private_characters')
# Real renderer contact sheet at two distinct source times, without modifying source art.
r=Renderer(assets);sheet=Image.new('RGB',(640,5*268),'white');draw=ImageDraw.Draw(sheet)
for row,(character,emotion) in enumerate((('hachiware','wave'),('hachiware','idle'),('hachiware','hop'),('kurimanju','wave'),('kurimanju','happy'))):
 for col,t in enumerate((0,.35)):
  draw.text((col*320+8,row*268+6),f'{character} {emotion} t={t}s',fill='black')
  sheet.paste(r.draw(Companion(character=character,emotion=emotion),t,scene_only=True),(col*320,row*268+28))
sheet.save(out/'web-clips-contact.png')
with tempfile.TemporaryDirectory() as directory:
 app=App(Settings(Path(directory)/'settings'),json.loads(Path('software/config/hdmi-local-chat.json').read_text()), {},Renderer(assets))
 display=TkDisplay(app,size=(1280,800),title='A5 local five-character verification')
 root=display.root;root.geometry('1280x800+40+50');root.attributes('-topmost',True)
 ui=TouchUI(display);display.touch_ui=ui
 def render(width,height):
  ui.refresh(width,height)
  image=app.frame(.35,scene_only=True)
  display.photo=ImageTk.PhotoImage(image.resize(ui.scene_size))
  display.canvas.itemconfigure(display.image_id,image=display.photo)
  root.update()
 def contained(widget):
  if widget.winfo_class()=='Button':
   assert widget.winfo_ismapped(),widget.cget('text')
   y=widget.winfo_rooty()-ui.panel.winfo_rooty()
   assert y>=0 and y+widget.winfo_height()<=ui.panel.winfo_height(),(widget.cget('text'),y,widget.winfo_height(),ui.panel.winfo_height())
   assert widget.winfo_height()>=56
   if widget in ui.buttons.values() and not app.menu:
    assert tkfont.Font(font=widget.cget('font')).measure(widget.cget('text'))+16 <= widget.winfo_width()
  for child in widget.winfo_children():contained(child)
 for width,height in ((1280,800),(960,720)):
  root.geometry(f'{width}x{height}+40+50');root.update();render(width,height)
  for character in CHARACTERS:
   ui.buttons[character].invoke();render(width,height)
   assert app.state.character==character
   restored=App(Settings(app.settings.path),{}, {},Renderer(assets))
   assert restored.state.character==character;restored.close()
   contained(ui.panel)
   print(f'{width}x{height} actual Tk invoke + restart + all controls visible: {character}',flush=True)
  root.lift();root.update();time.sleep(.2)
  x,y=root.winfo_rootx(),root.winfo_rooty()
  subprocess.run(['screencapture','-x','-R',f'{x},{y},{width},{height}',str(out/f'native-{width}x{height}.png')],check=True)
  app.menu=True
  for page in range((len(app.menu_keys)+5)//6):
   app.selected=page*6;render(width,height);contained(ui.panel)
  print(f'{width}x{height} settings pages fully reachable',flush=True)
  app.menu=False;render(width,height)
 display.close()
