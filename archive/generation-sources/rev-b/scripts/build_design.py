from helpers import *
import copy
ROOT=uid('sheet'); TITLE='Pi Companion Carrier Rev B - Z-STACK PROTOTYPE'
# Whole-assembly position convention: top-left of carrier; x right, y down, all mm.
components=[]
def comp(ref,value,fp,pins,x,y,sx,sy,angle=0,desc=''):
 c=dict(ref=ref,value=value,fp=fp,pins=pins,x=x,y=y,sx=sx,sy=sy,angle=angle,desc=desc,uuid=uid(ref));components.append(c);return c
def pins(names,nets,types=None):return [dict(num=str(i+1),name=n,net=net,type=(types or ['passive']*len(names))[i]) for i,(n,net) in enumerate(zip(names,nets))]
pi_names=['3V3','5V','GPIO2_SDA1','5V','GPIO3_SCL1','GND','GPIO4','GPIO14_TXD','GND','GPIO15_RXD','GPIO17','GPIO18_PCM_CLK','GPIO27','GND','GPIO22','GPIO23','3V3','GPIO24','GPIO10_MOSI','GND','GPIO9_MISO','GPIO25','GPIO11_SCLK','GPIO8_CE0','GND','GPIO7_CE1','ID_SD_GPIO0','ID_SC_GPIO1','GPIO5','GND','GPIO6','GPIO12','GPIO13','GND','GPIO19_PCM_FS','GPIO16','GPIO26','GPIO20_PCM_DIN','GND','GPIO21_PCM_DOUT']
pi_nets=['+3V3','+5V','I2C_SDA','+5V','I2C_SCL','GND','ACCEL_INT',None,'GND',None,'TOUCH_OUT','I2S_BCLK',None,'GND','AMP_ENABLE','LCD_BL','+3V3','LCD_RESET','SPI_MOSI','GND',None,'LCD_DC','SPI_SCLK','LCD_CS','GND',None,None,None,'KEY_PTT','GND','KEY_BACK',None,None,'GND','I2S_LRCLK','KEY_MENU','STATUS_GPIO','I2S_MIC','GND','I2S_SPK']
pi_types=['bidirectional']*40
for i in [0,1,5]:pi_types[i]='power_out'
for i in [3,8,13,16,19,24,29,33,38]:pi_types[i]='passive'
comp('J1','Raspberry Pi 5 underside GPIO','Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical',pins(pi_names,pi_nets,pi_types),8.37,4.77,50.8,76.2,-90,'BOTTOM socket; do not mirror numbering; 16 mm board spacing minimum')
comp('J2','DFRobot DFR0664 LCD cable','Connector_PinHeader_2.54mm:PinHeader_1x10_P2.54mm_Vertical',pins(['SDCS','BLK','DC','RES','CS','MISO','MOSI','SCLK','GND','VCC'],['LCD_SD_CS','LCD_BL','LCD_DC','LCD_RESET','LCD_CS',None,'SPI_MOSI','SPI_SCLK','GND','+3V3']),60.0,12.5,137.16,50.8,0,'P1 numbers match vendor; short 1:1 cable, not direct-mate mechanical connector')
comp('J3','Adafruit 2809 LIS3DH QT only','Companion:LIS3DH_QT_Socket',pins(['VCC_IN','3Vo_OUT','GND','SCL','SDA','INT1','CS','SDO','ADC1','ADC2','ADC3','INT2'],['+3V3','ACCEL_3VO','GND','I2C_SCL','I2C_SDA','ACCEL_INT','ACCEL_3VO','GND',None,None,None,None],['power_in','power_out','power_in','input','bidirectional','output','input','input','input','input','input','output']),28,9,228.6,50.8,0,'Exact current STEMMA QT board footprint; address 0x18; accelerometer/static tilt, no gyro')
comp('J4','Adafruit 4162 VEML7700 QT only','Companion:VEML7700_QT_Socket',pins(['VCC_IN','3Vo_OUT','GND','SCL','SDA'],['+3V3',None,'GND','I2C_SCL','I2C_SDA'],['power_in','power_out','power_in','input','bidirectional']),57.9,53.28,330.2,50.8,180,'Exact current STEMMA QT board footprint; address 0x10; leave sensor optically exposed')
comp('J5','Adafruit 3421 SPH0645 microphone','Companion:SPH0645_Socket',pins(['VDD','GND','BCLK','DATA','WS','SELECT'],['+3V3','GND','I2S_BCLK','I2S_MIC','I2S_LRCLK','GND'],['power_in','power_in','input','output','input','input']),7,32,137.16,109.22,0,'SELECT low: left channel. Acoustic port faces carrier cavity; verify duct/echo/noise')
comp('J6','Adafruit 3006 MAX98357A amplifier','Companion:MAX98357_Socket',pins(['VIN','GND','SD_MODE','GAIN','DIN','BCLK','LRC'],['AMP_5V','GND','AMP_SD',None,'I2S_SPK','I2S_BCLK','I2S_LRCLK'],['power_in','power_in','input','input','input','input','input']),7,10,228.6,109.22,0,'Speaker to module VO+/VO- ONLY; both outputs driven. Leave GAIN open: 9 dB')
comp('J7','Optional 3V3 touch module cable','Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical',pins(['3V3','OUT_TO_PI17','GND'],['+3V3','TOUCH_OUT','GND']),51,15,330.2,109.22,0,'Optional; no touch sensor populated on this carrier. Verify external module pinout')
R='Resistor_SMD:R_0805_2012Metric';C='Capacitor_SMD:C_0805_2012Metric'
def passive(ref,val,fp,a,b,x,y,sx,sy,angle=0):return comp(ref,val,fp,pins(['1','2'],[a,b]),x,y,sx,sy,angle)
passive('F1','PTC 1A hold 6V min 1812','Fuse:Fuse_1812_4532Metric','+5V','AMP_5V',20,7.5,50.8,142.24)
passive('C1','47uF 10V X5R 1206','Capacitor_SMD:C_1206_3216Metric','AMP_5V','GND',26.5,11,81.28,142.24,90)
passive('C2','100nF 16V X7R',C,'AMP_5V','GND',26.5,15,111.76,142.24,90)
passive('R1','1k',R,'AMP_ENABLE','AMP_DIODE_A',26.5,23.5,50.8,165.1,90)
passive('R2','1k',R,'AMP_ENABLE','GND',26.5,19,81.28,165.1,90)
passive('D1','BAT43W-7-F Schottky','Diode_SMD:D_SOD-123','AMP_SD','AMP_DIODE_A',26.5,28,111.76,165.1,90)
components[-1]['pins'][0]['name']='K';components[-1]['pins'][1]['name']='A'
passive('R3','10k',R,'AMP_SD','GND',26.5,32.5,142.24,165.1,90)
passive('R4','10k SD disabled',R,'+3V3','LCD_SD_CS',56,10,172.72,165.1)
passive('R5','1k LED',R,'STATUS_GPIO','LED_A',50,24.5,203.2,165.1)
passive('D2','Green LED 0805','LED_SMD:LED_0805_2012Metric','GND','LED_A',54,24.5,233.68,165.1)
components[-1]['pins'][0]['name']='K';components[-1]['pins'][1]['name']='A'
for i,(n,x) in enumerate([('KEY_PTT',12.0),('KEY_BACK',23.0),('KEY_MENU',52.0)]):
 # SW 6mm Omron body origin is pad1 top-left; button center supplied separately.
 comp('SW'+str(i+1),['PTT / TALK','BACK / CANCEL','MENU / ACTION'][i],'Button_Switch_THT:SW_PUSH_6mm',pins(['1','2'],[n,'GND']),x-3.25,(46.5 if i<2 else 28.25),50.8+i*91.44,210.82,0,'Omron B3F-1000 compatible; active low; 10k/100nF debounce plus software')
 passive('R'+str(6+i),'10k key pullup',R,'+3V3',n,(x if i<2 else 55),(54.5 if i<2 else 17.5),81.28+i*91.44,198.12)
 passive('C'+str(3+i),'100nF debounce',C,n,'GND',(x+4 if i<2 else 55),(54.5 if i<2 else 21.5),81.28+i*91.44,220.98)
