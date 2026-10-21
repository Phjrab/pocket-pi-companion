from helpers import *
import csv
D=json.load(open(BASE+'/source/design.json'));C=D['components'];pi=next(c for c in C if c['ref']=='J1');pi_by_net={}
for a in pi['pins']:
 if a['net']:pi_by_net.setdefault(a['net'],[]).append(a['num']+' / '+a['name'])
with open(BASE+'/PINMAP.csv','w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['Reference','Pad','Pin function','Net','Pi physical pin / GPIO','Description'])
 for c in C:
  for a in c['pins']:w.writerow([c['ref'],a['num'],a['name'],a['net'] or 'NC','; '.join(pi_by_net.get(a['net'],[])),c['desc']])
items={
 'J1':('GPIO 2x20 underside socket + height extension','', 'HOLD: domestic stock and25mm board-clearance mating stack unverified'),
 'J2':('1x14 female socket / nominal MSP2807 V1.2 target','https://www.devicemart.co.kr/goods/view?no=3588','HOLD: domestic stock, height and contact depth unverified; LCD is a new-purchase target, not verified owned hardware'),
 'J3':('Low-profile1x8 soldered male header + JK ADXL345 module','https://www.devicemart.co.kr/goods/view?no=38318','Module domestic snapshot812; header stock/pitch/4mm soldered stack and retention unverified'),
 'J4':('Right-angle1x5 female socket + vertical VLT-LCM009 GY302','https://www.devicemart.co.kr/goods/view?no=15960235','Module domestic candidate98; RIGHT-ANGLE SOCKET stock/contact depth/male engagement and retention unverified'),
 'J5':('Right-angle1x6 female socket + vertical VLT-AMP026 SPH0645','https://www.devicemart.co.kr/goods/view?no=15961285','Module domestic candidate98; RIGHT-ANGLE SOCKET stock/contact depth/male engagement and retention unverified'),
 'J6':('Adafruit1542 cut-to7 right-angle female socket for Adafruit3006','https://www.devicemart.co.kr/goods/view?no=15818702','Selected documented cut-strip route; overseas preparation; exact contact insertion and hand-cut ends unverified. Amp module listed separately in EXTERNAL_PARTS.csv'),
 'J8':('1x2 Pi3V3 enable, no shunt','','Header source/stock not independently confirmed; leave OPEN'),
 'J9':('1x3 LED mode selector, no shunt','','Header source/stock not independently confirmed; leave OPEN'),
 'R14':('100k 0805 1%','','HOLD: exact 1% MPN and stock not selected'),
 'F1':('Fuzetec FSMD110-16-1210R','https://www.devicemart.co.kr/goods/view?no=12198255','Domestic catalog candidate700; Vendor land pattern now implemented; verify current derating and actual stock'),
 'C1':('47uF16V SMD6.3x5mm','https://www.devicemart.co.kr/goods/view?no=1245624','Domestic catalog candidate328; exact manufacturer land pattern/polarity must be checked'),
 'Q1':('Diodes DMN2056U-7','https://www.digikey.kr/ko/products/detail/diodes-incorporated/DMN2056U-7/7352909','Exact MPN selected; purchase price and stock pending sourcing verification'),
 'Q2':('Diodes DMN2056U-7','https://www.digikey.kr/ko/products/detail/diodes-incorporated/DMN2056U-7/7352909','Exact MPN selected; purchase price and stock pending sourcing verification'),
 'J10':('1x2 external normally-open PTT button cable','','HOLD: connector domestic stock unverified; external switch KEY-to-GND only'),
 'J11':('1x2 external normally-open BACK button cable','','HOLD: connector domestic stock unverified; external switch KEY-to-GND only'),
 'J12':('1x2 external normally-open MENU button cable','','HOLD: connector domestic stock unverified; external switch KEY-to-GND only'),
 'J13':('1x2 external passive LED cable','','HOLD: connector and LED domestic stock unverified; pin1 anode through R5, pin2 cathode'),
 'D2':('Green LED0805','','HOLD: exact domestic part and stock unselected'),
 'J14':('1x2 optional LCD SDO link, no shunt','','Header stock unverified; leave OPEN until LCD MISO tri-state checked'),
}
with open(BASE+'/BOM.csv','w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['Reference','Quantity','Schematic value','PCB footprint','Candidate part/module','Source URL','Procurement/validation status'])
 for c in C:
  r=c['ref']
  if r.startswith('#'):continue
  if r in items:part,url,status=items[r]
  elif r.startswith('SW'):part,url,status=('ITS-1105V side-actuated candidate','https://www.devicemart.co.kr/goods/view?no=2215','Domestic catalog candidate28786 at check; seller maker differs from available ILOSAM drawing. Exact part/drawing must match before fabrication')
  elif r.startswith('R'):
   ohms=c['value'].split()[0];part=ohms+' 0805 1%';url='';status='HOLD: exact 1% MPN, price and stock unselected. Prior DeviceMart19277/19263 links are J-grade5% and EXCLUDED from this 1% design.'
  elif r.startswith('C'):part,url,status=('100nF16V X7R0805','','HOLD: exact domestic SKU/stock not selected')
  else:part,url,status=(c['value'],'','HOLD: not sourced')
  w.writerow([r,1,c['value'],c['fp'],part,url,status])
print('Wrote BOM.csv and PINMAP.csv')
