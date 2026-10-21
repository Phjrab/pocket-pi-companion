from helpers import *
import copy
ROOT=uid('sheet'); TITLE='Pi Companion REV E - Adafruit3006'
components=json.load(open(BASE+'/source/revd_baseline.json'))['components']
cs={c['ref']:c for c in components}
def upd(ref,**kw):cs[ref].update(kw)
upd('J1',x=8.37,y=4.77,desc='Underside Pi GPIO socket. Pi origin0,0. Required25mm Pi-top to carrier-bottom clear gap needs verified direct plug extension and spacers; no external5V input.')
upd('J2',x=5.2,y=14.59,desc='TOP upward female socket. OfficialV1.2 front-up portrait rotated90CW plus3.2,6.1. Pin1 at5.2,14.59 and14 at5.2,47.61. Actual female depth and purchased module must match.12mm gap is conditional.')
upd('J3',value='JK ADXL345 low-profile solder header - CONDITIONAL',fp='Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical',x=15,y=27,angle=0,desc='Component face up, header left; GND first at top. Low-profile soldered header, module underside nominal4mm above carrier. Actual pitch, board edge, chip height and solder/lead trim require measurement. Not a tall socket; addr0x53.')
upd('J4',value='VLT GY302 vertical edge socket - CONDITIONAL',fp='Connector_PinSocket_2.54mm:PinSocket_1x05_P2.54mm_Horizontal',x=67,y=48,angle=90,desc='Carrier right-angle female opens+Y; vertical module optical face outward+Y. From that face with header bottom, left to right ADDR SDA SCL GND VCC. Socket mouthY58.03/axisZ1.27; estimated PCB rearY60.57. Exact domestic socket, male engagement and retention unverified.')
upd('J5',value='VLT SPH0645 vertical edge socket - CONDITIONAL',fp='Connector_PinSocket_2.54mm:PinSocket_1x06_P2.54mm_Horizontal',x=21.0,y=48,angle=90,desc='Carrier right-angle female opens+Y; vertical microphone acoustic LABEL face outward+Y, straight male pins face inward. Header bottom, left to right SEL LRCL DOUT BCLK GND3V. Mechanical engagement/retention unverified.')
upd('J6',value='Adafruit3006 direct vertical amp',fp='Companion:Adafruit1542_Cut7_Reversed_3006',x=40.07,y=50.89,angle=90,desc='Selected Adafruit3006 officialmono CAD. Component face outward+Y. Physical left to right LRC BCLK DIN GAIN SD GND VIN; logical1VIN at right.1542 cut7 socket nominal9.86mm mouth,1.25mm axis. Keep pre-soldered speaker terminal. GAIN open9dB; fail-safe clamp intended LEFT. Actual mating/terminal revision and retention conditional.')
for i,y in enumerate([21,32.5,44],1):
 upd('SW'+str(i),x=90,y=y,angle=180,desc='Direct PCB side switch. Actuator faceX90.75, press-X. Signal rowX87.6 and anchorsX85.1. Candidate ILOSAM drawing vs seller maker mismatch blocks fabrication; verify bracket isolation.')
upd('F1',fp='Companion:FSMD1210_Fuzetec_Recommended',desc='FSMD110-16-1210R. Vendor recommended1.00x2.80 pads at3.00mm centers.1.1A hold only23C; derates0.77A at60C. Actual load/ambient and domestic stock need revalidation.')
positions={'F1':(20,11,0),'C1':(48,18,0),'C2':(55,18,90),'R1':(51,40,90),'R2':(56,40,90),'R3':(61,37,90),'R4':(26,21,0),'R5':(74,3.5,0),'D2':(69,3.5,0),'R6':(68,20,0),'R7':(68,31.5,0),'R8':(68,41,0),'C3':(73,20,0),'C4':(73,31.5,0),'C5':(73,41,0),'R11':(79,23,0),'R12':(79,34.5,0),'R13':(79,43,0),'J8':(24,15,90),'J9':(34,15,90),'J14':(43,10,90),'R9':(31,21,0),'R10':(36,21,0),'R14':(26,25,0)}
for c in components:
 if c['ref'] in positions:c['x'],c['y'],c['angle']=positions[c['ref']]