# Power flag is a declaration that the fused supply is externally energized by Pi power, not a physical part.
comp('#FLG01','PWR_FLAG','',pins(['AMP_5V_PRESENT'],['AMP_5V'],['power_out']),0,0,330.2,170.18,desc='ERC source annotation after passive fuse')
# Latest user constraints: domestic-stock candidate sensor interfaces; owned LCD exact model pending.
# This is a routed CARRIER DRAFT, not a validated direct-module or fabrication-ready assembly.
by={c['ref']:c for c in components}
def revise(ref,**kw):by[ref].update(kw)
HEADER='Connector_PinHeader_2.54mm:PinHeader_1x%02d_P2.54mm_Vertical'
revise('J2',value='Owned 2.4in LCD - CONDITIONAL 14-pin',fp=HEADER%14,pins=pins(['VCC_SELECT','GND','CS','RESET','DC','SDI_MOSI','SCK','LED_SELECT','SDO_MISO','T_CLK','T_CS','T_DIN','T_DO','T_IRQ'],['LCD_VCC','GND','LCD_CS','LCD_RESET','LCD_DC','SPI_MOSI','SPI_SCLK','LCD_LED','SPI_MISO','SPI_SCLK','TOUCH_CS','SPI_MOSI','SPI_MISO','TOUCH_IRQ']),x=60,y=10,angle=0,desc='Conditional LCDWIKI MSP2402-family mapping from photo candidate ONLY. Verify owned board labels before connecting. Not a 7-pin pinout.')
revise('J3',value='ADXL345 cable / DeviceMart 38318',fp=HEADER%8,pins=pins(['GND','VCC_3V3','CS_HIGH','INT1','INT2','SDO_LOW','SDA','SCL'],['GND','+3V3','+3V3','ACCEL_INT',None,'GND','I2C_SDA','I2C_SCL']),x=27.5,y=12,angle=0,desc='Verified seller signal labels, but module header pitch/holes NOT verified. Cable to top-mounted module; 0x53 expected with SDO low.')
revise('J4',value='BH1750 GY302 cable / 15960235',fp=HEADER%5,pins=pins(['3V3','GND','SCL','SDA','ADDR_LOW'],['+3V3','GND','I2C_SCL','I2C_SDA','GND']),x=35,y=39,angle=0,desc='Carrier-defined cable order, not a direct-mate claim. Module outline seller 13.9 x 18.5mm; holes and optical center unverified. Expected I2C 0x23.')
revise('J5',value='SPH0645 cable / DeviceMart 15961285',fp=HEADER%6,pins=pins(['SELECT_LOW','LRCL','DOUT','BCLK','GND','3V3'],['GND','I2S_LRCLK','I2S_MIC','I2S_BCLK','GND','+3V3']),x=8,y=40,angle=90,desc='Seller photo acoustic-port view left-to-right labels; cable, NOT a guessed Adafruit clone footprint. SELECT low left channel.')
revise('J6',value='I2S amp header - PROCUREMENT HOLD',fp=HEADER%7,x=8,y=26.5,angle=90,desc='Reference MAX98357 module pin order; no domestic-stock amp confirmed. DO NOT POPULATE until exact supply/SD/pinout verified. Speaker BTL outputs stay on module.')
components.remove(by['J7'])
for a in by['J1']['pins']:
 if a['num']=='11':a['net']='TOUCH_IRQ'
 if a['num']=='21':a['net']='SPI_MISO'
 if a['num']=='26':a['net']='TOUCH_CS'
