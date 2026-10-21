from helpers import *
import copy
ROOT=uid('sheet'); TITLE='Pi Companion Carrier Rev C - DIRECT MOUNT PROTOTYPE'
components=json.load(open(BASE+'/source/revb_baseline.json'))['components']
def pins(names,nets,types=None):return [dict(num=str(i+1),name=n,net=net,type=(types or ['passive']*len(names))[i]) for i,(n,net) in enumerate(zip(names,nets))]
cs={c['ref']:c for c in components}
def upd(ref,**kw):cs[ref].update(kw)
upd('J1',x=25.37,y=9.77,desc='Underside Pi GPIO socket. Pi HAT origin translated17,5. Required20mm clear gap needs verified direct plug extension and spacers; no external5V input.')
upd('J2',value='MSP2807 V1.2 direct LCD socket - CONDITIONAL',fp='Connector_PinSocket_2.54mm:PinSocket_1x14_P2.54mm_Vertical',x=9,y=23.49,angle=0,desc='TOP upward female socket. OfficialV1.2 front-up portrait rotated90CW plus7,15. Pin1 at9,23.49 and14 at9,56.51. Actual female depth and purchased module must match.12mm gap is conditional.')
upd('J3',value='JK ADXL345 direct socket - CONDITIONAL',fp='Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical',x=35,y=68,angle=0,desc='Component side up; header left, pin1GND at top. DeviceMart38318 photo verifies order, not pitch or mechanical dimensions. 2.54mm socket fit requires measurement; addr0x53.')
upd('J4',value='VLT GY302 direct socket - CONDITIONAL',fp='Connector_PinSocket_2.54mm:PinSocket_1x05_P2.54mm_Vertical',pins=pins(['ADDR','SDA','SCL','GND','VCC'],['GND','I2C_SDA','I2C_SCL','GND','+3V3']),x=58.87,y=84.5,angle=90,desc='Component/light-sensor side UP, mounting holes top, header bottom: LEFT to RIGHT ADDR SDA SCL GND VCC. Reversed from RevB cable convention. Photo order verified; pitch/hole coordinates unverified.')
upd('J5',value='VLT SPH0645 direct socket - CONDITIONAL',fp='Connector_PinSocket_2.54mm:PinSocket_1x06_P2.54mm_Vertical',x=13,y=84,angle=90,desc='Acoustic/label face UP, holes top/header bottom: SEL LRCL DOUT BCLK GND3V left to right. DeviceMart15961285 photo order verified, pitch/holes unverified. SELECT low left channel.')
upd('J6',value='I2S AMP direct socket - UNFITTED HOLD',fp='Connector_PinSocket_2.54mm:PinSocket_1x07_P2.54mm_Vertical',x=80,y=68,angle=0,desc='Reserved referenceMAX98357-style interface, NO domestic approved amplifier. DO NOT populate without exact pinout/module/stock review. Speaker attaches only to amp differential output.')
# Real side-actuated switches solder directly to carrier. Footprint is conditional ILOSAM drawing, seller maker differs.
for i,y in enumerate([25,40,55]):
 old=cs['J'+str(10+i)];ref='SW'+str(i+1)
 old.update(ref=ref,uuid=uid(ref),value=['PTT / TALK','BACK / CANCEL','MENU / ACTION'][i]+' ITS1105V CANDIDATE',fp='Companion:ITS1105V_Side_Candidate',x=0,y=y,angle=0,desc='True side-actuated switch, face atX=-0.75, press+X. 2signalPTH and2unconnected anchorPTH. Manufacturer drawing ILOSAM vs seller Yeongseong mismatch blocks fabrication; verify bracket isolation.')
 for p in old['pins']:p['name']='CONTACT_'+p['num']
old=cs['J13'];old.update(ref='D2',uuid=uid('D2'),value='Green LED0805 - stock pending',desc='Real carrier-mounted status LED. Cathode pad1GND, anode pad2LED_A viaR5. Exact domestic LED stock pending.',fp='LED_SMD:LED_0805_2012Metric',pins=pins(['K','A'],['GND','LED_A']),x=96,y=33,angle=0)
# Placement: low parts under raised LCD; exposed modules below LCD footprint. All mm in carrier top view.
positions={'F1':(31,14,0),'C1':(87,53,0),'C2':(85,46,90),'R1':(75,66,90),'R2':(75,61,90),'D1':(74,72,90),'R3':(75,78,90),'R4':(26,32,0),'R5':(92,33,0),'R6':(17,28,0),'R7':(17,43,0),'R8':(30,56,0),'C3':(21,28,0),'C4':(21,43,0),'C5':(34,56,0),'R11':(17,32,0),'R12':(17,47,0),'R13':(30,60,0),'J8':(20,20,90),'J9':(22,24,90),'J14':(22,51,90),'R9':(32,20,0),'R10':(32,24,0),'R14':(32,32,0)}
for c in components:
 if c['ref'] in positions:c['x'],c['y'],c['angle']=positions[c['ref']]
 if c['ref'] in ['R11','R12','R13']:c['value']='1k key series'
