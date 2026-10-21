#!/usr/bin/env python3
"""REV E case-free assembly. Source-labeled nominal CAD, NOT a physical fit release."""
import sys,os,json,hashlib,math
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as App,Part,MeshPart
import FreeCADGui as Gui
Gui.showMainWindow()
B=Path(__file__).resolve().parents[1];M=json.loads((B/'reference/carrier_mechanical_manifest.json').read_text(encoding='utf-8'));F=json.loads((B/'reference/carrier_placements.json').read_text())
D=App.newDocument('Companion_REV_E_CaseFree');P=D.addObject('Spreadsheet::Sheet','Parameters');P.Label='Parameters - source-dependent nominal stack'
params={'PiTop':0.,'PiCarrierGap':25.,'CarrierThickness':1.6,'LCDGap':12.,'LCDPCBThickness':1.6,'LCDFrontDepth':5.6,'FemaleSocketHeight':8.5,'LCDMaleProjection':8.38,'LCDMaleExposed':5.84,'SensorBoardUnderside':4.}
for i,(k,v) in enumerate(params.items(),1):P.set('A'+str(i),k);P.set('B'+str(i),str(v));P.setAlias('B'+str(i),k)
P.set('A12','CarrierTop');P.set('B12','=B1+B2+B3');P.setAlias('B12','CarrierTop');P.set('A13','NominalLCDEngagement');P.set('B13','=B7+B8-B4');P.setAlias('B13','LCDEngagement')
P.set('D1','CONDITIONAL direct-mating assembly, not fabrication release');P.set('D2','Pi official CAD; generic packages; LCD/switch/sensor references');P.set('D3','No case/battery. Adafruit3006 amplifier selected; speaker unselected. Pi USB-C power.');P.setColumnWidth('A',210);P.setColumnWidth('D',530)
D.recompute();components=[];groups={};CT='Parameters.CarrierTop';LB=CT+'+Parameters.LCDGap'
COL={'pcb':(.13,.43,.28),'black':(.14,.16,.18),'metal':(.62,.65,.68),'gold':(.77,.64,.28),'lcd':(.67,.19,.18),'glass':(.08,.15,.19),'active':(.10,.35,.44),'sensor':(.15,.38,.62),'proxy':(.73,.53,.24)}
def comp(shapes):return Part.Compound(shapes)
def box(l,w,h,x=0,y=0,z=0):return Part.makeBox(l,w,h,App.Vector(x,y,z))
def cyl(r,h,x,y,z=0,axis=(0,0,1)):return Part.makeCylinder(r,h,App.Vector(x,y,z),App.Vector(*axis))
def rr(x,y,w,h,r,z,t):
 ss=[box(w-2*r,h,t,x+r,y,z),box(w,h-2*r,t,x,y+r,z)]+[cyl(r,t,a,b,z) for a,b in [(x+r,y+r),(x+w-r,y+r),(x+r,y+h-r),(x+w-r,y+h-r)]]
 sh=ss[0]
 for s in ss[1:]:sh=sh.fuse(s)
 return sh.removeSplitter()
def add(name,label,shape,color,group,source_class,source,zexpr=None,role='installed',note=''):
 o=D.addObject('Part::Feature',name);o.Label=label;o.Shape=shape
 for k,v in [('SourceClassification',source_class),('Source',source),('ModelLimit',note),('AssemblyGroup',group),('Role',role)]:o.addProperty('App::PropertyString',k,'Source and verification');setattr(o,k,v)
 if zexpr:o.setExpression('Placement.Base.z',zexpr)
 o.ViewObject.ShapeColor=color;o.ViewObject.LineColor=(.08,.1,.12);o.ViewObject.DisplayMode='Flat Lines';o.ViewObject.Visibility=role!='keepout'
 if group not in groups:groups[group]=D.addObject('App::DocumentObjectGroup','Group_'+group);groups[group].Label=group.upper()
 groups[group].addObject(o);components.append(o);return o
# Actual official Pi STEP, no geometric mirroring or replacement by a board box.
pi_source='Raspberry Pi Ltd RP-010083-CA-1 official STEP; MIT license'
for k,color in [('pcb',COL['pcb']),('ports',COL['metal']),('chips',COL['black']),('details',(.48,.46,.35)),('surface_shells',COL['metal'])]:
 sh=Part.read(str(B/'cache'/('pi_'+k+'.brep')));sh.translate(App.Vector(0,-56,0))
 add('Pi_'+k,'Pi5 official STEP / '+k,sh,color,'pi','OFFICIAL_VENDOR_CAD',pi_source,'Parameters.PiTop-1.336',note='Official geometry; material colors grouped for legibility. Source is guidance-only, not measured physical tolerance.')
