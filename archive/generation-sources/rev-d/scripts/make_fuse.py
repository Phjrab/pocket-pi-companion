from helpers import *
f=p.FOOTPRINT(None);f.SetReference('REF**');f.SetValue('FSMD1210_Fuzetec_Recommended');f.SetAttributes(p.FP_SMD);f.SetLibDescription('Fuzetec FSMD1210 VerA5 p4 recommended pattern: 1.00x2.80 pads, 3.00 centers. Exact FSMD110-16-1210R.')
f.SetFPID(p.LIB_ID('Companion','FSMD1210_Fuzetec_Recommended'))
ls=p.LSET();ls.AddLayer(p.F_Cu);ls.AddLayer(p.F_Paste);ls.AddLayer(p.F_Mask)
for n,x in [('1',-1.5),('2',1.5)]:
 a=p.PAD(f);a.SetNumber(n);a.SetAttribute(p.PAD_ATTRIB_SMD);a.SetShape(p.PAD_SHAPE_RECT);a.SetPosition(vec(x,0));a.SetSize(vec(1,2.8));a.SetLayerSet(ls);f.Add(a)
rect(f,-1.6,-1.25,1.6,1.25,p.F_Fab,.1);rect(f,-2.25,-1.65,2.25,1.65,p.F_CrtYd,.05)
m=p.FP_3DMODEL();m.m_Filename='${KIPRJMOD}/models3d/kicad_generic/Fuse_1210_3225Metric.step';f.Models().push_back(m)
p.PCB_IO_MGR.PluginFind(p.PCB_IO_MGR.KICAD_SEXP).FootprintSave(BASE+'/Companion.pretty',f)
