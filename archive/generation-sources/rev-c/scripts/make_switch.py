from helpers import *
f=p.FOOTPRINT(None);f.SetReference('SW');f.SetValue('ITS1105V CANDIDATE');f.SetAttributes(p.FP_THROUGH_HOLE)
f.SetFPID(p.LIB_ID('Companion','ITS1105V_Side_Candidate'));f.SetLibDescription('Conditional side-actuated ILOSAM ITS1105V drawing. Seller DeviceMart2215 maker mismatch. Verify purchased switch before manufacture. ActuatorfrontX=-0.75, press+X; anchors unconnected.')
f.Reference().SetPosition(vec(3.2,-4.6));f.Value().SetPosition(vec(3.2,4.6))
for num,x,y,drill,size in [('1',2.4,-2.25,1.0,1.8),('2',2.4,2.25,1.0,1.8),('',4.9,-3.5,1.3,2.1),('',4.9,3.5,1.3,2.1)]:
 a=p.PAD(f);a.SetNumber(num);a.SetPosition(vec(x,y));a.SetSize(vec(size,size));a.SetDrillSize(vec(drill,drill));a.SetAttribute(p.PAD_ATTRIB_PTH);a.SetShape(p.PAD_SHAPE_CIRCLE);ls=p.LSET.AllCuMask();ls.AddLayer(p.F_Mask);ls.AddLayer(p.B_Mask);a.SetLayerSet(ls);f.Add(a)
# Body and bracket envelope, not merely plastic case depth.
rect(f,-.75,-3.55,6.4,3.55,p.F_Fab,.1)
rect(f,-1.05,-4.85,6.7,4.85,p.F_CrtYd,.05)
line(f,-.75,-1.5,-.75,1.5,p.F_Fab,.15);line(f,-.75,0,.25,0,p.F_Fab,.15)
p.PCB_IO_MGR.PluginFind(p.PCB_IO_MGR.KICAD_SEXP).FootprintSave(BASE+'/Companion.pretty',f)
# FootprintSave uses existingFPID itemname; rename when absent.
import glob
for fn in glob.glob(BASE+'/Companion.pretty/*.kicad_mod'):
 if not fn.endswith('ITS1105V_Side_Candidate.kicad_mod'):
  txt=open(fn).read();os.unlink(fn);open(BASE+'/Companion.pretty/ITS1105V_Side_Candidate.kicad_mod','w').write(txt.replace('(footprint ""','(footprint "ITS1105V_Side_Candidate"',1))
print(os.listdir(BASE+'/Companion.pretty'))
