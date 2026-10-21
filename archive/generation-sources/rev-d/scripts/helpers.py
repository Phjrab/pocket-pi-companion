import os,uuid,json,math
os.environ['XDG_CONFIG_HOME']='/tmp/kicad-home/config';os.environ['XDG_CACHE_HOME']='/tmp/kicad-home/cache';os.environ['XDG_DATA_HOME']='/tmp/kicad-home/data'
import pcbnew as p
BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def uid(name):return str(uuid.uuid5(uuid.NAMESPACE_DNS,'pi-companion-reva-'+name))
def q(s):return '"'+str(s).replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')+'"'
def mm(v):return p.FromMM(float(v))
def vec(x,y):return p.VECTOR2I(mm(x),mm(y))
def add_text(board,text,x,y,layer=p.F_SilkS,size=.8,angle=0):
 t=p.PCB_TEXT(board);t.SetText(text);t.SetPosition(vec(x,y));t.SetLayer(layer);t.SetTextSize(vec(size,size));t.SetTextThickness(mm(.12));t.SetTextAngle(p.EDA_ANGLE(angle,p.DEGREES_T));board.Add(t);return t
def line(board,x1,y1,x2,y2,layer=p.Edge_Cuts,width=.05):
 s=p.PCB_SHAPE();s.SetShape(p.SHAPE_T_SEGMENT);s.SetStart(vec(x1,y1));s.SetEnd(vec(x2,y2));s.SetLayer(layer);s.SetWidth(mm(width));board.Add(s);return s
def rect(board,x1,y1,x2,y2,layer=p.Dwgs_User,width=.1):
 for a,b,c,d in [(x1,y1,x2,y1),(x2,y1,x2,y2),(x2,y2,x1,y2),(x1,y2,x1,y1)]:line(board,a,b,c,d,layer,width)
def track(board,net,x1,y1,x2,y2,layer=p.F_Cu,width=.25):
 t=p.PCB_TRACK(board);t.SetStart(vec(x1,y1));t.SetEnd(vec(x2,y2));t.SetLayer(layer);t.SetWidth(mm(width));t.SetNet(net);board.Add(t);return t
