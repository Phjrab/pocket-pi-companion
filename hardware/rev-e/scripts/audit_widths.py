from helpers import *
import collections,sys
label=sys.argv[1] if len(sys.argv)>1 else 'after';b=p.LoadBoard(BASE+('/source/before_width_adjustment.kicad_pcb' if label=='before' else '/pi_companion_hat.kicad_pcb'));nets={}
for t in b.GetTracks():
 n=t.GetNetname().lstrip('/');d=nets.setdefault(n,dict(segments=0,total_length_mm=0,widths_mm={},widths_by_layer_mm={},vias=[]))
 if isinstance(t,p.PCB_VIA):
  d['vias'].append(dict(x=p.ToMM(t.GetPosition().x),y=p.ToMM(t.GetPosition().y),diameter_mm=p.ToMM(t.GetWidth(p.F_Cu)),drill_mm=p.ToMM(t.GetDrillValue())))
 else:
  w=round(p.ToMM(t.GetWidth()),4);l=p.ToMM(t.GetLength());key=b.GetLayerName(t.GetLayer())+':'+str(w);d['widths_by_layer_mm'][key]=d['widths_by_layer_mm'].get(key,0)+l;d['segments']+=1;d['total_length_mm']+=l;d['widths_mm'][str(w)]=d['widths_mm'].get(str(w),0)+l
for d in nets.values():
 d['total_length_mm']=round(d['total_length_mm'],3);d['widths_mm']={k:round(v,3) for k,v in d['widths_mm'].items()};d['via_count']=len(d['vias'])
r=dict(label=label,nets=nets,ground_planes=[dict(layers=[b.GetLayerName(l) for l in z.GetLayerSet().Seq()],net=z.GetNetname(),area_mm2=z.CalculateFilledArea()/1e12 if hasattr(z,'CalculateFilledArea') else None) for z in b.Zones()],assumed_finished_external_copper_um=35,assumed_finished_internal_copper_um=35,assumed_via_plating_um=25,manufacturer_stackup_verified=False)
json.dump(r,open(BASE+'/reports/trace_width_'+label+'.json','w'),indent=2)
for n in ['+5V','AMP_5V','+3V3','GND']:print(n,nets.get(n))
