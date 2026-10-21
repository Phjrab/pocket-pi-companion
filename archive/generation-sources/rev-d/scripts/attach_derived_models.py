from helpers import *
from pathlib import Path
import shutil,csv
B=Path(BASE);dst=B/'models3d/drawing_derived';dst.mkdir(exist_ok=True)
for name in ['REV_D_J3_SENSOR_ENVELOPE_ESTIMATED.step','REV_D_J4_SENSOR_ENVELOPE_ESTIMATED.step','REV_D_J5_SENSOR_ENVELOPE_ESTIMATED.step','SENSOR_MODEL_COORDINATES.json']:shutil.copy2(B/'assembly/exports/derived_kicad'/name,dst/name)
(dst/'README.md').write_text('Drawing-derived/estimated visualization only, NOT exact vendor CAD or fit approval. LCD officialMSP2807V1.2 at conditional12mm gap; side switch candidateILOSAM drawing does not yet match seller maker. REV D sensors are estimated low-profile/vertical envelopes; hidden possible component protrusions are not represented as actualICs. Exact sensor pitch, male collar, contact depth, retention and body coordinates remain gates. See mechanical_manifest.json. No community STEP reused.\n')
b=p.LoadBoard(BASE+'/pi_companion_hat.kicad_pcb')
for f in b.GetFootprints():
 ref=f.GetReference();name='MSP2807_V12_DERIVED_at_J2_gap12.step' if ref=='J2' else 'ITS1105V_CANDIDATE_DERIVED_at_SW_origin.step' if ref.startswith('SW') else 'REV_D_'+ref+'_SENSOR_ENVELOPE_ESTIMATED.step' if ref in ['J3','J4','J5'] else None
 if not name:continue
 path='${KIPRJMOD}/models3d/drawing_derived/'+name
 if any(m.m_Filename==path for m in f.Models()):continue
 m=p.FP_3DMODEL();m.m_Filename=path;f.Models().push_back(m)
p.SaveBoard(BASE+'/pi_companion_hat.kicad_pcb',b)
with open(B/'models3d/BOM_MODEL_STATUS.csv','w',newline='') as fo:
 w=csv.writer(fo);w.writerow(['Reference','Model','Provenance','Fit status'])
 for f in b.GetFootprints():
  for m in f.Models():w.writerow([f.GetReference(),m.m_Filename,'Drawing derived / sensor estimate' if 'drawing_derived' in m.m_Filename else 'Official KiCad generic package, not exact manufacturer','Conditional; actual selected parts not fit-verified'])
print('Attached all seven derived models')