# REV E fail-safe hardware mute. GPIO never drives SD or the amplifier supply.
components=[c for c in components if c['ref']!='D1']
upd('R1',value='100R 1% gate series',pins=[dict(num='1',name='1',net='AMP_ENABLE',type='passive'),dict(num='2',name='2',net='AMP_EN_GATE',type='passive')],desc='GPIO22 series gate resistor; together with1k gate pulldown gives about3mA GPIO load.')
upd('R2',value='1k 1% enable gate pulldown',pins=[dict(num='1',name='1',net='AMP_EN_GATE',type='passive'),dict(num='2',name='2',net='GND',type='passive')],desc='Strong gate pulldown suppresses weak boot pulls. Output GPIO high intentionally enables audio.')
upd('R3',value='100k 1% SD bias',sx=240.03,sy=165.1,desc='Weak SD-to-GND bias; do not retain old10k because it would compromise LEFT selection at low amplifier supply.')
def add(ref,value,fp,pins,x,y,sx,sy,angle=0,desc=''):
 c=dict(ref=ref,value=value,fp=fp,pins=[dict(num=str(i),name=n,net=net,type=t) for i,n,net,t in pins],x=x,y=y,sx=sx,sy=sy,angle=angle,desc=desc,uuid=uid(ref));components.append(c);cs[ref]=c
