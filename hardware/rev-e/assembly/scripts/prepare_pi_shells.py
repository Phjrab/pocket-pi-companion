import sys,json
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
B=Path(__file__).resolve().parents[1];sh=Part.read(str(B/'cache/pi_full.brep'));shells=[]
def walk(s):
 if s.ShapeType=='Solid':return
 if s.ShapeType=='Shell':shells.append(s);return
 for child in s.childShapes():walk(child)
walk(sh)
print('Standalone official STEP shells',len(shells),flush=True)
if shells:Part.Compound(shells).exportBrep(str(B/'cache/pi_surface_shells.brep'))
