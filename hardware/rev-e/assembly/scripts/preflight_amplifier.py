import sys,json
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
from amplifier_geometry import make_amplifier
B=Path(__file__).resolve().parents[1]
d=A.openDocument(str(B.parents[1]/'pi_companion_hat_rev_d/assembly/Companion_REV_D_CaseFree_DRAFT.FCStd'));d.recompute();CT=26.6
r={'scope':'Placement preflight against unchanged REV D mechanical geometry, not final REV E routing/fit approval','options':[]}
for row in [48.17,50.44]:
 parts,meta=make_amplifier(row_y=row)
 for s in parts.values():s.translate(A.Vector(0,0,CT))
 tests={}
 for name in ['Amp_PCB','Amp_HeaderCollar','Amp_HeaderPins','Amp_SocketBody','Amp_SocketTails','Amp_TerminalReference','Amp_TerminalMetal','Amp_TerminalPlanningMax']:
  for other in ['CarrierPCB','PiUpperFasteners','LCD_PCB','LCD_Panel','Pi_ports','CoolerReserve']:
   a=parts[name];b=d.getObject(other).Shape
   try:v=sum(s.Volume for s in a.common(b).Solids)
   except ValueError:v=0
   tests[name+' vs '+other]={'distance_mm':a.distToShape(b)[0],'intersection_mm3':v}
 r['options'].append({'geometry':meta,'tests':tests,'valid':all(s.isValid() for s in parts.values())})
(B/'reports/amplifier_preflight.json').write_text(json.dumps(r,indent=2))
for a in r['options']:
 print(a['geometry']);print({k:v for k,v in a['tests'].items() if v['intersection_mm3']>1e-6 or ('SocketBody vs PiUpper' in k) or ('HeaderCollar vs Carrier' in k)},flush=True)
