"""REV E amplifier geometry with explicit provenance boundaries.
Official Adafruit 2022 board CAD excludes header/terminal. Those are separate.
"""
import sys
from pathlib import Path
sys.path.insert(0,'/usr/lib/freecad-python3/lib')
import FreeCAD as A,Part
B=Path(__file__).resolve().parents[1]
def box(x,y,z,px,py,pz):return Part.makeBox(x,y,z,A.Vector(px,py,pz))
def cyl(r,h,x,y,z,axis=(0,0,1)):return Part.makeCylinder(r,h,A.Vector(x,y,z),A.Vector(*axis))
def make_amplifier(left=38.8,row_y=50.89,axis_z=1.25):
 mouth=row_y+9.86;rear=mouth+2.54
 source=Part.read(str(B/'reference/adafruit3006/3006_MAX98357.step'))
 def place(sh):
  sh=sh.copy();sh.rotate(A.Vector(),A.Vector(1,0,0),90);sh.translate(A.Vector(left,-rear,axis_z-2.54));return sh
 out={'Amp_PCB':place(source.Solids[0]),'Amp_IC':place(Part.Compound(source.Solids[1:10])),'Amp_Passives':place(Part.Compound(source.Solids[10:]))}
 # 4UCON19963 / Adafruit724 REFERENCE, not proven current green3006 terminal SKU.
 # EagleX1 at(8.89,15.494), R180 gives core x5.29..12.29, y12.094..19.094.
 terminal=box(7,7,8.5,5.29,12.094,1.57)
 terminal=terminal.fuse(box(.4,1.6,5,4.89,13.094,4.0)).fuse(box(.4,1.6,5,12.29,16.494,4.0))
 for x in [7.09,10.59]:
  terminal=terminal.cut(cyl(1.1,2.2,x,15.494,8.1))
  terminal=terminal.cut(box(2.0,2.0,2.4,x-1,17.3,3.1))
 out['Amp_TerminalReference']=place(terminal)
 out['Amp_TerminalMetal']=place(Part.Compound([cyl(.45,4.2,x,15.494,-2.63) for x in [7.09,10.59]]+[cyl(1.0,.5,x,15.494,8.1) for x in [7.09,10.59]]))
 # Full, uncut conservative10mm outward height allocation. Not actual SKU geometry.
 out['Amp_TerminalPlanningMax']=place(box(7.8,7.6,10,4.89,11.794,1.57))
 # Named TSW-107-07-G-S male:2.54collar,5.84 matingpost,2.54 soldertail.
 # Collar centered on socket axis; its lower edge is -.02 at axis1.25 and must be off carrier.
 xs=[left+1.27+i*2.54 for i in range(7)]
 out['Amp_HeaderCollar']=box(17.78,2.54,2.54,left,-rear,axis_z-1.27)
 out['Amp_HeaderPins']=Part.Compound([box(.635,10.92,.635,x-.3175,-rear-2.54,axis_z-.3175) for x in xs])
 # P1542 cut strip: keep a conservative one-pitch end past each outercontact.
 # Drawing body2.50high /8.50deep,0.64x0.40 tails /3.20nominal extension.
 female=box(20.32,8.5,2.5,xs[0]-2.54,-mouth,0)
 for x in xs:female=female.cut(box(.85,2.5,.85,x-.425,-mouth,axis_z-.425))
 # Contacts simplified as continuous bent sections, not a contact-force model.
 tails=[]
 for x in xs:
  tails += [box(.64,.40,4.45,x-.32,-row_y-.2,-3.2),box(.64,1.56,.40,x-.32,-row_y-1.36,axis_z-.2)]
 out['Amp_SocketBody']=female
 out['Amp_SocketTails']=Part.Compound(tails)
 return out,{'leftX':left,'rightX':left+17.78,'rowY':row_y,'mouthY':mouth,'rearPCB_Y':rear,'frontPCB_Y':rear+1.57,'axisZ':axis_z,'boardZmin':axis_z-2.54,'boardZmax':axis_z-2.54+19.05,'collarZmin':axis_z-1.27,'terminalNominalOutwardY':rear+1.57+8.5,'terminalPlanningMaxOutwardY':rear+1.57+10,'socketCutXmin':xs[0]-2.54,'socketCutXmax':xs[-1]+2.54}
