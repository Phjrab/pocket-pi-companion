from pathlib import Path
import json
B=Path(__file__).resolve().parents[1]
m=json.load(open(B.with_name('pi_companion_hat_rev_d')/'mechanical_manifest.json'))
d=json.load(open(B/'source/design.json'))
m['revision']='E-PROTOTYPE-ADAFRUIT3006-COMPACT-DIRECT'
m['lcd']['purchase_reference']='User-supplied https://ko.aliexpress.com/item/1005006623369442.html ; select2.8inch TOUCH option. Current seller option/revision not directly verified.'
m['lcd']['purchase_url']='https://ko.aliexpress.com/item/1005006623369442.html'
for v in m['sensor_modules']:
 if v['ref']=='J5':
  v['bbox_xy']=[19.0,60.57,37.0,63.67];v['pin1_xy']=[21.0,48]
m['amplifier']={
 'ref':'J6','model':'Adafruit3006 MAX98357A mono breakout, selected by user',
 'state':'SELECTED; source-CAD based direct vertical integration; powered/fit validation HOLD',
 'purchase_url':'https://www.devicemart.co.kr/goods/view?no=15895948',
 'purchase_status':'User-supplied link; seller identity/price/stock unverified after503. No purchase.',
 'official_cad':'reference/adafruit3006/Adafruit MAX98357 Breakout.brd',
 'module_orientation':'component face outward+Y; sourceEagleX maps carrier+X, sourceEagleY maps carrier+Z; straight male pins inward-Y',
 'source_pcb_mm':[17.78,19.05,1.57],
 'source_to_carrier':'X=38.8+EagleX, Z=EagleY-1.29; officialSTEPPCB rearY63.29, front64.86',
 'pcb_bbox_xyz':[38.8,63.29,-1.29,56.58,64.86,17.76],
 'component_body_ymax_from_official_STEP':65.8601,
 'terminal':'PRE-SOLDERED terminal required. Official2022moduleSTEP omits it; separately model reference4UCON19963/Adafruit724 and10mm-height planning envelope. Exact currentterminal unverified.',
 'terminal_nominal_ymax':73.36,'terminal_planning_ymax':74.86,
 'terminal_access':'screwdriver toward-Y from outward+Y; speaker wire entry upward+Z, outside LCD projection; wire-bend envelope not included',
 'mounting_holes_source':[[2.54,16.51],[15.24,16.51]],
 'mounting_holes_carrier_xz':[[41.34,15.22],[54.04,15.22]],'mounting_hole_drill':2.5,
 'pins_left_to_right':['LRC','BCLK','DIN','GAIN','SD','GND','VIN'],
 'carrier_pad1_VIN':[55.31,50.89],'carrier_pad7_LRC':[40.07,50.89],
 'socket':{'part':'Adafruit1542/4UCON18166 cut7','pad_row_y':50.89,'mouth_y_nominal':60.75,'padrow_to_mouth_nominal':9.86,'derived_mouth_tolerance_mm':0.50,'contact_axis_z_inferred':1.25,'body_z':[0,2.5],'tail_z_min_nominal':-3.2,'tail_tolerance':0.2,'cut_body_bbox_xy':[37.53,52.25,57.85,60.75],'required_cut_length_max':20.32,'male_collar_assumed':2.54,'contact_engagement_verified':False,'hardware_head_x_clearance_nominal':0.55},
 'retention':'Direct header mating only; no invented module mounts. PCB-owned secondary retainer and speaker-wire strain relief not yet designed. Do not tighten terminal or apply cable forces while supported only by header.',
 'electrical':'TwoDMN2056U clamp/release stages. GPIO22HIGH enablesLEFT, GAINopen9dB. NointentionalDCGPIO-to-SD/AMP5Vpath. BootactiveHIGH, powertransients, temperature andrealhardware remain tests.'}
m['component_placements']=[dict(ref=c['ref'],xy=[c['x'],c['y']],rotation_deg=c['angle'],footprint=c['fp']) for c in d['components'] if c['fp']]
m['component_envelope_estimate']['with_buttons_sensors_amp_xy']=[0,0,90.75,74.86]
m['component_envelope_estimate']['status']='Carrier90x60 unchanged. Added verticalamp terminal planning envelope extends toY74.86. Excludes speaker wires, screwdriver access, retainers, actualPiport overhang and tolerances.'
m['assembly_release_gates']=[g for g in m['assembly_release_gates'] if not('amp' in g.lower() and ('unselected' in g.lower() or 'stock' in g.lower()))]
m['assembly_release_gates'] += ['Adafruit3006 seller link identity and actual receivedrevision versus officialCAD', 'Pre-soldered terminal exactidentity/body/wire-entry geometry and operatingaccess', 'Adafruit1542 cut7 maximum20.32mm endenvelope, actualinsertiondepth and0.55mm hardwaremargin', 'PCB-owned amp retainer and speakerwire strain relief before handheld use', 'DMN2056U powersequencing/SD-VDD waveform, bootGPIO22/pinmux and temperature qualification']
json.dump(m,open(B/'mechanical_manifest.json','w'),indent=2)
print('Wrote REV E integration manifest')
