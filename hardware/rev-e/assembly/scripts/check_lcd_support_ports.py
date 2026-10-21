#!/usr/bin/env python3
"""Exact official-Pi-port geometry vs complete dimension-bounded LCD hardware.
No purchased hardware/contact/tolerance fit approval is implied.
"""
import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
B=Path(__file__).resolve().parents[1]
m=json.loads((B/'reference/carrier_mechanical_manifest.json').read_text())
D=A.openDocument(str(B/'Companion_REV_E_CaseFree_DRAFT.FCStd'));D.recompute()
source=B/'reference'
portspec=json.loads((source/'pi5-connector-envelopes.json').read_text())
full=Part.read(str(B/'cache/pi_full.brep'))
ports={}
for c in portspec['connectors']:
 s=full
 for i in c['source_compound_path']:s=s.childShapes()[i]
 s=s.copy();s.translate(A.Vector(0,-56,-1.336));ports[c['name']]=s
 s.exportBrep(str(B/'cache'/('official_port_'+c['name']+'.brep')))
def cyl(r,h,x,y,z):return Part.makeCylinder(r,h,A.Vector(x,-y,z))
def commonvol(a,b):
 aa=a.BoundBox;bb=b.BoundBox
 if min(aa.XMax,bb.XMax)-max(aa.XMin,bb.XMin)<=1e-7 or min(aa.YMax,bb.YMax)-max(aa.YMin,bb.YMin)<=1e-7 or min(aa.ZMax,bb.ZMax)-max(aa.ZMin,bb.ZMin)<=1e-7:return 0.
 try:
  return sum(s.Volume for s in a.common(b).Solids)
 except ValueError as e:
  if 'NullShapeException' in str(e):return 0.
  raise
r={'status':'PENDING','scope':'Exact official Pi reference port BREP versus nominal unselected hardware envelope. Computational geometry, not measured fit or thermal/structural validation.','native_fcstd_sha256':hashlib.sha256((B/'Companion_REV_E_CaseFree_DRAFT.FCStd').read_bytes()).hexdigest(),'pi_source_sha256':portspec['source_sha256'],'coordinate_system':'X=KiCadX,Y=-KiCadY,PiPCBtopZ0','carrier_bottom_Z':25.,'carrier_top_Z':26.6,'lcd_rear_Z':38.6,'hardware_selection':{'topology':'Round female-female insulating12mm spacer. Bottom screw inserted upward through carrier; top screw inserted downward through LCD. No washers,nuts,downward studs.','spacer_outside_diameter_max_mm':5.5,'screw_shaft_diameter_nominal_mm':3.,'screw_shaft_length_nominal_mm':6.,'head_diameter_nominal_mm':5.4,'head_height_nominal_mm':2.4,'conservative_head_diameter_max_mm':5.5,'conservative_head_height_max_mm':3.,'thread_engagement_per_end_mm':4.4,'separation_between_opposing_screw_tips_mm':3.2,'bottom_nominal_head_Z_min_mm':22.6,'bottom_3mm_head_Z_min_mm':22.,'nuts_washers_or_hanging_studs_installed':False,'exact_hardware_selected_or_verified':False,'warning':'5.5mm is actual maximum overall diameter including any hex corners, NOT across-flats. Threads simplified as smooth clearance cylinders; actual torque/thread depth/strength/tolerance unresolved.'},'posts':[],'not_checked':['Exact screw standards, insulating spacer thread strength and tolerances','Physical25mm GPIO board-to-board mating solution; raw pin length does not establish mating gap','Cables/overmolds and tool/assembly insertion approach','Actual production Pi/LCD dimensional tolerances','Arbitrary alternative nuts, washers, studs or bolts outside the stated complete hardware envelope']}
for n,h in enumerate(m['lcd']['mounting_holes'],1):
 x,y=h['xy'];shapes={'spacer':cyl(2.75,12,x,y,26.6).cut(cyl(1.6,12,x,y,26.6)),'bottom_head_nominal':cyl(2.7,2.4,x,y,22.6),'bottom_shank_up':cyl(1.5,6,x,y,25),'top_head_nominal':cyl(2.7,2.4,x,y,40.2),'top_shank_down':cyl(1.5,6,x,y,34.2),'bottom_head_3mm_max_envelope':cyl(2.75,3,x,y,22)}
 shapes['complete_installed_hardware']=Part.Compound([D.getObject('LCDSpacer'+str(n)).Shape,D.getObject('LCDFasteners'+str(n)).Shape])
 p={'number':n,'xy_kicad':h['xy'],'hardware_vs_ports':{},'per_port_projection_limits':{}}
 for hn,sh in shapes.items():
  rs=[]
  for pn,ps in ports.items():
   d,pts,info=sh.distToShape(ps);v=commonvol(sh,ps)
   rs.append({'port':pn,'distance_mm':d,'intersection_volume_mm3':v,'closest_points_xyz':[[list(a),list(b)] for a,b in pts[:1]]})
  p['hardware_vs_ports'][hn]={'nearest':min(rs,key=lambda a:a['distance_mm']),'all_ports':rs}
 for pn,ps in ports.items():
  try:inter=ps.common(cyl(2.75,60,x,y,-10))
  except ValueError:continue
  if inter.isNull() or not inter.Vertexes:continue
  top=inter.BoundBox.ZMax
  p['per_port_projection_limits'][pn]={'official_port_highest_Z_within_max5p5mm_hardware_footprint':top,'carrier_bottom_to_port_surface_mm':25-top,'max_downward_hardware_projection_for1mm_nominal_margin':25-top-1,'note':'1mm margin is a design-screen criterion, not a physical tolerance approval.'}
 r['posts'].append(p)