# Carrier solid from the actual KiCad drilling/outline snapshot. Native XY is X,-Y.
board=rr(0,-60,90,60,3,-1.6,1.6);holes=[];pads=[]
for f in F['footprints']:
 for p in f['pads']:
  x,y=p['xy'];dx,dy=p['drill']
  if dx>0:holes.append(cyl(dx/2,3,x,-y,-2))
  if dx>0:
   # Visual annular copper ring only, not an exported electrical copper-stack proof.
   r=max(p['size'])/2
   if r>dx/2: pads.append(cyl(r,.035,x,-y,0).cut(cyl(dx/2,1,x,-y,-.2)))
for h in holes:board=board.cut(h)
add('CarrierPCB','REV E90x60 compact carrier / KiCad outline and holes',board,COL['pcb'],'carrier','PROJECT_KICAD_GEOMETRY',F['board_sha256'],CT,note='Mechanical drill snapshot; routing/electrical release is separately controlled by PCB project.')
add('CarrierPads','Nominal through-hole pad rings',comp(pads),COL['gold'],'carrier','PROJECT_KICAD_GEOMETRY','Pad centers and sizes from current .kicad_pcb',CT,role='cosmetic',note='Top annuli are a visualization aid, not exact copper layers/plating.')
# Sourced generic KiCad package models at actual footprint placements.
for f in F['footprints']:
 ref=f['ref']
 if ref.startswith('H') or ref.startswith('SW') or ref=='J6':continue
 path=None
 if f['models']:path=B.parent/'models3d/kicad_generic'/Path(f['models'][0]['filename']).name
 if path and path.exists():
  sh=Part.read(str(path));model=f['models'][0]
  for axis,angle in zip([(1,0,0),(0,1,0),(0,0,1)],model['rotation']):
   if angle:sh.rotate(App.Vector(),App.Vector(*axis),angle)
  if f['bottom']:sh.rotate(App.Vector(),App.Vector(1,0,0),180)
  sh.rotate(App.Vector(),App.Vector(0,0,1),f['rotation']);sh.translate(App.Vector(f['xy'][0],-f['xy'][1],0))
  z='Parameters.PiTop+Parameters.PiCarrierGap' if f['bottom'] else CT
  add('Package_'+ref,ref+' / '+f['value'],sh,COL['black'] if ref[0] in 'JDRF' else (.51,.42,.28),'carrier','GENERIC_KICAD_NOMINAL_PACKAGE',str(path.relative_to(B.parent)),z,note='Not exact vendor SKU CAD. Mating height/fit unverified; J1 standard socket alone does not bridge the25mm Pi stack.')
 elif ref=='D2':
  sh=box(2,1.25,.8,f['xy'][0]-1,-f['xy'][1]-.625)
  add('LED_D2','D2 /0805 status LED package envelope',sh,(.25,.68,.36),'carrier','NOMINAL_PACKAGE_ENVELOPE','0805 nominal dimensions, exact LED unselected',CT)
# PCB-owned support:25mm Pi spacers and12mm LCD spacers, no shell load path.
for n,h in enumerate(M['pi']['mounting_holes'],1):
 x,y=h['xy'];sh=cyl(2.5,25,x,-y).cut(cyl(1.4,25,x,-y));add('PiSpacer'+str(n),'Pi-to-carrier25mm insulating spacer '+str(n),sh,(.77,.73,.53),'hardware','NOMINAL_HARDWARE_ENVELOPE','M2.5 insulating standoff, exact part unresolved','Parameters.PiTop',note='25mm board-to-board mating gap is required but exact extension hardware remains unselected; GPIO extender selection and screw engagement unresolved.')
