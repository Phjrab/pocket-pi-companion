import pcbnew,json,hashlib
from pathlib import Path
B=Path(__file__).resolve().parents[1];p=B.parent/'pi_companion_hat.kicad_pcb';board=pcbnew.LoadBoard(str(p));old=json.loads((B/'reference/carrier_placements.json').read_text());curr={};diff=[]
for f in board.GetFootprints():
 curr[f.GetReference()]={'xy':[pcbnew.ToMM(f.GetPosition().x),pcbnew.ToMM(f.GetPosition().y)],'rotation':f.GetOrientationDegrees(),'bottom':f.GetLayer()==pcbnew.B_Cu,'pads':sorted([{'number':a.GetNumber(),'xy':[pcbnew.ToMM(a.GetPosition().x),pcbnew.ToMM(a.GetPosition().y)],'drill':[pcbnew.ToMM(a.GetDrillSize().x),pcbnew.ToMM(a.GetDrillSize().y)],'size':[pcbnew.ToMM(a.GetSize().x),pcbnew.ToMM(a.GetSize().y)]} for a in f.Pads()],key=lambda a:(a['number'],a['xy']))}
for f in old['footprints']:
 check={k:f[k] for k in ['xy','rotation','bottom']};check['pads']=sorted(f['pads'],key=lambda a:(a['number'],a['xy']))
 if check!=curr.pop(f['ref'],None):diff.append(f['ref'])
diff+=list(curr)
r={'final_native_pcb_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'mechanical_checkpoint_pcb_sha256':old['board_sha256'],'checkpoint_role':'Source of mechanical positions/pads/drills in this assembly. Not claimed to be the final electrical file hash.','all_footprint_positions_rotations_pad_sizes_and_drills_match':not diff,'different_references':diff,'manifest_sha256':hashlib.sha256((B.parent/'mechanical_manifest.json').read_bytes()).hexdigest(),'note':'Copper, electrical DRC and final model links are separately reviewed in the PCB package. This binding checks mechanical placement equivalence only.'}
(B/'reports/final_source_binding.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
