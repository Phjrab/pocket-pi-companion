import sys,json,time
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as App,Part,MeshPart
B=Path(__file__).resolve().parents[1];source=B.parents[1]/'pi_companion_hat/enclosure/reference/rpi-5b_no_graphics.step'
print('READ',source,flush=True);sh=Part.read(str(B/'cache/pi_full.brep')) if (B/'cache/pi_full.brep').exists() else Part.read(str(source));print('READ_DONE',len(sh.Solids),flush=True);sh.exportBrep(str(B/'cache/pi_full.brep'))
groups={'pcb':[],'ports':[],'chips':[],'details':[]};bounds={}
for s in sh.Solids:
 b=s.BoundBox
 if b.XLength>80 and b.YLength>50:group='pcb'
 elif b.XMin>65 or b.YMin<1 or (b.ZMax>3 and b.XLength>10):group='ports'
 elif b.XLength>3 and b.YLength>3:group='chips'
 else:group='details'
 groups[group].append(s)
shells=[]
def walk(s):
 if s.ShapeType=='Solid':return
 if s.ShapeType=='Shell':shells.append(s);return
 for ch in s.childShapes():walk(ch)
walk(sh)
groups['surface_shells']=shells
print('GROUPS',{k:len(v) for k,v in groups.items()},flush=True)
for k,ss in groups.items():
 if not ss:continue
 shape=Part.Compound(ss);shape.exportBrep(str(B/'cache'/('pi_'+k+'.brep')))
 mesh=MeshPart.meshFromShape(Shape=shape,LinearDeflection=.12,AngularDeflection=.25,Relative=False);mesh.write(str(B/'cache'/('pi_'+k+'.stl')))
 bounds[k]={'solids':len(ss),'valid':shape.isValid(),'facets':mesh.CountFacets};print(k,bounds[k],flush=True)
(B/'cache/pi_source_groups.json').write_text(json.dumps(bounds,indent=2));print('PI_CACHE_READY',flush=True)