for n,h in enumerate(M['lcd']['mounting_holes'],1):
 x,y=h['xy'];sh=cyl(2.75,12,x,-y).cut(cyl(1.6,12,x,-y));add('LCDSpacer'+str(n),'PCB-owned LCD12mm M3 spacer '+str(n),sh,(.77,.73,.53),'hardware','NOMINAL_HARDWARE_ENVELOPE','Round M3 female-female insulating spacer: OD5.5mm maximum, height12mm; actual part unselected',CT,note='Round outside diameter, not hex across-flats. Female thread depth must permit4.4mm engagement from each side; actual height must match connector engagement.')
 # Complete dimension-bounded two-screw female-spacer topology. No hanging nut/stud.
 add('LCDFasteners'+str(n),'LCD complete two-screw hardware envelopes '+str(n),comp([cyl(2.7,2.4,x,-y,13.6),cyl(2.7,2.4,x,-y,-4.0),cyl(1.5,6,x,-y,-1.6),cyl(1.5,6,x,-y,7.6)]),COL['metal'],'hardware','NOMINAL_HARDWARE_ENVELOPE','Unselected M3x6 selection envelope: OD5.4x2.4mm head,6mm shaft, no washer or nut',CT,note='Bottom screw points UP from carrier underside; top screw points DOWN from LCD top.4.4mm engagement per end,3.2mm between tips. No arbitrary through-bolt/tail compatibility. Exact hardware/thread depth/material/torque unverified;3mm head sensitivity tested separately.')
add('PiUpperFasteners','Pi upper6.2mm hardware envelope / assumed maximum',comp([cyl(3.1,2.4,h['xy'][0],-h['xy'][1]) for h in M['pi']['mounting_holes']]),COL['metal'],'hardware','NOMINAL_HARDWARE_ENVELOPE','6.2mm keepout diameter; exact insulating fastener not selected',CT,note='Checks J2 end clearance at the Pi mounting holes. Not an exact purchased screw model.')
# LCD geometry entirely derived from declared V1.2 drawing, no community STEP.
lcd=box(86,50,1.6,3.2,-56.1)
for h in M['lcd']['mounting_holes']:x,y=h['xy'];lcd=lcd.cut(cyl(1.6,3,x,-y,-.5))
source=M['lcd']['source']
add('LCD_PCB','MSP2807 V1.2 nominal LCD PCB / drawing-derived',lcd,COL['lcd'],'lcd','OFFICIAL_DRAWING_DERIVED_NOT_VENDOR_CAD',source,LB,note='Actual AliExpress production revision and clone identity not verified.')
add('LCD_Panel','LCD tape +2.3mm panel +1.2mm touch / nominal',box(69.2,50,4.0,13.6,-56.1,1.6),COL['glass'],'lcd','OFFICIAL_DRAWING_DERIVED_NOT_VENDOR_CAD',source,LB,note='Total rearPCB to touch5.6mm from component dimensions; drawing total-height endpoint discrepancy documented.')
add('LCD_Active','V1.2 active area57.6x43.2 / optical mapping conditional',box(57.6,43.2,.02,22.3,-52.7,5.6),COL['active'],'lcd','OFFICIAL_DRAWING_DERIVED_NOT_VENDOR_CAD',source,LB)
# Explicit collar and14 downward male pins, exact projection8.38 =2.54 collar+5.84 exposed.
add('LCD_HeaderCollar','LCD rear male collar2.54mm / conditional orientation',box(2.54,35.56,2.54,3.93,-48.88,-2.54),COL['black'],'lcd','OFFICIAL_DRAWING_DERIVED_NOT_VENDOR_CAD',source,LB)
pins=[box(.64,.64,8.38,4.88,-(14.59+i*2.54)-.32,-8.38) for i in range(14)]
add('LCD_HeaderPins','14 LCD male pins /4.88mm nominal insertion',comp(pins),COL['gold'],'lcd','DRAWING_PROJECTION_PLUS_NOMINAL_PIN_WIDTH',source,LB,note='.64mm square pin width nominal. Female contact depth and actual engagement unverified.')
# Genuine side-actuated soldered switch candidates, no case cap or cable.
for sw in M['buttons']['instances']:
 ref=sw['ref'];y=sw['center'][1]
 add(ref+'_Body',ref+' '+sw['function']+' / side tactile body',box(4,7.1,7,83.6,-y-3.55),COL['black'],'carrier','CONDITIONAL_DRAWING_DERIVED_SWITCH','ITS1105V ILOSAM-style drawing; seller maker mismatch',CT,note='Exact purchased switch geometry and anchor isolation NOT verified.')
 add(ref+'_Actuator',ref+' integral side actuator / push-X',cyl(1.35,3.15,90.75,-y,4,(-1,0,0)),(.47,.52,.55),'carrier','CONDITIONAL_DRAWING_DERIVED_SWITCH','ITS1105V side direction/front projection; actuator radius nominal',CT)
 legs=[cyl(.35,3.8,x,-y1,-3) for x,y1 in sw['signal_pads']]+[cyl(.5,3.8,x,-y1,-3) for x,y1 in sw['anchor_pads']]
 add(ref+'_Leads',ref+' solder pins + mechanical anchors',comp(legs),COL['metal'],'carrier','CONDITIONAL_DRAWING_DERIVED_SWITCH','Candidate drill centers and nominal lead widths',CT,note='Actual lead profile/contact mapping must be verified before soldering.')
