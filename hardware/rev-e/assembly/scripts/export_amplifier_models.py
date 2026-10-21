import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
from amplifier_geometry import make_amplifier
B=Path(__file__).resolve().parents[1];out=B/'exports/derived_kicad';out.mkdir(parents=True,exist_ok=True)
shapes,meta=make_amplifier();groups={'REV_E_ADAFRUIT3006_OFFICIAL_BOARD_WITH_REFERENCE_TERMINAL.step':[k for k in shapes if k not in ['Amp_SocketBody','Amp_SocketTails','Amp_TerminalPlanningMax']],'REV_E_P1542_CUT7_SOCKET_DRAWING_DERIVED.step':['Amp_SocketBody','Amp_SocketTails']}
r={'origin':'J6 footprint origin at LRC pad7, carrier(40.07,50.89), footprint rotation90deg; localZ0=carrierTop. NOT logicalVIN pin1.','native_kicad_transform':'Apply model defaultoffset/rotation0, then footprint rotation90deg and position.','position_geometry':meta,'source_warnings':['Official2022 Adafruit STEP contains board/components only; terminal is separately simplified from #724/4UCON19963 reference, current supplied terminal identity NOT verified.','Male TSW dimensions are source-drawn nominal; #1542 contact engagement unresolved.','Socket body includes20.32mm manual-cut maximum, not factory7position outline.','Terminal10mm planning keepout is excluded from installed models.','No secondary mechanical retainer or speaker is installed.'],'files':[]}
for fn,names in groups.items():
 s=Part.Compound([shapes[n] for n in names]);s.translate(A.Vector(-40.07,50.89,0));s.rotate(A.Vector(),A.Vector(0,0,1),-90);s.exportStep(str(out/fn));check=Part.read(str(out/fn));assert not check.isNull() and check.isValid() and len(check.Solids)==len(s.Solids) and len(check.Solids)>0, 'Invalid or empty re-imported model: '+fn
 error=abs(sum(q.Volume for q in check.Solids)-sum(q.Volume for q in s.Solids));assert error<.01, 'STEP mass mismatch: '+fn
 r['files'].append({'file':fn,'objects':names,'valid':s.isValid(),'solids':len(s.Solids),'reimport_valid':check.isValid(),'reimport_solids':len(check.Solids),'closed_solid_volume_error_mm3':error,'bytes':(out/fn).stat().st_size,'sha256':hashlib.sha256((out/fn).read_bytes()).hexdigest()})
(out/'REV_E_AMPLIFIER_MODEL_COORDINATES.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
