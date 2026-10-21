#!/usr/bin/env python3
import sys,json,itertools,hashlib
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
B=Path(__file__).resolve().parents[1];D=A.openDocument(str(B/'Companion_REV_E_CaseFree_DRAFT.FCStd'));D.recompute();M=json.loads((B/'reports/build_manifest.json').read_text());items={i['object']:i for i in M['components']};objects={n:D.getObject(n) for n in items}
r={'native_fcstd_sha256':hashlib.sha256((B/'Companion_REV_E_CaseFree_DRAFT.FCStd').read_bytes()).hexdigest(),'status':'PENDING','scope':'Nominal computational geometry only, not fabrication, contact reliability, physical fit, thermal or electrical approval','parts':[],'unexpected_collisions':[],'expected_interface_overlaps':[],'null_intersections':0,'clearances_mm':{},'model_provenance_counts':{}}
for n,o in objects.items():
 s=o.Shape;r['parts'].append({'object':n,'valid':s.isValid(),'solids':len(s.Solids),'volume_mm3':s.Volume,'closed_solids_volume_mm3':sum(x.Volume for x in s.Solids),'source_classification':o.SourceClassification})
 r['model_provenance_counts'][o.SourceClassification]=r['model_provenance_counts'].get(o.SourceClassification,0)+1
installed=[(n,o) for n,o in objects.items() if o.Role not in ['keepout','cosmetic']]
def has_vol_bbox(a,b):
 aa=a.BoundBox;bb=b.BoundBox
 return min(aa.XMax,bb.XMax)-max(aa.XMin,bb.XMin)>1e-6 and min(aa.YMax,bb.YMax)-max(aa.YMin,bb.YMin)>1e-6 and min(aa.ZMax,bb.ZMax)-max(aa.ZMin,bb.ZMin)>1e-6
def overlap(a,b):
 if not has_vol_bbox(a,b):return 0
 # Official Pi geometry is split into many solids; check only intersecting constituents.
 if len(a.Solids)>100:
  return sum(overlap(sa,b) for sa in a.Solids if has_vol_bbox(sa,b))
 if len(b.Solids)>100:return overlap(b,a)
 try:return a.common(b).Volume
 except ValueError as e:
  if 'NullShapeException' in str(e):r['null_intersections']+=1;return 0
  raise
for (an,a),(bn,b) in itertools.combinations(installed,2):
 if an.startswith('Pi_') and bn.startswith('Pi_'):continue
 if not has_vol_bbox(a.Shape,b.Shape):continue
 # The internal pieces of a single reference component intentionally overlap.
 same_switch=an.startswith('SW') and bn.startswith(an[:3]+'_')
 same_lcd_header={an,bn}<={'LCD_HeaderPins','LCD_HeaderCollar'}
 same_sensor=an.split('_')[-1] in ['J3','J4','J5'] and bn.split('_')[-1]==an.split('_')[-1] and (an.startswith('Sensor') or bn.startswith('Sensor'))
 lcd_mating={an,bn}=={'Package_J2','LCD_HeaderPins'}
 amp_interface=frozenset([an,bn]) in [frozenset(x) for x in [('Amp_SocketBody','Amp_HeaderPins'),('Amp_SocketBody','Amp_SocketTails'),('Amp_HeaderCollar','Amp_HeaderPins'),('Amp_TerminalReference','Amp_TerminalMetal')]]
 v=overlap(a.Shape,b.Shape)
 if v>1e-5:
  rec={'a':an,'b':bn,'volume_mm3':v}
  (r['expected_interface_overlaps'] if same_switch or same_lcd_header or same_sensor or lcd_mating or amp_interface else r['unexpected_collisions']).append(rec)
  print('INTERSECTION',rec,'EXPECTED' if same_switch or same_lcd_header or same_sensor or lcd_mating or amp_interface else 'UNEXPECTED',flush=True)
