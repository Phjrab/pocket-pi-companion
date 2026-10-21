from helpers import *
import numpy as np, heapq,time
from scipy.ndimage import binary_dilation, distance_transform_edt
B=BASE+'/pi_companion_hat.kicad_pcb';b=p.LoadBoard(B);STEP=.1;NX=901;NY=601;layers=[p.F_Cu,p.In2_Cu,p.B_Cu]
# Grid occupancy is net-coded; continuous copper is conservatively rasterized for clearance.
Y,X=np.mgrid[0:NY,0:NX];XX=X*STEP;YY=Y*STEP
obs=np.zeros((3,NY,NX),dtype=np.int32);hard=np.zeros((NY,NX),dtype=bool)
# Routed copper remains explicit vector segments; masks conservatively prevent crossings.
routepieces=[];pads=[];counts={};netnames={};mount_holes=[]
for f in b.GetFootprints():
 for a in f.Pads():
  x,y=p.ToMM(a.GetPosition().x),p.ToMM(a.GetPosition().y);sx,sy=p.ToMM(a.GetSize().x),p.ToMM(a.GetSize().y)
  ang=a.GetOrientationDegrees();
  if abs(ang%180-90)<.01:sx,sy=sy,sx
  net=a.GetNetCode();netnames[net]=a.GetNetname().lstrip('/');ls=[0,1,2] if a.GetAttribute()!=p.PAD_ATTRIB_SMD else [0 if a.IsOnLayer(p.F_Cu) else 2]
  if a.GetAttribute()==p.PAD_ATTRIB_NPTH:
   r=max(sx,sy)/2+.4
   # Fastener clearance regions, including mounting holes in module footprints.
   r=3.1 if f.GetReference().startswith('H') else 2.0 if f.GetReference().startswith('MP') else max(r,2.1)
   hard|=((XX-x)**2+(YY-y)**2<r*r)
   if f.GetReference().startswith('H'):mount_holes.append((x,y))
   continue
  pads.append(dict(x=x,y=y,sx=sx,sy=sy,net=net,ls=ls,round=a.GetShape()==p.PAD_SHAPE_CIRCLE,ref=f.GetReference(),num=a.GetNumber()))
  if net:counts[net]=counts.get(net,0)+1
hard|=(XX<.85)|(XX>89.15)|(YY<.85)|(YY>59.15)
# Cut rounded-corner copper clearance.
for cx,cy,sel in [(3,3,(XX<3)&(YY<3)),(87,3,(XX>87)&(YY<3)),(3,57,(XX<3)&(YY>57)),(87,57,(XX>87)&(YY>57))]:hard|=sel&((XX-cx)**2+(YY-cy)**2>(2.15)**2)
def segment_mask(x1,y1,x2,y2,r):
 minx=max(0,int((min(x1,x2)-r)/STEP)-1);maxx=min(NX,int((max(x1,x2)+r)/STEP)+2);miny=max(0,int((min(y1,y2)-r)/STEP)-1);maxy=min(NY,int((max(y1,y2)+r)/STEP)+2)
 xx=XX[miny:maxy,minx:maxx];yy=YY[miny:maxy,minx:maxx];dx=x2-x1;dy=y2-y1;den=dx*dx+dy*dy
 t=np.clip(((xx-x1)*dx+(yy-y1)*dy)/den,0,1) if den else 0
 m=(xx-(x1+t*dx))**2+(yy-(y1+t*dy))**2<=r*r
 return (slice(miny,maxy),slice(minx,maxx)),m
def masks(net,width):
 blocked=np.stack([hard.copy(),hard.copy(),hard.copy()]);via_block=hard.copy();clr=.24
 via_radius=.5 if width>=.5 else .325
 for hx,hy in mount_holes:
  wm=(XX-hx)**2+(YY-hy)**2<(3.1+width/2+.1)**2
  for zz in range(3):blocked[zz]|=wm
  via_block|=(XX-hx)**2+(YY-hy)**2<(3.1+via_radius+.1)**2
 for a in pads:
  if a['net']==net:continue
  r=width/2+clr
  if a['round']:m=(XX-a['x'])**2+(YY-a['y'])**2<(a['sx']/2+r)**2
  else:m=(abs(XX-a['x'])<a['sx']/2+r)&(abs(YY-a['y'])<a['sy']/2+r)
  for z in a['ls']:blocked[z]|=m
 for pn,x1,y1,x2,y2,z,w in routepieces:
  if pn==net:continue
  sl,m=segment_mask(x1,y1,x2,y2,(width+w)/2+clr);blocked[z][sl]|=m
 # A via must clear all copper on both routed layers and avoid all pad drilling (even same net).
 via_block|=blocked[0]|blocked[1]|blocked[2]
 extra=max(0,via_radius-width/2)+.15
 if extra:via_block=distance_transform_edt(~via_block)*STEP<=extra
 for a in pads:via_block|=(abs(XX-a['x'])<a['sx']/2+.4)&(abs(YY-a['y'])<a['sy']/2+.4)
 return blocked,via_block
