import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
B=Path(__file__).resolve().parents[1];d=A.openDocument(str(B/'Companion_REV_E_CaseFree_DRAFT.FCStd'));d.recompute();info=json.loads((B/'exports/derived_kicad/REV_E_AMPLIFIER_MODEL_COORDINATES.json').read_text());res=[]
for it in info['files']:
 expected=Part.Compound([d.getObject(n).Shape for n in it['objects']]);s=Part.read(str(B/'exports/derived_kicad'/it['file']));s.rotate(A.Vector(),A.Vector(0,0,1),90);s.translate(A.Vector(40.07,-50.89,26.6));a=s.BoundBox;b=expected.BoundBox
 bounds_error=max(abs(getattr(a,k)-getattr(b,k)) for k in ['XMin','YMin','ZMin','XMax','YMax','ZMax']);volerr=abs(sum(x.Volume for x in s.Solids)-sum(x.Volume for x in expected.Solids));ok=s.isValid() and len(s.Solids)==len(expected.Solids) and len(s.Solids)>0 and bounds_error<1e-6 and volerr<.01
 res.append({'file':it['file'],'valid':s.isValid(),'solids':len(s.Solids),'native_solids':len(expected.Solids),'bbox_error_mm':bounds_error,'closed_solid_volume_error_mm3':volerr,'pass':ok})
r={'native_fcstd_sha256':hashlib.sha256((B/'Companion_REV_E_CaseFree_DRAFT.FCStd').read_bytes()).hexdigest(),'scope':'Re-import footprint-local STEP, apply current J6 placement/rotation and carrier Z, compare with actual native assembly objects.','models':res,'pass':all(i['pass'] for i in res)}
(B/'reports/local_amplifier_roundtrip.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
