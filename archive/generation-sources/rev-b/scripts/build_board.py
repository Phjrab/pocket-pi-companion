from helpers import *
import json, shutil
D=json.load(open(BASE+'/source/design.json'));COMPS=D['components'];ROOT=D['sheet_uuid']
def through_layers():
 s=p.LSET.AllCuMask();s.AddLayer(p.F_Mask);s.AddLayer(p.B_Mask);return s
module_info={}
# The final carrier uses standard cable headers, not guessed module footprints.
# Library tables include portable custom library and standard installed libraries.
libnames=sorted(set(c['fp'].split(':')[0] for c in COMPS if c['fp'] and not c['fp'].startswith('Companion:'))|{'MountingHole'})
open(BASE+'/fp-lib-table','w').write('(fp_lib_table\n (lib (name "Companion") (type "KiCad") (uri "${KIPRJMOD}/Companion.pretty") (options "") (descr "Exact module carrier sockets"))\n'+'\n'.join(f'(lib (name "{n}") (type "KiCad") (uri "${{KICAD9_FOOTPRINT_DIR}}/{n}.pretty") (options "") (descr ""))' for n in libnames)+')')
b=p.BOARD();b.SetCopperLayerCount(4);b.GetDesignSettings().SetCopperLayerCount(4)
# Four layers: F.Cu signal, In1.Cu GND, In2.Cu 3V3, B.Cu signal. 1.6mm total prototype stack.
b.GetDesignSettings().m_TrackMinWidth=mm(.2);b.GetDesignSettings().m_MinClearance=mm(.2)
b.GetDesignSettings().m_ViasMinSize=mm(.6);b.GetDesignSettings().m_MinThroughDrill=mm(.3)
def netname(c,pin):return '/'+pin['net'] if pin['net'] else 'unconnected-('+c['ref']+'-'+pin['name']+'-Pad'+pin['num']+')'
netnames=sorted(set(netname(c,pin) for c in COMPS for pin in c['pins']))
nets={}
for i,n in enumerate(netnames,1):net=p.NETINFO_ITEM(b,n,i);b.Add(net);nets[n]=net
fps={}
for c in COMPS:
 if not c['fp']:continue
 lib,name=c['fp'].split(':');f=p.FootprintLoad(BASE+'/Companion.pretty' if lib=='Companion' else '/usr/share/kicad/footprints/'+lib+'.pretty',name)
 if f is None:raise ValueError(c['fp'])
 f.SetReference(c['ref']);f.SetValue(c['value']);f.SetFPID(p.LIB_ID(lib,name));f.SetPath(p.KIID_PATH('/'+ROOT+'/'+c['uuid']));b.Add(f)
 f.SetPosition(vec(c['x'],c['y']))
 if c['ref']=='J1':
  f.Flip(f.GetPosition(),False);f.SetOrientationDegrees(-90)
 else:f.SetOrientationDegrees(c['angle'])
 for pad in f.Pads():
  pp=next((x for x in c['pins'] if x['num']==pad.GetNumber()),None)
  if pp:pad.SetNet(nets[netname(c,pp)])
 f.Value().SetVisible(False)
 if lib!='Companion':
  f.Reference().SetTextSize(vec(.75,.75));f.Reference().SetTextThickness(mm(.12))
  # Reference text on fab instead of unreadably crossing dense copper pads.
  f.Reference().SetLayer(p.F_Fab if c['ref']!='J1' else p.B_Fab)
 fps[c['ref']]=f
# 65 x 56mm HAT outline, radius3 corners.
for a in [(3,0,62,0),(65,3,65,53),(62,56,3,56),(0,53,0,3)]:line(b,*a)
for start,mid,end in [((0,3),(.87868,.87868),(3,0)),((62,0),(64.12132,.87868),(65,3)),((65,53),(64.12132,55.12132),(62,56)),((3,56),(.87868,55.12132),(0,53))]:
 a=p.PCB_SHAPE();a.SetShape(p.SHAPE_T_ARC);a.SetArcGeometry(vec(*start),vec(*mid),vec(*end));a.SetLayer(p.Edge_Cuts);a.SetWidth(mm(.05));b.Add(a)
