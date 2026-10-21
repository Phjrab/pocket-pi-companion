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
 'J1':('GPIO 2x20 underside socket + height extension','', 'HOLD: domestic stock and20mm mating stack unverified'),
 'J2':('Owned2.8-inch touch LCD, actual revision pending','https://ko.aliexpress.com/item/1005006623369442.html','OWNED: exact pinout/PCB revision unverified; carrierheader1x14 conditional'),
 'J3':('JK ADXL345 module','https://www.devicemart.co.kr/goods/view?no=38318','Domestic catalog candidate:812 at check; exact mounting unverified'),
 'J4':('VLT-LCM009 GY302','https://www.devicemart.co.kr/goods/view?no=15960235','Domestic catalog candidate:98 at check;13.9x18.5 seller outline; exact mounting unverified'),
 'J5':('VLT-AMP026 SPH0645','https://www.devicemart.co.kr/goods/view?no=15961285','Domestic catalog candidate:98 at check; exact mounting unverified'),
 'J6':('MAX98357 reference interface only','','HOLD: no acceptable domestic-stock amplifier; do not populate unknown module'),
 'J8':('1x2 Pi3V3 enable, no shunt','','Header source/stock not independently confirmed; leave OPEN'),
 'J9':('1x3 LED mode selector, no shunt','','Header source/stock not independently confirmed; leave OPEN'),
 'R14':('100k0805','','HOLD: exact domestic SKU/stock not selected'),
 'F1':('Fuzetec FSMD110-16-1210R','https://www.devicemart.co.kr/goods/view?no=12198255','Domestic catalog candidate700; verify manufacturer land pattern/current derating'),
 'C1':('47uF16V SMD6.3x5mm','https://www.devicemart.co.kr/goods/view?no=1245624','Domestic catalog candidate328; exact manufacturer land pattern/polarity must be checked'),
 'D1':('SS14 SMA DO-214AC','https://www.devicemart.co.kr/goods/view?no=11911','Domestic catalog listing; quantity unverified; NOT SOD123'),
 'J10':('1x2 external normally-open PTT button cable','','HOLD: connector domestic stock unverified; external switch KEY-to-GND only'),
 'J11':('1x2 external normally-open BACK button cable','','HOLD: connector domestic stock unverified; external switch KEY-to-GND only'),
 'J12':('1x2 external normally-open MENU button cable','','HOLD: connector domestic stock unverified; external switch KEY-to-GND only'),
 'J13':('1x2 external passive LED cable','','HOLD: connector and LED domestic stock unverified; pin1 anode through R5, pin2 cathode'),
 'J14':('1x2 optional LCD SDO link, no shunt','','Header stock unverified; leave OPEN until LCD MISO tri-state checked'),
}
with open(BASE+'/BOM.csv','w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['Reference','Quantity','Schematic value','PCB footprint','Candidate part/module','Source URL','Procurement/validation status'])
 for c in C:
  r=c['ref']
  if r.startswith('#'):continue
  if r in items:part,url,status=items[r]
  elif r.startswith('SW'):part,url,status=('ITS-1105-4.3mm','https://www.devicemart.co.kr/goods/view?no=2213','Domestic normal listing; stock count sentinel not reliable;6.5x4.5 pattern verified')
  elif r.startswith('R'):
   ohms='10k' if c['value'].startswith('10k') else '1k';part=ohms+'0805';url='https://www.devicemart.co.kr/goods/view?no='+('19263' if ohms=='10k' else '19277');status='Domestic catalog listing; physical stock quantity unverified'
  elif r.startswith('C'):part,url,status=('100nF16V X7R0805','','HOLD: exact domestic SKU/stock not selected')
  else:part,url,status=(c['value'],'','HOLD: not sourced')
  w.writerow([r,1,c['value'],c['fp'],part,url,status])
print('Wrote BOM.csv and PINMAP.csv')