revise('F1',value='FSMD110-16-1210R 1.1A hold',fp='Fuse:Fuse_1210_3225Metric')
revise('C1',value='47uF 16V 6.3x5mm polarized',fp='Capacitor_SMD:CP_Elec_6.3x5.4',x=13,y=12,angle=0)
revise('D1',value='SS14 SMA Schottky',fp='Diode_SMD:D_SMA',x=22,y=20,angle=90)
revise('C2',x=19,y=12)
revise('R1',x=24,y=14)
revise('R2',x=24,y=10)
revise('R3',x=24,y=32.5)
revise('R5',x=32,y=31)
revise('D2',x=32,y=34)
revise('R8',x=51.5,y=23)
revise('C5',x=47.5,y=23)
revise('R4',value='1k BL logic series',pins=pins(['1','2'],['LCD_BL','LCD_BL_LOGIC']),x=48,y=17.5)
for i in range(1,4):by['SW'+str(i)]['value']=['PTT / ITS-1105','BACK / ITS-1105','MENU / ITS-1105'][i-1]
comp('J8','LCD power SELECT - NO SHUNT',HEADER%3,pins(['3V3','LCD_VCC','5V'],['+3V3','LCD_VCC','+5V']),55,10,330.2,109.22,desc='Open by default. Select power only after module input requirement and 3.3V GPIO compatibility verified.')
comp('J9','LED mode SELECT - NO SHUNT',HEADER%3,pins(['3V3_FIXED','LCD_LED','BL_LOGIC_ONLY'],['+3V3','LCD_LED','LCD_BL_LOGIC']),55,19.5,330.2,139.7,desc='Open by default. Logic position is NOT a power backlight driver. Verify LED input circuit/current first; add external driver if needed.')