def dist(an,bn):return objects[an].Shape.distToShape(objects[bn].Shape)[0]
# Distances below are measured from current BREP except explicitly named design allowances.
def compound_names(prefix):return Part.Compound([o.Shape for n,o in objects.items() if n.startswith(prefix)])
port=objects['Pi_ports'].Shape;tailsh=objects['Package_J4'].Shape.common(Part.makeBox(200,200,25,A.Vector(-20,-120,0)))
headshape=compound_names('LCDFasteners')
r['clearances_mm']={
 'pi_reference_top_to_carrier_bottom':25,
 'carrier_top_to_lcd_rear':12,
 'LCD_panel_to_LCD_screw_heads':objects['LCD_Panel'].Shape.distToShape(headshape)[0],
 'LCD_lower_fastener_to_GPIO_socket':headshape.distToShape(objects['Package_J1'].Shape)[0],
 'Pi_upper6p2mm_hardware_to_J2_socket':dist('PiUpperFasteners','Package_J2'),
 'amp_socket_to_Pi_upper6p2mm_hardware':dist('Amp_SocketBody','PiUpperFasteners'),
 'mic_PCB_to_amp_cut_socket':dist('Sensor_J5','Amp_SocketBody'),
 'mic_front_planning_to_amp_cut_socket':dist('SensorMax_J5','Amp_SocketBody'),
 'amp_male_collar_to_carrier':dist('Amp_HeaderCollar','CarrierPCB'),
 'amp_socket_tail_to_official_Pi_ports':dist('Amp_SocketTails','Pi_ports'),
 'amp_official_board_to_LCD_PCB':dist('Amp_PCB','LCD_PCB'),
 'amp_terminal_reference_to_LCD':dist('Amp_TerminalReference','LCD_Panel'),
 'amp_terminal_planning_to_LCD':dist('Amp_TerminalPlanningMax','LCD_Panel'),
 'J4_nominal_tail_tip_above_Pi_top':objects['Package_J4'].Shape.BoundBox.ZMin,
 'J5_nominal_tail_tip_above_Pi_top':objects['Package_J5'].Shape.BoundBox.ZMin,
 'J4_socket_to_official_Pi_port_solids':dist('Package_J4','Pi_ports'),
 'J4_tail_only_to_official_Pi_port_solids':tailsh.distToShape(port)[0],
 'J5_socket_to_official_Pi_port_solids':dist('Package_J5','Pi_ports'),
 'J5_socket_to_official_Pi_HDMI_surfaces':dist('Package_J5','Pi_surface_shells'),
 'J4_tail_to_RJ45_top_envelope_vertical':objects['Package_J4'].Shape.BoundBox.ZMin-13.3,
 'cooler16mm_allocation_to_carrier_bottom':9,
 'cooler_allocation_to_J5_tail_plane':objects['Package_J5'].Shape.BoundBox.ZMin-16,
 'assumed3mm_below_carrier_bottom_tails_to_cooler':6,
 'J3_pin_tip_to_LCD_rear2p2mm_allowance':38.6-2.2-objects['Package_J3'].Shape.BoundBox.ZMax,
 'J3_component_max_to_LCD_rear2p2mm_allowance':38.6-2.2-objects['SensorMax_J3'].Shape.BoundBox.ZMax,
 'LCD_rear2p2mm_component_allowance_to_tallest_top_package':38.6-2.2-max(o.Shape.BoundBox.ZMax for n,o in installed if n.startswith('Package_') and n!='Package_J1'),
 'vertical_sensor_rear_to_carrier_edge_Y':.57,
 'nominal_lcd_pin_engagement_UNVERIFIED':4.88,
 'sensor_pin_full_insertion_UNVERIFIED':5.84}
r['horizontal_sensor_geometry']={'tail_reference_plane':'STEP tail -3.3mm from CARRIER TOP26.6mm, hence Pi+23.3mm. Do not subtract3.3 from carrierBOTTOM25mm.','J4_row_kicadY':48,'underlying_port':'RJ45 Ethernet, nominal official top13.3mm above Pi PCB','carrier_edge_kicadY':60,'module_rear_kicadY':60.57,'module_front_kicadY':62.17,'possible_front_packages_kicadY':63.67,'lower_edges_above_Pi_top':{'mic':26.6-1.73,'light':26.6-.73},'physical_engagement_and_retention_verified':False,'actual_cable_overmold_approach_verified':False}
bb=Part.Compound([o.Shape for _,o in installed]).BoundBox;r['installed_bounds_mm']=[bb.XMin,bb.YMin,bb.ZMin,bb.XMax,bb.YMax,bb.ZMax];r['installed_size_mm']=[bb.XLength,bb.YLength,bb.ZLength]
r['amplifier_geometry']=M.get('amplifier_geometry',{});r['amplifier_limits']={'socket_cut_length_max_mm':20.32,'socket_mouth_offset_tolerance_allowance_mm':.5,'nominal_collar_edge_gap_mm':.75,'remaining_edge_gap_after_socket_offset_allowance_mm':.25,'female_contact_engagement_verified':False,'current_terminal_identity_verified':False,'secondary_retention_designed':False,'speaker_installed':False,'terminal_required_installed':True};r['direct_lcd_geometry']={'pin1_xy_kicad':[5.2,14.59],'pin14_xy_kicad':[5.2,47.61],'socket_face_up':True,'male_face_down':True,'formula':'gap12 = socket8.5 + fullmale8.38 - insertion4.88','verified_physical_fit':False,'case_support_required':False}
r['not_resolved']=['Actual LCD revision/clone identity,3.3V power bypass and signal limits. Keep wholeLCD unplugged until checked.','Actual female socket contact depth/height and12mm spacer tolerance.','GPIO25mm stack extender is UNSOURCED. Generic8.5mm underside socket alone does not connect to Pi.','Active Cooler is user-owned; only drawing-derived footprint plus conservative16mm height envelope is present. No exact cooler CAD/thermal validation.','ITS1105V drawing maker differs from seller maker; exact side-switch part, anchors and actuator dimensions not fabrication-approved.','Horizontal female sockets and straight male sensor headers are nominal, not purchased matched pairs. Vertical modules protrude beyond the carrier; lower edges, front/back packages, optical/acoustic paths and PCB-owned retention need physical verification. Low-profile ADXL solder support and actual pin/component heights remain estimated.','Adafruit3006 amplifier is selected and modeled from official board CAD, but its currently supplied terminal is a separate unverified reference. Adafruit1542 contact engagement, cut length, tolerance, secondary PCB-owned retention and speaker-wire strain relief remain unresolved. Do not apply terminal/cable forces while supported only by the header. Speaker is unselected/not installed.','No case, battery, charger or USB soundcard. External Pi USB-C power only.', 'LCD spacers and all associated head/washer hardware must stay within5.5mm diameter; model uses round female-threaded5.5mm spacers and complete6mm screws with5.4mm diameter,2.4mm high heads; no nuts/washers/studs. Larger ordinary M3 washers are not automatically compatible. Pi upper hardware uses a6.2mm assumed maximum.']
r['status']='NOMINAL_GEOMETRY_PASS_WITH_EXPLICIT_FIT_GATES' if not r['unexpected_collisions'] and all(p['valid'] for p in r['parts']) else 'NOMINAL_GEOMETRY_ISSUES_FOUND'
(B/'reports/validation.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2),flush=True)