# Compact sensor integration: vertical outward-facing light/mic and low-profile soldered ADXL.
for sensor in M['sensor_modules']:
 ref=sensor['ref'];f=next(f for f in F['footprints'] if f['ref']==ref);x0,y0,x1,y1=sensor['bbox_xy']
 if ref=='J3':
  sh=box(x1-x0,y1-y0,1.6,x0,-y1,4)
  for pad in f['pads']:
   x,y=pad['xy'];sh=sh.cut(cyl(.5,3,x,-y,3.5))
  add('Sensor_'+ref,sensor['part']+' / low-profile soldered module envelope',sh,COL['sensor'],'sensor','MODULE_ENVELOPE_NOT_EXACT_VENDOR_CAD','Estimated19x23 module; nominal PCB underside+4mm',CT,note='Existing carrier male1x8 header passes through module. No invented sensor mounting holes or retainer. Actual solder penetration/loads unverified.')
  add('SensorMax_'+ref,ref+' estimated component height2.5mm',box(x1-x0,y1-y0,2.5,x0,-y1,5.6),COL['proxy'],'keepout','UNVERIFIED_MODULE_KEEPOUT','Maximum component allocation, not exact IC geometry',CT,role='keepout')
 else:
  ymin=sensor['module_pcb_rear_y'];ymax=sensor['module_pcb_front_y'];zmin=sensor['module_pcb_z_min'];zmax=sensor['module_pcb_z_max'];axis=1.27
  sh=box(x1-x0,ymax-ymin,zmax-zmin,x0,-ymax,zmin)
  for pad in f['pads']:
   x,y=pad['xy'];sh=sh.cut(cyl(.5,3,x,-ymax-.5,axis,(0,1,0)))
  add('Sensor_'+ref,sensor['part']+' / vertical outward-facing envelope',sh,COL['sensor'],'sensor','MODULE_ENVELOPE_NOT_EXACT_VENDOR_CAD','Manifest nominal module body and estimated header row',CT,note='RearPCB Y60.57, front Y62.17. Optical/acoustic face points+KiCadY. Actual component protrusions, header solder side and retention unresolved.')
  xs=[pad['xy'][0] for pad in f['pads']]
  collar=box(max(xs)-min(xs)+2.54,2.54,2.54,min(xs)-1.27,-60.57,0)
  add('SensorCollar_'+ref,ref+' assumed straight male collar',collar,COL['black'],'sensor','NOMINAL_CONNECTOR_ENVELOPE','2.54mm collar between PCB rear and female mouth',CT,note='Full5.84mm insertion is only a nominal assumption, not measured contact depth.')
  leads=[box(.64,8.38,.64,pad['xy'][0]-.32,-60.57,axis-.32) for pad in f['pads']]
  add('SensorPins_'+ref,ref+' inward-pointing male pins',comp(leads),COL['gold'],'sensor','NOMINAL_CONNECTOR_ENVELOPE','Nominal .64mm square pins; direction -KiCadY',CT,note='Pin/collar dimensions and module contact attachment must be verified.')
  # Conspicuous hidden face allocation: actual chips/ports are NOT invented.
  add('SensorMax_'+ref,ref+' possible front package protrusion1.5mm',box(x1-x0,1.5,zmax-zmin,x0,-ymax-1.5,zmin),COL['proxy'],'keepout','UNVERIFIED_MODULE_KEEPOUT','Planning allowance toY63.67, not actual surface component geometry',CT,role='keepout')
