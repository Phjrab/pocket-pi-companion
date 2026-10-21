import sys,json
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
B=Path(__file__).resolve().parents[1];D=A.openDocument(str(B/'Companion_REV_E_CaseFree_DRAFT.FCStd'));D.recompute();dest=B/'exports/derived_kicad';dest.mkdir(exist_ok=True);info=[]
F=json.loads((B/'reference/carrier_placements.json').read_text());M=json.loads((B/'reports/build_manifest.json').read_text());CT=sum(M['params'][k] for k in ['PiTop','PiCarrierGap','CarrierThickness'])
for ref in ['J3','J4','J5']:
 f=next(f for f in F['footprints'] if f['ref']==ref);x,y=f['xy'];angle=f['rotation']
 names=['Sensor_'+ref] if ref=='J3' else ['Sensor_'+ref,'SensorCollar_'+ref,'SensorPins_'+ref];ss=[]
 for n in names:
  s=D.getObject(n).Shape.copy();s.translate(A.Vector(-x,y,-CT));s.rotate(A.Vector(),A.Vector(0,0,1),-angle);ss.append(s)
 sh=Part.Compound(ss);filename='REV_E_'+ref+'_SENSOR_ENVELOPE_ESTIMATED.step';sh.exportStep(str(dest/filename));check=Part.read(str(dest/filename));assert not check.isNull() and check.isValid() and len(check.Solids)==len(sh.Solids)>0;bb=sh.BoundBox;info.append({'file':filename,'origin':'footprint '+ref+' pin1 before footprint rotation','footprint_rotation_deg':angle,'local_axes':'Xright,Y=-KiCadY,Zup','source_classification':'ESTIMATED_MODULE_ENVELOPE_NOT_VENDOR_CAD','valid':sh.isValid(),'reimport_valid':check.isValid(),'reimport_solids':len(check.Solids),'bytes':(dest/filename).stat().st_size,'bounds':[bb.XMin,bb.YMin,bb.ZMin,bb.XMax,bb.YMax,bb.ZMax],'excluded':'carrier header/socket and hidden component allowance are not included'})
(dest/'SENSOR_MODEL_COORDINATES.json').write_text(json.dumps(info,indent=2));print(json.dumps(info,indent=2),flush=True)
