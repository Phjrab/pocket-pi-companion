import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
B=Path(__file__).resolve().parents[1];m=json.loads((B/'reports/build_manifest.json').read_text());v=json.loads((B/'reports/validation.json').read_text());names={i['object'] for i in m['components'] if i['role'] not in ['keepout','cosmetic']};expected=sum(p['closed_solids_volume_mm3'] for p in v['parts'] if p['object'] in names);expectedsolids=sum(p['solids'] for p in v['parts'] if p['object'] in names)
s=Part.read(str(B/'exports/Companion_REV_E_CaseFree_DRAFT.step'));b=s.BoundBox;solid_volume=sum(x.Volume for x in s.Solids)
r={'native_fcstd_sha256':hashlib.sha256((B/'Companion_REV_E_CaseFree_DRAFT.FCStd').read_bytes()).hexdigest(),'step_valid':s.isValid(),'step_solids':len(s.Solids),'native_expected_solids':expectedsolids,'step_closed_solids_volume_mm3':solid_volume,'native_sum_volume_mm3':expected,'volume_error_mm3':abs(solid_volume-expected),'volume_scope':'Closed solids only; open official HDMI surface shells have no physical solid volume and are excluded from mass comparison.','bounds':[b.XMin,b.YMin,b.ZMin,b.XMax,b.YMax,b.ZMax]};r['pass']=r['step_valid'] and r['step_solids']==expectedsolids and r['volume_error_mm3']<.1
(B/'reports/step_roundtrip.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2),flush=True)