passive('R9','10k LCD CS pullup',R,'+3V3','LCD_CS',44,10,274.32,165.1)
passive('R10','10k TOUCH CS pullup',R,'+3V3','TOUCH_CS',44,13,304.8,165.1)
# REV B: true Z-stack, case-side controls, standby-safe conditional LCD power.
by={c['ref']:c for c in components}
for i,(net,x,y) in enumerate([('KEY_PTT',8.75,47),('KEY_BACK',20,47),('KEY_MENU',51,29)]):
 old=by['SW'+str(i+1)];ref='J'+str(10+i)
 old.update(ref=ref,uuid=uid(ref),value=['PTT side-button cable','BACK side-button cable','MENU side-button cable'][i],fp=HEADER%2,pins=pins(['KEY_EXT','GND'],[net+'_EXT','GND']),x=x,y=y,angle=90,desc='External normally-open momentary switch between KEY and GND only. No voltage input. Series 1k + 10k/100nF input filter; cable under100mm, twisted KEY/GND, verify ESD.')
 passive('R'+str(11+i),'1k external key series',R,net,net+'_EXT',[12,23,51][i],[50.5,50.5,33.5][i],50.8+i*91.44,234.95)
by['D2'].update(ref='J13',uuid=uid('J13'),value='Case passive status LED cable',fp=HEADER%2,pins=pins(['LED_ANODE','LED_CATHODE_GND'],['LED_A','GND']),x=30,y=34,angle=90,sx=254,sy=142.24,desc='External passive LED only: pin1 anode after R5=1k, pin2 cathode/GND. No powered LED module. Enclosure optical path must not illuminate ambient sensor.')
by['J8'].update(value='LCD 3V3 ENABLE - OPEN',fp=HEADER%2,pins=pins(['PI_3V3','LCD_VCC'],['+3V3','LCD_VCC']),desc='OPEN by default. NO 5V LCD option in Rev B. Connect only after confirming module 3.3V input/bypass configuration and current budget. Entire unknown LCD remains unplugged.')
by['J2']['value']='Owned 2.8in touch LCD - CONDITIONAL'
by['J2']['desc']='Conditional MSP2402/MSP2807-family mapping only; 2.8-inch selected; actual revision pending. Verify every label, 3.3V input/bypass and LED circuit. Not a7-pin interface.'
by['J2']['pins'][8]['net']='LCD_SDO_OPTION'
comp('J14','LCD SDO link - OPEN',HEADER%2,pins(['LCD_SDO','SPI_MISO'],['LCD_SDO_OPTION','SPI_MISO']),48,40,330.2,200.66,desc='OPEN by default: write-only LCD bring-up. Touch T_DO remains on MISO. Close only after confirming actual LCD SDO tri-state when CS high.')
by['J1']['desc']='BOTTOM socket; numbering checked against Pi HAT template.20mm Pi-top to carrier-bottom allowance; actual mating assembly unverified.'

