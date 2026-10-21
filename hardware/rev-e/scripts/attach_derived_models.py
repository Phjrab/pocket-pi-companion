from helpers import *
from pathlib import Path
import shutil,csv,hashlib
B=Path(BASE);dst=B/'models3d/drawing_derived';dst.mkdir(exist_ok=True)
files=['REV_D_J3_SENSOR_ENVELOPE_ESTIMATED.step','REV_D_J4_SENSOR_ENVELOPE_ESTIMATED.step','REV_D_J5_SENSOR_ENVELOPE_ESTIMATED.step','SENSOR_MODEL_COORDINATES.json','REV_E_ADAFRUIT3006_OFFICIAL_BOARD_WITH_REFERENCE_TERMINAL.step','REV_E_P1542_CUT7_SOCKET_DRAWING_DERIVED.step','REV_E_AMPLIFIER_MODEL_COORDINATES.json']
for name in files:shutil.copy2(B/'assembly/exports/derived_kicad'/name,dst/name)
(dst/'README.md').write_text('REV E: LCD and candidate side switch are drawing-derived;3sensor models are estimated envelopes, not exactvendorCAD. Amp model combines officialAdafruit3006 PCB/components STEP with separately identified terminal and male-header references; official2022STEP did NOT include current pre-soldered terminal. Cut7female is drawn fromAdafruit1542/4UCON18166 with conservative20.32mm hand-cut envelope. Exactterminalidentity, cutends, insertion, retention and fit remain gates. See REV_E_AMPLIFIER_MODEL_COORDINATES.json and mechanical_manifest.json. No unlicensed communitySTEP reused.\n')
b=p.LoadBoard(BASE+'/pi_companion_hat.kicad_pcb')
for f in b.GetFootprints():
 ref=f.GetReference();names=['MSP2807_V12_DERIVED_at_J2_gap12.step'] if ref=='J2' else ['ITS1105V_CANDIDATE_DERIVED_at_SW_origin.step'] if ref.startswith('SW') else ['REV_D_'+ref+'_SENSOR_ENVELOPE_ESTIMATED.step'] if ref in ['J3','J4','J5'] else ['REV_E_ADAFRUIT3006_OFFICIAL_BOARD_WITH_REFERENCE_TERMINAL.step','REV_E_P1542_CUT7_SOCKET_DRAWING_DERIVED.step'] if ref=='J6' else []
 for name in names:
  path='${KIPRJMOD}/models3d/drawing_derived/'+name
  if any(m.m_Filename==path for m in f.Models()):continue
  m=p.FP_3DMODEL();m.m_Filename=path;f.Models().push_back(m)
p.SaveBoard(BASE+'/pi_companion_hat.kicad_pcb',b)
with open(B/'models3d/BOM_MODEL_STATUS.csv','w',newline='') as fo:
 w=csv.writer(fo);w.writerow(['Reference','Model','Provenance','Fit status'])
 for f in b.GetFootprints():
  for m in f.Models():w.writerow([f.GetReference(),m.m_Filename,'OfficialPCB + distinct reference terminal/header' if 'ADAFRUIT3006' in m.m_Filename else 'Drawing-derived / estimated' if 'drawing_derived' in m.m_Filename else 'Official KiCad nominal package','Conditional; no purchasedpart fit approval'])
manifest={'revision':'E','models':[],'note':'Portable local models. Actualmodelprovenance inBOM_MODEL_STATUS.csv andampcoordinates; exactpurchase/terminal/connectorengagement notverified.'}
for f in b.GetFootprints():
 for m in f.Models():
  path=B/m.m_Filename.replace('${KIPRJMOD}/','');assert path.exists(),path
  manifest['models'].append(dict(ref=f.GetReference(),path=m.m_Filename,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
json.dump(manifest,open(B/'models3d/MODEL_MANIFEST.json','w'),indent=2)
print('Attached/validated',len(manifest['models']),'model instances')