# Selected amplifier: official board CAD plus separately identified connector/terminal references.
from amplifier_geometry import make_amplifier
amp=M['amplifier'];ash,ampmeta=make_amplifier(left=amp['pcb_bbox_xyz'][0],row_y=amp['socket']['pad_row_y'],axis_z=amp['socket']['contact_axis_z_inferred'])
ampdefs={
 'Amp_PCB':('Adafruit3006 PCB / official2022 CAD',(.10,.30,.59),'OFFICIAL_VENDOR_CAD','Adafruit_CAD_Parts/3006 MAX98357; MIT license','Official STEP omits terminal and header. Actual supplied revision still needs comparison.'),
 'Amp_IC':('Adafruit3006 IC and leads / official CAD',COL['black'],'OFFICIAL_VENDOR_CAD','Adafruit official2022 module STEP','Geometry retained; grouping/coloring only.'),
 'Amp_Passives':('Adafruit3006 passives / official CAD',(.56,.43,.25),'OFFICIAL_VENDOR_CAD','Adafruit official2022 module STEP','Geometry retained; grouping/coloring only.'),
 'Amp_TerminalReference':('Pre-soldered terminal / separate drawing REFERENCE',(.12,.47,.27),'REFERENCE_TERMINAL_NOT_VERIFIED_CURRENT_SKU','Adafruit724 /4UCON19963 drawing plus EagleX1 placement','Terminal MUST remain installed. Simplified reference, not exact current green terminal.724 is not an additional required purchase.'),
 'Amp_TerminalMetal':('Speaker terminal pins/screws / separate REFERENCE',COL['metal'],'REFERENCE_TERMINAL_NOT_VERIFIED_CURRENT_SKU','4UCON19963 nominal4.2mm tail, Eagle3.5mm pitch','Screw/head details simplified; exact current terminal dimensions not verified.'),
 'Amp_HeaderCollar':('Amp straight male collar / source-drawn nominal',COL['black'],'DRAWING_DERIVED_NOMINAL_CONNECTOR','Samtec TSW-107-07-G-S drawing','2.54mm collar centered on1.25mm axis extends0.02mm below carrier top, but is wholly off-board after mouth moved toY60.75.'),
 'Amp_HeaderPins':('Amp seven straight male pins / conditional seating',COL['gold'],'DRAWING_DERIVED_NOMINAL_CONNECTOR','Samtec TSW-107-07-G-S:0.635 square,5.84post,2.54collar,2.54tail','Adafruit1542 insertion/contact wipe is NOT specified; full seating is conditional, not proven compatible.'),
 'Amp_SocketBody':('J6 Adafruit1542 cut7 / conservative cut-body allocation',COL['black'],'OFFICIAL_DRAWING_DERIVED_CUT_LENGTH_ENVELOPE','4UCON18166 / AdafruitP1542 drawing','20.32mm maximum manually cut body, not factory seven-position length. Inspect cut ends.0.55mm nominal Pi-head lateral margin; actual cut/assembly tolerances unresolved.'),
 'Amp_SocketTails':('J6 right-angle tails / drawing-derived nominal',COL['metal'],'OFFICIAL_DRAWING_DERIVED_NOMINAL_CONNECTOR','P1542:0.64x0.40 tail,3.20+/-0.20 projection','Bends simplified. Pin-row to mouth9.86mm derived, conservative+/-0.50mm dimensional allowance.'),
 'Amp_TerminalPlanningMax':('Amp terminal10mm outward planning allowance / NOT exact hardware',COL['proxy'],'UNVERIFIED_MODULE_KEEPOUT','10mm outward height and7.6mm depth planning allowance','Hidden conservative allocation. Actual terminal, wire bends, screwdriver access and secondary PCB-owned retention require verification.')}
for name,(label,color,cls,source,note) in ampdefs.items():
 # Imported/rotated source shapes carry a rootPlacement; its Z is replaced by the expression. Preserve the intended row offset explicitly.
 zexpr=CT+str(ampmeta['boardZmin']) if name in ['Amp_PCB','Amp_IC','Amp_Passives','Amp_TerminalReference','Amp_TerminalMetal','Amp_TerminalPlanningMax'] else CT
 add(name,label,ash[name],color,'amplifier' if name!='Amp_TerminalPlanningMax' else 'keepout',cls,source,zexpr,role='keepout' if name=='Amp_TerminalPlanningMax' else 'installed',note=note)