def node(a,z=None):return (a['ls'][0] if z is None else z,int(round(a['y']/STEP)),int(round(a['x']/STEP)))
dirs=[(0,1,1),(1,0,1),(0,-1,1),(-1,0,1),(1,1,1.414),(1,-1,1.414),(-1,1,1.414),(-1,-1,1.414)]
def astar(starts,goals,blocked,vb):
 goals=set(goals);gpos=np.array([[y,x] for z,y,x in goals]);gl={z for z,y,x in goals}
 def h(n):
  z,y,x=n;d=np.abs(gpos-[y,x]);mi=d.min(axis=1);ma=d.max(axis=1);return float(np.min(ma+.414*mi))+(0 if z in gl else 8)
 dist={n:0 for n in starts};prev={};heap=[];seq=0
 for n in starts:heapq.heappush(heap,(h(n),0,seq,n));seq+=1
 visits=0
 while heap:
  _,g,_,n=heapq.heappop(heap)
  if g!=dist.get(n):continue
  if n in goals:
   out=[n]
   while n in prev:n=prev[n];out.append(n)
   return out[::-1],visits
  z,y,x=n;visits+=1
  if visits>500000:return None,visits
  for dy,dx,c in dirs:
   yy=y+dy;xx=x+dx
   if not(0<=yy<NY and 0<=xx<NX) or blocked[z,yy,xx]:continue
   if dy and dx and (blocked[z,y,xx] or blocked[z,yy,x]):continue
   nn=(z,yy,xx);ng=g+c+(0.02 if (z==0 and dy) or (z==1 and dx) else 0)
   if ng<dist.get(nn,1e9):dist[nn]=ng;prev[nn]=n;heapq.heappush(heap,(ng+h(nn),ng,seq,nn));seq+=1
  if not vb[y,x]:
   for zz in range(3):
    if zz==z or blocked[zz,y,x]:continue
    nn=(zz,y,x);ng=g+12
    if ng<dist.get(nn,1e9):dist[nn]=ng;prev[nn]=n;heapq.heappush(heap,(ng+h(nn),ng,seq,nn));seq+=1
 return None,visits
def add_seg(net,a,c,width):
 if abs(a[1]-c[1])+abs(a[2]-c[2])<1e-8:return
 track(b,b.FindNet(net),a[2],a[1],c[2],c[1],layers[a[0]],width);routepieces.append((net,a[2],a[1],c[2],c[1],a[0],width))
def add_path(net,path,start,end,width):
 # Connect exact pad center to conservative snapped grid center.
 points=[(path[0][0],start['y'],start['x'])]+[(z,y*STEP,x*STEP) for z,y,x in path]+[(path[-1][0],end['y'],end['x'])]
 anchor=points[0];last=points[0];lastdir=None
 for cur in points[1:]:
  if cur[0]!=last[0]:
   add_seg(net,anchor,last,width);v=p.PCB_VIA(b);v.SetPosition(vec(cur[2],cur[1]));v.SetWidth(p.F_Cu,mm(1.0 if width>=.5 else .65));v.SetDrill(mm(.5 if width>=.5 else .3));v.SetViaType(p.VIATYPE_THROUGH);v.SetLayerPair(p.F_Cu,p.B_Cu);v.SetNet(b.FindNet(net));b.Add(v)
   routepieces.extend([(net,cur[2],cur[1],cur[2],cur[1],z,(1.0 if width>=.5 else .65)) for z in [0,1,2]]);anchor=cur;last=cur;lastdir=None;continue
  d=(round(cur[1]-last[1],7),round(cur[2]-last[2],7));mag=math.hypot(*d);d=(round(d[0]/mag,4),round(d[1]/mag,4)) if mag else lastdir
  if lastdir is not None and d!=lastdir:add_seg(net,anchor,last,width);anchor=last
  lastdir=d;last=cur
 add_seg(net,anchor,last,width)
# Explicit short GPIO-header escape: 0.35mm only through 2.54mm PTH grid.
# Both incoming5V pins share a1mm link; trunk resumes1mm beyond dense header.
net=next(n for n,s in netnames.items() if s=='+5V')
for a,c,w in [((8.37,2.23),(10.91,2.23),1.0),((10.91,2.23),(12.18,2.23),.35),((12.18,2.23),(12.18,6.1),.35),((12.18,6.1),(15.5,6.1),.35),((15.5,6.1),(15.5,7.2),.35),((15.5,7.2),(18.5,10.2),1.0),((18.5,10.2),(18.5,11),1.0)]:
 track(b,b.FindNet(net),*a,*c,p.F_Cu,w);routepieces.append((net,*a,*c,0,w))
