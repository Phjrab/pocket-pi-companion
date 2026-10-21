from helpers import *
import shutil
from pathlib import Path
src=Path(BASE)/'assembly/exports/derived_kicad';dst=Path(BASE)/'models3d/drawing_derived';dst.mkdir(exist_ok=True)
for n in ['MSP2807_V12_DERIVED_at_J2_gap12.step','ITS1105V_CANDIDATE_DERIVED_at_SW_origin.step','J3_SENSOR_ENVELOPE_DIRECT_ESTIMATED.step','J4_SENSOR_ENVELOPE_DIRECT_ESTIMATED.step','J5_SENSOR_ENVELOPE_DIRECT_ESTIMATED.step','MODEL_COORDINATES.json']:shutil.copy2(src/n,dst/n)
(dst/'README.md').write_text('These are dimension-derived visualization models, not exact vendor CAD or proof of fit. LCD follows official MSP2807 V1.2 nominal drawing at conditional12mm mating gap; switch follows candidate ILOSAM ITS1105V drawing, maker differs from DeviceMart seller. See mechanical_manifest.json and model coordinates. Generated in cloud FreeCAD; no community model reused.\n')
b=p.LoadBoard(BASE+'/pi_companion_hat.kicad_pcb')
for f in b.GetFootprints():
 name='MSP2807_V12_DERIVED_at_J2_gap12.step' if f.GetReference()=='J2' else 'ITS1105V_CANDIDATE_DERIVED_at_SW_origin.step' if f.GetReference().startswith('SW') else f.GetReference()+'_SENSOR_ENVELOPE_DIRECT_ESTIMATED.step' if f.GetReference() in ['J3','J4','J5'] else None
 if not name:continue
 path='${KIPRJMOD}/models3d/drawing_derived/'+name
 if any(m.m_Filename==path for m in f.Models()):continue
 m=p.FP_3DMODEL();m.m_Filename=path;f.Models().push_back(m)
p.SaveBoard(BASE+'/pi_companion_hat.kicad_pcb',b)
print('Attached derived LCD and three conditional side-switch models')