# Generic NPTH mounting footprints; keep copper clear of 6.2mm Pi hardware and 4mm LCD screws.
def hole(ref,x,y,diam,keepdiam):
 f=p.FOOTPRINT(b);f.SetReference(ref);f.SetValue('M2.5 HAT mounting' if ref.startswith('H') else 'M2 LCD post');f.SetPosition(vec(x,y));f.SetAttributes(p.FP_BOARD_ONLY|p.FP_EXCLUDE_FROM_POS_FILES|p.FP_EXCLUDE_FROM_BOM);f.Reference().SetVisible(False);f.Value().SetVisible(False)
 pad=p.PAD(f);pad.SetNumber('');pad.SetAttribute(p.PAD_ATTRIB_NPTH);pad.SetShape(p.PAD_SHAPE_CIRCLE);pad.SetPosition(vec(x,y));pad.SetSize(vec(diam,diam));pad.SetDrillSize(vec(diam,diam));pad.SetLayerSet(through_layers());f.Add(pad)
 # Courtyard shows actual fastener clearance.
 circle=p.PCB_SHAPE(f);circle.SetShape(p.SHAPE_T_CIRCLE);circle.SetCenter(vec(x,y));circle.SetEnd(vec(x+keepdiam/2,y));circle.SetWidth(mm(.05));circle.SetLayer(p.F_CrtYd);f.Add(circle);b.Add(f);return f
for i,xy in enumerate([(3.5,3.5),(61.5,3.5),(3.5,52.5),(61.5,52.5)],1):hole('H'+str(i),*xy,2.75,6.2)
# Component/module areas are assembly planning guides, NOT validated module footprints.
for x,y,w,h,label in [(5,10,19,20,'AMP RESERVED / STOCK HOLD'),(30,10,23,16,'ADXL345 MOUNT RESERVED'),(7,32,18,13,'MIC CABLE / CASE PORT'),(40,35,13.9,18.5,'BH1750 CABLE / CASE PORT')]:
 rect(b,x,y,x+w,y+h,p.Dwgs_User,.1);add_text(b,label,x+w/2,y+h/2,p.Dwgs_User,.65)
# No LCD holes: actual owned LCD mechanical identity remains unconfirmed.
add_text(b,'REV B Z-STACK',46,51,p.B_SilkS,.8).SetMirrored(True)
add_text(b,'USB-C POWER ONLY',46,54,p.B_SilkS,.8).SetMirrored(True)
add_text(b,'J1 SOCKET ON THIS SIDE / PIN 1',32.5,9,p.B_SilkS,.8).SetMirrored(True)
for label,x,y in [('PTT',10,44.5),('BACK',21,44.5),('MENU',52,26),('LCD PROV',57,46),('3V3 EN',53,7.3),('BL MODE',49,20),('SDO LINK',47,45.5),('LED',31,37)]:add_text(b,label,x,y,p.F_SilkS,.8)
# Board title and notes.
tb=b.GetTitleBlock();tb.SetTitle('Pi Companion Carrier');tb.SetRevision('B-PROTOTYPE');tb.SetDate('2026-10-21');tb.SetComment(0,'4 layers: F signal / In1 GND / In2 signal+power / B signal; prototype');b.SetTitleBlock(tb)
build=BASE+'/pi_companion_hat.kicad_pcb';p.SaveBoard(build,b)
# Validate critical Pi footprint numbering mechanically against installed KiCad HAT template.
for num,xy in [('1',(8.37,4.77)),('2',(8.37,2.23)),('39',(56.63,4.77)),('40',(56.63,2.23))]:
 pad=next(a for a in fps['J1'].Pads() if a.GetNumber()==num);got=(p.ToMM(pad.GetPosition().x),p.ToMM(pad.GetPosition().y));assert max(abs(got[i]-xy[i]) for i in range(2))<1e-5,(num,got,xy)

print('Saved board with',len(list(b.GetFootprints())),'footprints',len(nets),'nets')
