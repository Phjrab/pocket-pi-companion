"""320x240 screen-cleaning preview, source frame durations preserved."""
from pathlib import Path
import json,tempfile
from unittest.mock import patch
from pocket_pi.app import App
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
root=Path(__file__).resolve().parents[1];assets=root/'assets/private_characters';out=root/'docs/demo/cleaning';out.mkdir(parents=True,exist_ok=True)
durations=json.loads((assets/'speaki/CLEANING_SOURCE_CREDITS.json').read_text())['durations_ms']
with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.time.monotonic',return_value=0) as clock:
    settings=Settings(Path(d)/'settings');settings.update(character='speaki')
    app=App(settings,{}, {},Renderer(assets));app.event('clean');frames=[];ms=0
    for duration in durations:
        clock.return_value=ms/1000;frames.append(app.frame((ms+.1)/1000));ms+=duration
    frames[30].save(out/'preview.png')
    frames[0].save(out/'preview.gif',save_all=True,append_images=frames[1:],duration=durations,loop=0)
    app.close()