add('Q1','DMN2056U-7 SD clamp','Package_TO_SOT_SMD:SOT-23',[(1,'G','AMP_MUTE_GATE','input'),(2,'S','GND','passive'),(3,'D','AMP_SD','passive')],56,33,172.72,142.24,desc='Default-on NMOS SD clamp, gate powered only from fused AMP5V throughR15. G1 S2 D3. NoGPIO-to-SD DC path.')
add('Q2','DMN2056U-7 enable inverter','Package_TO_SOT_SMD:SOT-23',[(1,'G','AMP_EN_GATE','input'),(2,'S','GND','passive'),(3,'D','AMP_MUTE_GATE','passive')],51,33,213.36,142.24,desc='GPIO22 high turnsQ2on, dischargesQ1gate and releases mute. G1 S2 D3. Gatepulldown1k; activeGPIOhigh overrides mute by design.')
add('R15','1k 1% default clamp gate','Resistor_SMD:R_0805_2012Metric',[(1,'1','AMP_5V','passive'),(2,'2','AMP_MUTE_GATE','passive')],57,27,111.76,165.1,90,desc='Default-onQ1 gate bias fromamp rail, notPi3V3; enabled draw up to5.56mA.')
add('R16','10k 1% LEFT select','Resistor_SMD:R_0805_2012Metric',[(1,'1','AMP_5V','passive'),(2,'2','AMP_SD','passive')],51,27,142.24,165.1,90,desc='AMP5V-derivedSD pullup explicitly selectsLEFT; dominates leakage ofQ1 and originalmodule1M network. NotGPIO-powered.')
# Schematic helper: custom symbols retain honest module-level abstraction; no IC interior is implied.
def layout(c):
 if c['ref'].startswith('Q'):return [(c['pins'][0],-7.62,0,0),(c['pins'][1],7.62,-5.08,180),(c['pins'][2],7.62,5.08,180)]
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
 if c['ref'].startswith('Q'):
  start=out.index('(rectangle ');end=out.index(' (symbol ',start)
  def qln(points):return '(polyline (pts '+' '.join('(xy %s %s)'%v for v in points)+') (stroke (width 0.254) (type default)) (fill (type none)))'
  art=qln([(-2.54,0),(-1.27,0)])+qln([(-1.27,-2.54),(-1.27,2.54)])+qln([(0,-2.54),(0,2.54)])+qln([(0,2.54),(2.54,2.54),(2.54,5.08)])+qln([(0,-2.54),(2.54,-2.54),(2.54,-5.08)])+qln([(0,-1.27),(1.27,-.635),(1.27,-1.905),(0,-1.27)])
  out=out[:start]+art+')'+out[end:]
 if c['ref'][0] in 'RCFD' or c['ref'].startswith('SW'):
  out=out.replace('(pin_names (offset 0.508))','(pin_names (hide yes)) (pin_numbers (hide yes))',1)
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
notes=[(25.4,15.24,'REV E ADAFRUIT3006 COMPACT DIRECT PCB MOUNT - LCD + SIDE SWITCHES + SENSOR SOCKETS. CONDITIONAL FIT / STOCK. NOT FAB READY.'),(25.4,20.32,'Power only through Pi USB-C. No battery charger or external 5V input. GPIO0/1 reserved; no added I2C pullups.'),(25.4,247.65,'Amp mute: two DMN2056U NMOS, AMP5V-derived default clamp. GPIO22 HIGH releases mute and selects LEFT; GAIN open9dB.'),(25.4,252.73,'Shared I2S clocks require validated Linux full-duplex machine driver. SPH0645 timing and echo cancellation NOT bench tested.'),(25.4,257.81,'Speaker connects to J6 module terminal VO+/VO-, NEVER GND. LCD SD slot unused. Touch SPI conditional on actual module. J8/J9 OPEN; keep entire unknown LCD UNPLUGGED to avoid GPIO back-power.'),(25.4,262.89,'Pi -> carrier -> directly plugged LCD. Side switches solder to carrier; light and mic stand vertically at lower edge. No case or harness required for controls.'),(25.4,267.97,'Hardware ERC/DRC checks verify connectivity/geometry only, not function, timing, power, thermal, EMI or physical assembly.')]
notes += [(25.4,35.56,'1. PI 5 GPIO / USB-C POWER'),(114.3,27.94,'2. LCD INTERFACE - PROVISIONAL'),(205.74,27.94,'3. TILT MODULE - PROVISIONAL'),(307.34,27.94,'4. LIGHT MODULE - PROVISIONAL'),(114.3,88.9,'5. I2S MICROPHONE'),(205.74,88.9,'6. ADAFRUIT3006 I2S AMP - DIRECT VERTICAL'),(307.34,88.9,'7. LCD CONFIGURATION - OPEN BY DEFAULT'),(25.4,127,'8. PROTECTED AMP SUPPLY / DEFAULT MUTE'),(25.4,185.42,'9. DIRECT SIDE-ACTUATED PTT / CANCEL / MENU')];texts=[f'(text {q(t)} (at {x} {y} 0) (effects (font (size 1.27 1.27)) (justify left)) (uuid {q(uid("note"+str(i)))}))' for i,(x,y,t) in enumerate(notes)]
sch=f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{ROOT}") (paper "A3") (title_block (title {q(TITLE)}) (date "2026-10-21") (rev "E-PROTOTYPE") (company "Cloud VM engineering prototype")) (lib_symbols '+ '\n'.join(libs)+')\n'+'\n'.join(connections+texts+instances)+')\n'
open(BASE+'/pi_companion_hat.kicad_sch','w').write(sch)
# Full local symbol library for editability/parity checks, in addition to embedded symbols.
libtxt='(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor")\n'+'\n'.join(x.replace('"Companion:','"',1) for x in libs)+')'
open(BASE+'/Companion.kicad_sym','w').write(libtxt)
open(BASE+'/sym-lib-table','w').write('(sym_lib_table (lib (name "Companion") (type "KiCad") (uri "${KIPRJMOD}/Companion.kicad_sym") (options "") (descr "Rev E Adafruit3006 direct module carrier symbols")))')
json.dump(dict(components=components,sheet_uuid=ROOT),open(BASE+'/source/design.json','w'),indent=2)
print('Wrote schematic',len(components),'components')