# Schematic helper: custom symbols retain honest module-level abstraction; no IC interior is implied.
def layout(c):
 if c['ref'][0] in 'RCFD' or c['ref'].startswith('SW'):
  return [(c['pins'][0],-7.62,0,0),(c['pins'][1],7.62,0,180)]
 if c['ref']=='J1':
  return [(pin,(-20.32 if i%2==0 else 20.32),24.13-(i//2)*2.54,(0 if i%2==0 else 180)) for i,pin in enumerate(c['pins'])]
 n=len(c['pins']);return [(pin,-15.24,(n-1)*1.27-i*2.54,0) for i,pin in enumerate(c['pins'])]
def libsymbol(c):
 name=c['ref'].replace('#','')+'_symbol';ls=layout(c);n=len(c['pins']);h=(24.13+2.54) if c['ref']=='J1' else max(n*1.27+1.27,5.08);w=15.24 if c['ref']=='J1' else 10.16
 parts=[f'(symbol {q("Companion:"+name)} (pin_names (offset 0.508)) (exclude_from_sim no) (in_bom {"no" if c["ref"].startswith("#") else "yes"}) (on_board {"no" if c["ref"].startswith("#") else "yes"}) (property "Reference" {q(c["ref"])} (at 0 {h+2.54} 0) (effects (font (size 1.27 1.27)))) (property "Value" {q(c["value"])} (at 0 {-h-2.54} 0) (effects (font (size 1 1)))) (property "Footprint" {q(c["fp"])} (at 0 0 0) (effects (font (size 1 1)) (hide yes))) (symbol {q(name+"_0_1")} (rectangle (start {-w} {h}) (end {w} {-h}) (stroke (width 0.254) (type default)) (fill (type background)))) (symbol {q(name+"_1_1")}']
 for pin,x,y,a in ls:parts.append(f'(pin {pin["type"]} line (at {x} {y} {a}) (length 5.08) (name {q(pin["name"])} (effects (font (size 1 1)))) (number {q(pin["num"])} (effects (font (size 1 1)))))')
 parts.append('))')
 out='\n'.join(parts)
 if c['ref'][0] in 'RCFD' or c['ref'].startswith('SW'):
  start=out.index('(rectangle ');end=out.index(' (symbol ',start)
  def ln(points):
   return '(polyline (pts '+' '.join('(xy %s %s)'%v for v in points)+') (stroke (width 0.254) (type default)) (fill (type none)))'
  if c['ref'][0]=='C':
   art=ln([(-2.54,0),(-.635,0)])+ln([(.635,0),(2.54,0)])+ln([(-.635,-2.54),(-.635,2.54)])+ln([(.635,-2.54),(.635,2.54)])
  elif c['ref'][0]=='D':
   art=ln([(-2.54,0),(-1.27,0)])+ln([(1.27,0),(2.54,0)])+ln([(-1.27,-1.905),(-1.27,1.905)])+ln([(-1.27,0),(1.27,-1.905),(1.27,1.905),(-1.27,0)])
   if c['ref']=='D2':art+=ln([(0,-2.54),(-1.27,-3.81),(-.635,-3.81)])+ln([(1.27,-2.54),(0,-3.81),(.635,-3.81)])
   else:art+=ln([(-1.905,1.905),(-1.27,1.905)])+ln([(-1.27,-1.905),(-.635,-1.905)])
  elif c['ref'].startswith('SW'):
   art=ln([(-2.54,0),(2.54,1.905)])
  else:
   art='(rectangle (start -2.54 1.016) (end 2.54 -1.016) (stroke (width 0.254) (type default)) (fill (type none)))'
  out=out[:start]+art+')'+out[end:]
 return out,name,h
libs=[];instances=[];connections=[]
for c in components:
 lib,name,h=libsymbol(c);libs.append(lib);x,y=c['sx'],c['sy'];on='no' if c['ref'].startswith('#') else 'yes'
 inst=f'(symbol (lib_id {q("Companion:"+name)}) (at {x} {y} 0) (unit 1) (exclude_from_sim no) (in_bom {on}) (on_board {on}) (dnp no) (uuid {q(c["uuid"])}) (property "Reference" {q(c["ref"])} (at {x} {y-h-3.81} 0) (effects (font (size 1.27 1.27)))) (property "Value" {q(c["value"])} (at {x} {y+h+3.81} 0) (effects (font (size 1 1)))) (property "Footprint" {q(c["fp"])} (at {x} {y} 0) (effects (font (size 1 1)) (hide yes))) (property "Datasheet" "" (at {x} {y} 0) (effects (font (size 1 1)) (hide yes))) (property "Description" {q(c["desc"])} (at {x} {y} 0) (effects (font (size 1 1)) (hide yes)))'
 for pin,px,py,a in layout(c):
  inst+=f' (pin {q(pin["num"])} (uuid {q(uid(c["ref"]+"-pin"+pin["num"]))}))'
  ax,ay=round(x+px,4),round(y-py,4)
  if pin['net'] is None:connections.append(f'(no_connect (at {ax} {ay}) (uuid {q(uid(c["ref"]+pin["num"]+"nc"))}))')
  else:
   wl=5.08 if c['ref'][0] in 'RCFD' else 7.62;bx=ax+(-wl if a==0 else wl);connections.append(f'(wire (pts (xy {ax} {ay}) (xy {bx} {ay})) (stroke (width 0) (type default)) (uuid {q(uid(c["ref"]+pin["num"]+"wire"))}))')
   connections.append(f'(label {q(pin["net"])} (at {bx} {ay} 0) (effects (font (size 1 1)) (justify {"left" if a==0 else "right"} bottom)) (uuid {q(uid(c["ref"]+pin["num"]+"label"))}))')
 inst+=f' (instances (project "pi_companion_hat" (path "/{ROOT}" (reference {q(c["ref"])}) (unit 1)))))';instances.append(inst)
notes=[(25.4,15.24,'REV C DIRECT PCB MOUNT - LCD + SIDE SWITCHES + SENSOR SOCKETS. CONDITIONAL FIT / STOCK. NOT FAB READY.'),(25.4,20.32,'Power only through Pi USB-C. No battery charger or external 5V input. GPIO0/1 reserved; no added I2C pullups.'),(25.4,247.65,'Amp mute: 1k GPIO pulldown + blocking diode + 10k SD pulldown. High GPIO22 enables LEFT channel; default mute.'),(25.4,252.73,'Shared I2S clocks require validated Linux full-duplex machine driver. SPH0645 timing and echo cancellation NOT bench tested.'),(25.4,257.81,'Speaker connects to J6 module terminal VO+/VO-, NEVER GND. LCD SD slot unused. Touch SPI conditional on actual module. J8/J9 OPEN; keep entire unknown LCD UNPLUGGED to avoid GPIO back-power.'),(25.4,262.89,'Pi -> carrier -> directly plugged LCD. Side switches solder to carrier; sensors face up outside LCD. No case or harness required for controls.'),(25.4,267.97,'Hardware ERC/DRC checks verify connectivity/geometry only, not function, timing, power, thermal, EMI or physical assembly.')]
notes += [(25.4,35.56,'1. PI 5 GPIO / USB-C POWER'),(114.3,27.94,'2. LCD INTERFACE - PROVISIONAL'),(205.74,27.94,'3. TILT MODULE - PROVISIONAL'),(307.34,27.94,'4. LIGHT MODULE - PROVISIONAL'),(114.3,88.9,'5. I2S MICROPHONE'),(205.74,88.9,'6. I2S AMPLIFIER - PROCUREMENT HOLD'),(307.34,88.9,'7. LCD CONFIGURATION - OPEN BY DEFAULT'),(25.4,127,'8. PROTECTED AMP SUPPLY / DEFAULT MUTE'),(25.4,185.42,'9. DIRECT SIDE-ACTUATED PTT / CANCEL / MENU')];texts=[f'(text {q(t)} (at {x} {y} 0) (effects (font (size 1.27 1.27)) (justify left)) (uuid {q(uid("note"+str(i)))}))' for i,(x,y,t) in enumerate(notes)]
sch=f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{ROOT}") (paper "A3") (title_block (title {q(TITLE)}) (date "2026-10-21") (rev "C-PROTOTYPE") (company "Cloud VM engineering prototype")) (lib_symbols '+ '\n'.join(libs)+')\n'+'\n'.join(connections+texts+instances)+')\n'
open(BASE+'/pi_companion_hat.kicad_sch','w').write(sch)
# Full local symbol library for editability/parity checks, in addition to embedded symbols.
libtxt='(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor")\n'+'\n'.join(x.replace('"Companion:','"',1) for x in libs)+')'
open(BASE+'/Companion.kicad_sym','w').write(libtxt)
open(BASE+'/sym-lib-table','w').write('(sym_lib_table (lib (name "Companion") (type "KiCad") (uri "${KIPRJMOD}/Companion.kicad_sym") (options "") (descr "Rev C direct module carrier symbols")))')
json.dump(dict(components=components,sheet_uuid=ROOT),open(BASE+'/source/design.json','w'),indent=2)
print('Wrote schematic',len(components),'components')