# Route local short nets first, then shared clocks/data, then supplies.
priority=['AMP_5V','+3V3','AMP_EN_GATE','AMP_MUTE_GATE','LED_A','AMP_SD','LCD_BL_LOGIC','LCD_VCC','LCD_LED','I2S_BCLK','I2S_LRCLK','I2S_MIC','I2S_SPK','SPI_SCLK','SPI_MOSI','SPI_MISO','LCD_CS','LCD_DC','LCD_RESET','LCD_BL','I2C_SDA','I2C_SCL','ACCEL_INT','KEY_PTT','KEY_BACK','KEY_MENU','KEY_PTT_EXT','KEY_BACK_EXT','KEY_MENU_EXT','LCD_SDO_OPTION','STATUS_GPIO','AMP_ENABLE','TOUCH_CS','TOUCH_IRQ','GND']
report=[];failures=[]
for name in priority:
 net=next((n for n,s in netnames.items() if s==name),None)
 if net is None:continue
 pp=[a for a in pads if a['net']==net];width=1.0 if name in ['+5V','AMP_5V'] else (.6 if name in ['+3V3','LCD_VCC'] else (.5 if name=='GND' else .2))
 plane=name=='GND'
 if plane:
  # Short local ground vias to In1 plane rather than long daisy-chain tracks.
  for a in [a for a in pp if len(a['ls'])==1]:
   blocked,vb=masks(net,width);start=node(a);z,yy,xx=start
   cand=[]
   for dy in range(-40,41):
    for dx in range(-40,41):
     y,x=yy+dy,xx+dx
     if 0<=y<NY and 0<=x<NX and not vb[y,x] and not blocked[z,y,x]:cand.append((dx*dx+dy*dy,(z,y,x)))
   cand.sort();goals=[n for d,n in cand[:40]]
   path,vis=astar([start],goals,blocked,vb) if goals and not blocked[start] else (None,0)
   if path:
    zz,y,x=path[-1];end=dict(x=x*STEP,y=y*STEP);path.append(((zz+1)%3,y,x));add_path(net,path,a,end,width);report.append(dict(net=name,source=a['ref']+'.'+a['num'],target='LOCAL_GND_VIA',grid_steps=len(path),visited=vis));print(name,a['ref']+'.'+a['num'],'-> LOCAL VIA',flush=True)
   else:failures.append(dict(net=name,pads=[a['ref']+'.'+a['num']]));print('FAILED local ground',a,flush=True)
  continue
 else:connected=pp[:1];remaining=pp[1:]
 while remaining:
  pairs=sorted(((abs(a['x']-c['x'])+abs(a['y']-c['y']),i,a,c) for i,a in enumerate(remaining) for c in connected),key=lambda x:x[0]);found=False
  blocked,vb=masks(net,width)
  for _,i,a,c in pairs[:max(10,len(remaining))]:
   starts=[node(a,z) for z in a['ls']];goals=[node(c,z) for z in c['ls']]
   # Endpoint grid nodes are inside the legal own-net pad; never override unrelated obstacles beyond center.
   if any(blocked[n] for n in starts+goals):continue
   path,vis=astar(starts,goals,blocked,vb)
   if path:
    add_path(net,path,a,c,width);remaining.pop(i);connected.append(a);report.append(dict(net=name,source=a['ref']+'.'+a['num'],target=c['ref']+'.'+c['num'],grid_steps=len(path),visited=vis));print(name,a['ref']+'.'+a['num'],'->',c['ref']+'.'+c['num'],len(path),flush=True);found=True;break
  if not found:
   failures.append(dict(net=name,pads=[a['ref']+'.'+a['num'] for a in remaining]));print('FAILED',failures[-1],flush=True);break
# Dedicated inner planes. Connectivity comes through plated pads/vias, not merely visual pours.
for name,layer in [('GND',p.In1_Cu)]:
 z=p.ZONE(b);z.SetLayer(layer);z.SetNet(b.FindNet(next(n for n,s in netnames.items() if s==name)));z.SetLocalClearance(mm(.25));z.SetThermalReliefGap(mm(.3));z.SetThermalReliefSpokeWidth(mm(.3));z.SetPadConnection(p.ZONE_CONNECTION_FULL);poly=z.Outline();poly.NewOutline()
 for x,y in [(0.5,.5),(89.5,.5),(89.5,59.5),(.5,59.5)]:poly.Append(mm(x),mm(y))
 b.Add(z)
seen_vias=set()
for it in list(b.GetTracks()):
 if isinstance(it,p.PCB_VIA):
  key=(it.GetPosition().x,it.GetPosition().y,it.GetNetCode())
  if key in seen_vias:b.Remove(it)
  else:seen_vias.add(key)
filler=p.ZONE_FILLER(b);filler.Fill(b.Zones());b.BuildConnectivity();p.SaveBoard(B,b)
json.dump(dict(routes=report,failed=failures,tracks=len(list(b.GetTracks())),routing_grid_mm=STEP,signal_width_mm=.2,power_width_mm=1.0,clearance_mm=.2,signal_via_diameter_mm=.65,signal_via_drill_mm=.3,power_ground_via_diameter_mm=1.0,power_ground_via_drill_mm=.5),open(BASE+'/reports/routing.json','w'),indent=2)
print('DONE',len(report),'routes',len(failures),'failures',flush=True)
