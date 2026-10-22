"""Actual event-driven App preview. Synthetic input, not a hardware/ASR recording."""
import json,tempfile
from pathlib import Path
from unittest.mock import patch
from pocket_pi.app import App
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
root=Path(__file__).resolve().parents[1];out=root/'docs/demo/reactions';out.mkdir(parents=True,exist_ok=True)
plan={10:('pointer_down',(150,100)),12:('pointer_up',(150,100)),110:('pointer_down',(100,100)),112:('pointer_move',(150,100)),114:('pointer_up',(180,100)),210:('user_text','청소해줘')}
with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.time.monotonic',return_value=0) as clock:
    s=Settings(Path(d)/'settings');s.update(character='speaki')
    a=App(s,{},json.loads((root/'config/personas.json').read_text()),Renderer(root/'assets/private_characters'));frames=[];timeline=[]
    for i in range(300):
        clock.return_value=i*.05
        if i in plan:a.event(*plan[i])
        a.tick();frames.append(a.frame(i*.05))
        if i in (0,25,120,220,295):
            frames[-1].save(out/f'frame-{i:03d}.png');timeline.append({'seconds':i*.05,'emotion':a.state.emotion,'touch_lock':bool(a.clean_until)})
    frames[0].save(out/'preview.gif',save_all=True,append_images=frames[1:],duration=50,loop=0)
    (out/'timeline.json').write_text(json.dumps({'input':'synthetic pointer and user transcript, not microphone recording','events':plan,'snapshots':timeline},ensure_ascii=False,indent=2))
    a.close()
