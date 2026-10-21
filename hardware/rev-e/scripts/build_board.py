from helpers import *
import json, shutil
D=json.load(open(BASE+'/source/design.json'));COMPS=D['components'];ROOT=D['sheet_uuid']
def through_layers():
 s=p.LSET.AllCuMask();s.AddLayer(p.F_Mask);s.AddLayer(p.B_Mask);return s
module_info={}
# Direct mating and sensor sockets are conditional; no invented exact clone geometry.
# Library tables include portable custom library and standard installed libraries.
libnames=sorted(set(c['fp'].split(':')[0] for c in COMPS if c['fp'] and not c['fp'].startswith('Companion:'))|{'MountingHole'})
open(BASE+'/fp-lib-table','w').write('(fp_lib_table\n (lib (name "Companion") (type "KiCad") (uri "${KIPRJMOD}/Companion.pretty") (options "") (descr "Conditional direct carrier footprints"))\n'+'\n'.join(f'(lib (name "{n}") (type "KiCad") (uri "${{KICAD9_FOOTPRINT_DIR}}/{n}.pretty") (options "") (descr ""))' for n in libnames)+')')
b=p.BOARD();b.SetCopperLayerCount(4);b.GetDesignSettings().SetCopperLayerCount(4)
# Four layers: F.Cu signal, In1.Cu GND, In2.Cu signals/power, B.Cu signal. 1.6mm total prototype stack.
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
 if True:
  f.Reference().SetTextSize(vec(.75,.75));f.Reference().SetTextThickness(mm(.12))
  # Reference text on fab instead of unreadably crossing dense copper pads.
  f.Reference().SetLayer(p.F_Fab if c['ref']!='J1' else p.B_Fab)
 # Sourced nominal package models, not exact manufacturer CAD.
 for model in f.Models():
  stem=os.path.splitext(os.path.basename(model.m_Filename))[0]+'.step'
  if os.path.exists(BASE+'/models3d/kicad_generic/'+stem):model.m_Filename='${KIPRJMOD}/models3d/kicad_generic/'+stem
 fps[c['ref']]=f
# Compact90x60 board, LCD directly above carrier; rounded corners3mm.
for a in [(3,0,87,0),(90,3,90,57),(87,60,3,60),(0,57,0,3)]:line(b,*a)
for start,mid,end in [((0,3),(.87868,.87868),(3,0)),((87,0),(89.12132,.87868),(90,3)),((90,57),(89.12132,59.12132),(87,60)),((3,60),(.87868,59.12132),(0,57))]:
 a=p.PCB_SHAPE();a.SetShape(p.SHAPE_T_ARC);a.SetArcGeometry(vec(*start),vec(*mid),vec(*end));a.SetLayer(p.Edge_Cuts);a.SetWidth(mm(.05));b.Add(a)
def hole(ref,x,y,diam):
 f=p.FOOTPRINT(b);f.SetReference(ref);f.SetValue('M2.5 Pi spacer' if int(ref[1:])<=4 else 'M3 LCD direct spacer');f.SetPosition(vec(x,y));f.SetAttributes(p.FP_BOARD_ONLY|p.FP_EXCLUDE_FROM_POS_FILES|p.FP_EXCLUDE_FROM_BOM);f.Reference().SetVisible(False);f.Value().SetVisible(False)
 pad=p.PAD(f);pad.SetNumber('');pad.SetAttribute(p.PAD_ATTRIB_NPTH);pad.SetShape(p.PAD_SHAPE_CIRCLE);pad.SetPosition(vec(x,y));pad.SetSize(vec(diam,diam));pad.SetDrillSize(vec(diam,diam));pad.SetLayerSet(through_layers());f.Add(pad)
 circle=p.PCB_SHAPE(f);circle.SetShape(p.SHAPE_T_CIRCLE);circle.SetCenter(vec(x,y));circle.SetEnd(vec(x+3.1,y));circle.SetWidth(mm(.05));circle.SetLayer(p.F_CrtYd);f.Add(circle);b.Add(f)
for i,xy in enumerate([(3.5,3.5),(61.5,3.5),(3.5,52.5),(61.5,52.5)],1):hole('H'+str(i),*xy,2.75)
for i,xy in enumerate([(86.2,9.1),(86.2,53.1),(10.12,9.1),(10.12,53.1)],5):hole('H'+str(i),*xy,3.2)
# Nominal direct LCD and vertical sensor envelopes, not manufacturing fit approval.
rect(b,3.2,6.1,89.2,56.1,p.Dwgs_User,.15);add_text(b,'LCD V1.2 NOMINAL86x50 / GAP12 CONDITIONAL',46.2,31.5,p.Dwgs_User,1)
rect(b,13,24,32,47,p.Dwgs_User,.1);add_text(b,'ADXL LOW SOLDER HEADER',22,35,p.Dwgs_User,.7)
for x,w,label in [(19.73,15.24,'MIC VERTICAL +Y'),(65.73,12.7,'LIGHT VERTICAL +Y')]:
 rect(b,x,49.52,x+w,58.03,p.Dwgs_User,.1);add_text(b,label,x+w/2,56,p.Dwgs_User,.65)
rect(b,37.53,52.25,57.85,60.75,p.Dwgs_User,.1);add_text(b,'ADAFRUIT3006 VERTICAL',47.69,54,p.Dwgs_User,.65)
add_text(b,'REV E / ADAFRUIT3006 / NOT FAB READY',41,58.8,p.F_SilkS,.9)
add_text(b,'USB-C POWER ONLY / NO BATTERY CIRCUIT',45,56.5,p.B_SilkS,.8).SetMirrored(True)
add_text(b,'J1 UNDERSIDE / PIN1 LEFT',32.5,8,p.B_SilkS,.8).SetMirrored(True)
for label,x,y in [('PTT',82,18),('BACK',82,29.5),('MENU',82,40),('3V3 EN',26,12.2),('BL SEL',36.5,12.2),('SDO OPEN',44.3,7.2),('AMP +Y',47.69,45.5)]:add_text(b,label,x,y,p.F_SilkS,.8)
tb=b.GetTitleBlock();tb.SetTitle('Pi Companion COMPACT DIRECT Carrier');tb.SetRevision('E-PROTOTYPE');tb.SetDate('2026-10-21');tb.SetComment(0,'90x60mm / 4 layers / conditional direct assembly, NOT manufacturing release');b.SetTitleBlock(tb)
build=BASE+'/pi_companion_hat.kicad_pcb';p.SaveBoard(build,b)
for num,xy in [('1',(8.37,4.77)),('2',(8.37,2.23)),('39',(56.63,4.77)),('40',(56.63,2.23))]:
 pad=next(a for a in fps['J1'].Pads() if a.GetNumber()==num);got=(p.ToMM(pad.GetPosition().x),p.ToMM(pad.GetPosition().y));assert max(abs(got[i]-xy[i]) for i in range(2))<1e-5,(num,got,xy)
for num,y in [('1',14.59),('14',47.61)]:
 pad=next(a for a in fps['J2'].Pads() if a.GetNumber()==num);assert abs(p.ToMM(pad.GetPosition().x)-5.2)<1e-5 and abs(p.ToMM(pad.GetPosition().y)-y)<1e-5
print('Saved board',len(list(b.GetFootprints())),'footprints',len(nets),'nets')