# Explicit illustration of why arbitrary through-bolts cannot inherit the clearance claim.
x,y=m['lcd']['mounting_holes'][0]['xy'];hazard=cyl(1.5,10,x,y,15)
r['excluded_alternative_sensitivity']={'description':'Hypothetical10mm downward protruding M3 stud from carrier underside. NOT installed or authorized hardware.','intersection_with_USB2_mm3':commonvol(hazard,ports['USB2_dual_type_A']),'distance_to_USB2_mm':hazard.distToShape(ports['USB2_dual_type_A'])[0]}
r['minimum_nominal_hardware_to_any_official_port_mm']=min(p['hardware_vs_ports']['complete_installed_hardware']['nearest']['distance_mm'] for p in r['posts'])
r['minimum_3mm_max_head_to_any_official_port_mm']=min(p['hardware_vs_ports']['bottom_head_3mm_max_envelope']['nearest']['distance_mm'] for p in r['posts'])
r['unexpected_intersection_count']=sum(a['intersection_volume_mm3']>1e-5 for p in r['posts'] for hn,v in p['hardware_vs_ports'].items() for a in v['all_ports'])
r['status']='BOUNDED_NOMINAL_HARDWARE_CLEAR_WITH_UNSELECTED_PART_GATES' if r['unexpected_intersection_count']==0 else 'HARDWARE_INTERFERENCE_FOUND'
(B/'reports/lcd_support_ports.json').write_text(json.dumps(r,indent=2))
print(json.dumps({'status':r['status'],'minimum_nominal':r['minimum_nominal_hardware_to_any_official_port_mm'],'minimum_3mm_head':r['minimum_3mm_max_head_to_any_official_port_mm'],'posts':[{'post':p['number'],'xy':p['xy_kicad'],'nearest':p['hardware_vs_ports']['complete_installed_hardware']['nearest'],'3mm_head':p['hardware_vs_ports']['bottom_head_3mm_max_envelope']['nearest'],'limits':p['per_port_projection_limits']} for p in r['posts']],'excluded_stud':r['excluded_alternative_sensitivity']},indent=2),flush=True)