# Official cooler drawing footprint and conservative mounted-height allocation, NOT fictitious exact heatsink CAD.
add('CoolerReserve','Official Active Cooler / drawing-derived clearance envelope',box(63.5,42.5,16,.5,-50.5),(.68,.48,.23),'cooler','OFFICIAL_DRAWING_FOOTPRINT_WITH_ASSUMED_HEIGHT','Raspberry Pi Active Cooler drawing63.5x42.5;16mm mounted allocation NOT drawing13.70mm', 'Parameters.PiTop',role='keepout',note='13.70mm drawing height includes lower pushpin ends. Mount coordinates, intake/exhaust and fan wire need physical clearance check.')
# GPIO extension is unresolved: do not imply the generic8.5mm socket reaches Pi by itself.
add('GPIOStackReserve','GPIO25mm direct-stack extender / UNSOURCED allocation',box(53,5.8,25,6,-6.4),COL['proxy'],'keepout','UNSOURCED_INTERFACE_ALLOCATION','25mm BOARD-TO-BOARD mating gap requires actual GPIO extender selection, not25mm raw pin length','Parameters.PiTop',role='keepout',note='Hidden from installed rendering. This is NOT an installed real part or validated connection.')
D.recompute()
zbase=params['PiTop']+params['PiCarrierGap']+params['CarrierThickness']
assert abs(D.getObject('Amp_PCB').Shape.BoundBox.ZMin-(zbase+ampmeta['boardZmin']))<1e-7, 'Amp source transform Z disagrees with manifest'
assert abs(D.getObject('Amp_PCB').Shape.BoundBox.ZMax-(zbase+ampmeta['boardZmax']))<1e-7, 'Amp source transform height disagrees with manifest'
for o in components:
 if o.Role=='keepout':o.ViewObject.Visibility=False
Gui.activeDocument().activeView().viewAxonometric();Gui.activeDocument().activeView().fitAll();D.recompute()
D.saveAs(str(B/'Companion_REV_E_CaseFree_DRAFT.FCStd'))
# Geometry export and renderer manifest. Keepouts remain separate, never passed off as installed hardware.
meta={'revision':'E','status':'CONDITIONAL CASE-FREE NOMINAL ASSEMBLY - NOT FIT RELEASE','source_fcstd':'Companion_REV_E_CaseFree_DRAFT.FCStd','coordinate_system':'X=KiCadX,Y=-KiCadY,Z up; PiPCBtop0','dimensions_mm':[91,63.67,42.2],'params':params,'components':[],'amplifier_geometry':ampmeta,'board_source_sha256':F['board_sha256'],'render_sections':[{'name':'amplifier_connector','axis':'x','at':47.69,'thickness':.04,'title':'Direct vertical amp connector / terminal reference','note':'Socket mouthY60.75; collar offcarrier; full seating and secondary retention unresolved'},{'name':'lcd_support_usb_lan','axis':'x','at':86.2,'thickness':.04,'title':'LCD supports above USB2 and Ethernet /25mm stack','note':'Two upward/downward6mm screws into12mm female spacer; no nut/stud below carrier'},{'name':'lcd_connector','axis':'x','at':5.2,'thickness':.04,'title':'Direct14-pin connector / nominal engagement','note':'12=8.5+8.38-4.88 mm; female contact depth unverified'},{'name':'sensor_port','axis':'x','at':72.08,'thickness':.04,'title':'Right-angle sensor socket above Pi Ethernet','note':'Model tail top-reference and conservative below-board tail check distinguished'}]}
for o in components:
 print('MESH',o.Name,flush=True);filename=o.Name+'.stl';mesh=MeshPart.meshFromShape(Shape=o.Shape,LinearDeflection=.1,AngularDeflection=.25,Relative=False);mesh.write(str(B/'exports'/filename));bb=o.Shape.BoundBox
 meta['components'].append({'object':o.Name,'name':o.Label,'mesh':filename,'color':list(o.ViewObject.ShapeColor),'role':o.Role,'group':o.AssemblyGroup,'source_classification':o.SourceClassification,'source':o.Source,'note':o.ModelLimit,'bbox_mm':[bb.XMin,bb.YMin,bb.ZMin,bb.XMax,bb.YMax,bb.ZMax],'shape_valid':o.Shape.isValid(),'solids':len(o.Shape.Solids),'facets':mesh.CountFacets})
bb=Part.Compound([o.Shape for o in components if o.Role not in ['keepout','cosmetic']]).BoundBox;meta['dimensions_mm']=[bb.XLength,bb.YLength,bb.ZLength];meta['installed_bounds_mm']=[bb.XMin,bb.YMin,bb.ZMin,bb.XMax,bb.YMax,bb.ZMax];meta['planned_sensor_face_max_Y_mm']=63.67
(B/'reports/build_manifest.json').write_text(json.dumps(meta,indent=2));print('MESH_MANIFEST_READY',flush=True)
Part.export([o for o in components if o.Role not in ['keepout','cosmetic']],str(B/'exports/Companion_REV_E_CaseFree_DRAFT.step'))
print('ASSEMBLY_BUILD_COMPLETE',flush=True)
