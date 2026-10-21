#!/usr/bin/env python3
import pcbnew,json,hashlib
from pathlib import Path
B=Path(__file__).resolve().parents[1];p=B.parent/'pi_companion_hat.kicad_pcb';board=pcbnew.LoadBoard(str(p));out=[]
for f in board.GetFootprints():
 item={'ref':f.GetReference(),'value':f.GetValue(),'xy':[pcbnew.ToMM(f.GetPosition().x),pcbnew.ToMM(f.GetPosition().y)],'rotation':f.GetOrientationDegrees(),'bottom':f.GetLayer()==pcbnew.B_Cu,'models':[],'pads':[]}
 for m in f.Models():item['models'].append({'filename':str(m.m_Filename),'offset':[m.m_Offset.x,m.m_Offset.y,m.m_Offset.z],'rotation':[m.m_Rotation.x,m.m_Rotation.y,m.m_Rotation.z]})
 for p1 in f.Pads():item['pads'].append({'number':p1.GetNumber(),'xy':[pcbnew.ToMM(p1.GetPosition().x),pcbnew.ToMM(p1.GetPosition().y)],'drill':[pcbnew.ToMM(p1.GetDrillSize().x),pcbnew.ToMM(p1.GetDrillSize().y)],'size':[pcbnew.ToMM(p1.GetSize().x),pcbnew.ToMM(p1.GetSize().y)]})
 out.append(item)
(B/'reference/carrier_placements.json').write_text(json.dumps({'board_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'footprints':out},indent=2))
print('EXTRACTED',len(out))
