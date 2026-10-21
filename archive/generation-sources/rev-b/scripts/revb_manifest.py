from pathlib import Path
import json
base=Path(__file__).resolve().parent.parent
p=base/'mechanical_manifest.json';m=json.loads(p.read_text())
m['revision']='B-Z-STACK-PROTOTYPE'
m['assembly_intent']={'order_bottom_to_top':['Raspberry Pi 5','65x56 carrier','user-owned LCD/touch module'],'alignment':'LCD center directly above carrier center, NOT displaced beside carrier','carrier_center_xy_mm':[32.5,28.0],'lcd_center_xy_mm':[32.5,28.0],'pi_alignment':'Normal HAT mounting-hole alignment; Pi 85mm board center is different from carrier center. Do not force Pi board centers to coincide.'}
m['button_centers']=[]
m['button_geometry']['status']='External switch candidate only; NOT mounted on carrier. Removable insulating support and enclosed/strain-relieved solder joints required; real fit and contact pairs unverified.'
m['button_geometry'].pop('pcb_hole_drill_mm',None)
m['button_geometry']['carrier_button_drills']='No switch mounting footprint in REV B; J10/J11/J12 are standard two-pin cable headers.'
m['remote_button_interfaces']=[{'ref':'J'+str(10+i),'purpose':purpose,'pad1_net':net+'_EXT','pad2_net':'GND','electrical':'Normally-open dry contact only;1k series to10k/100nF GPIO node; no external voltage','max_cable_length_mm_assumed':100,'actuation_direction_carrier_coordinates':None} for i,(purpose,net) in enumerate([('push-to-talk','KEY_PTT'),('back/cancel','KEY_BACK'),('menu/action','KEY_MENU')])]
m['remote_button_case_targets']={'status':'PRELIMINARY case-worker proposal; NOT fixed PCB coordinates or measured panel-switch geometry','case_origin':'Provisional enclosure CAD origin; different from carrier XY origin','case_envelope_mm_assumed':[114,82,62],'pi_origin_case_mm_assumed':[17.5,13,6],'switch_centers_case_mm':[{'purpose':purpose,'xyz_mm':[0,y,42],'actuation_outward_vector':[-1,0,0]} for purpose,y in [('push-to-talk',20),('back/cancel',41),('menu/action',62)]]}
m['status_led']={'carrier_connector_ref':'J13','pin1':'passive LED anode after R5=1k','pin2':'LED cathode/GND','mounting':'External case-mounted LED; no powered LED board; case aperture/retention unverified','shield_from_ambient_sensor':True}
m['lcd'].update(user_selected_variant='2.8-inch with touch, user confirmed2026-10-21',candidate='LCDWIKI MSP2807-family 2.8-inch; actual owned revision unconfirmed',electrical_connector='J2 conditional1x14. J8 is Pi3V3-only enable, J9 LED mode and J14 optional LCD SDO link all OPEN. Entire LCD unplugged until verified.',candidate_outline_landscape_mm=[86,50],tentative_bbox_xy_mm=[-10.5,3,75.5,53],center_xy_mm=[32.5,28],mechanical_status='User approved nominal2.8-inch design size;50x86mm from supplied report. Actual module hole/connector/glass dimensions still require confirmation.',mounting_policy='Adjustable centered rail/clamp draft only; no fixed module holes until labels, dimensions and hole data match.',tentative_lcd_pcb_bottom_above_carrier_top_mm=22)
m['lcd']['candidate_options']=[{'id':'MSP2402-family','nominal_diagonal_inch':2.4,'landscape_outline_mm':[77.18,42.72],'centered_bbox_carrier_xy_mm':[-6.09,6.64,71.09,49.36],'source':'https://www.lcdwiki.com/2.4inch_SPI_Module_ILI9341_SKU:MSP2402','status':'candidate not confirmed owned part'},{'id':'MSP2807-family','nominal_diagonal_inch':2.8,'landscape_outline_mm':[86,50],'centered_bbox_carrier_xy_mm':[-10.5,3,75.5,53],'source':'User-provided display_technical_review.pdf, document version1.0 dated2026-10-21','status':'report candidate not yet confirmed selected size/owned revision'}]
m['lcd']['power_gate']='Pi3V3 only; verify LCD module regulator-bypass jumper and total rail-current budget. No carrier5V LCD connection. Carrier J1 is Pi socket, not LCD module J1 bypass.'
m['lcd']['z_envelope_assumptions']={'carrier_top_z_mm':1.6,'reserved_component_top_above_carrier_mm':14,'cable_bend_allowance_mm':5,'additional_margin_mm':3,'lcd_bottom_z_mm':23.6,'status':'Conservative planning envelope, not measured populated assembly; exact headers/mating plugs/modules/underside LCD tails require fit check.'}
for a in m['reserved_module_areas']:
 a['maximum_module_top_above_carrier_top_mm_assumed']=14
 if 'microphone' in a['name'].lower() or 'ambient' in a['name'].lower():
  a['mounting']='Case-mounted or supported module at verified acoustic/light window OUTSIDE LCD projection, connected by short cable. Drawn carrier rectangle is cable service allowance only, NOT a final optical/acoustic placement.'
  a['dimensions_status']+='; case location and chip/port center unverified'
m['carrier']['mounting_keepout_note']='Surface routed copper uses conservative3.45mm centerline exclusion around HAT holes, covering0.325mm via radius. Inner GND has ordinary NPTH clearance. Insulating hardware recommended; no HAT+ compliance claim.'
m['release_gates']=[x.replace('Identify actual LCD board and every pin; verify VCC jumper/LED transistor logic','Identify actual2.8-inch LCD board/every pin; verify3.3V input/bypass, LED transistor and SDO tri-state') for x in m['release_gates']]
m['release_gates'].append('Validate case-side switch/LED retention, contact pairs, cable strain relief and ESD; switch dimensions do not establish panel-mount fit')
p.write_text(json.dumps(m,indent=2,ensure_ascii=False)+'\n')
print('Wrote REV B manifest')