passive('R14','100k BL weak bias',R,'LCD_BL_LOGIC','GND',40,29,370.84,165.1)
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
notes=[(25.4,15.24,'REV B Z-STACK - SIDE BUTTON CABLES; LCD 3V3 ONLY. DOMESTIC BOM / LCD ID PENDING. NOT FAB READY.'),(25.4,20.32,'Power only through Pi USB-C. No battery charger or external 5V input. GPIO0/1 reserved; no added I2C pullups.'),(25.4,247.65,'Amp mute: 1k GPIO pulldown + blocking diode + 10k SD pulldown. High GPIO22 enables LEFT channel; default mute.'),(25.4,252.73,'Shared I2S clocks require validated Linux full-duplex machine driver. SPH0645 timing and echo cancellation NOT bench tested.'),(25.4,257.81,'Speaker connects to J6 module terminal VO+/VO-, NEVER GND. LCD SD slot unused. Touch SPI conditional on actual module. J8/J9 OPEN; keep entire unknown LCD UNPLUGGED to avoid GPIO back-power.'),(25.4,262.89,'Pi -> carrier -> centered LCD is a Z-stack. Buttons/LED use case-side cables. Sensors need verified light/acoustic openings.'),(25.4,267.97,'Hardware ERC/DRC checks verify connectivity/geometry only, not function, timing, power, thermal, EMI or physical assembly.')]
notes += [(25.4,35.56,'1. PI 5 GPIO / USB-C POWER'),(114.3,27.94,'2. LCD INTERFACE - PROVISIONAL'),(205.74,27.94,'3. TILT MODULE - PROVISIONAL'),(307.34,27.94,'4. LIGHT MODULE - PROVISIONAL'),(114.3,88.9,'5. I2S MICROPHONE'),(205.74,88.9,'6. I2S AMPLIFIER - PROCUREMENT HOLD'),(307.34,88.9,'7. LCD CONFIGURATION - OPEN BY DEFAULT'),(25.4,127,'8. PROTECTED AMP SUPPLY / DEFAULT MUTE'),(25.4,185.42,'9. CASE-SIDE PTT / CANCEL / MENU CABLES')];texts=[f'(text {q(t)} (at {x} {y} 0) (effects (font (size 1.27 1.27)) (justify left)) (uuid {q(uid("note"+str(i)))}))' for i,(x,y,t) in enumerate(notes)]
sch=f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{ROOT}") (paper "A3") (title_block (title {q(TITLE)}) (date "2026-10-21") (rev "B-PROTOTYPE") (company "Cloud VM engineering prototype")) (lib_symbols '+ '\n'.join(libs)+')\n'+'\n'.join(connections+texts+instances)+')\n'
open(BASE+'/pi_companion_hat.kicad_sch','w').write(sch)
# Full local symbol library for editability/parity checks, in addition to embedded symbols.
libtxt='(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor")\n'+'\n'.join(x.replace('"Companion:','"',1) for x in libs)+')'
open(BASE+'/Companion.kicad_sym','w').write(libtxt)
open(BASE+'/sym-lib-table','w').write('(sym_lib_table (lib (name "Companion") (type "KiCad") (uri "${KIPRJMOD}/Companion.kicad_sym") (options "") (descr "Rev B module carrier symbols")))')
json.dump(dict(components=components,sheet_uuid=ROOT),open(BASE+'/source/design.json','w'),indent=2)
print('Wrote schematic',len(components),'components')
