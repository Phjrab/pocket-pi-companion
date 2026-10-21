#!/usr/bin/env python3
"""REV E case-free assembly, rendered only from its actual exported CAD meshes.
Opaque deterministic orthographic z-buffer. No generative imagery or invented
hardware. Exploded parts are translated in Z only. Sections use FreeCAD BREP CSG.
"""
from pathlib import Path
import hashlib, json, os, struct, subprocess, sys, time, ctypes
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'renders'
OUT.mkdir(exist_ok=True)
MANIFEST_PATH = ROOT/'reports/build_manifest.json'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def source_file(manifest):
    specified = manifest.get('source_fcstd', manifest.get('fcstd'))
    if isinstance(specified, str) and (ROOT/specified).exists(): return ROOT/specified
    found = list(ROOT.glob('*.FCStd'))
    if len(found) != 1: raise RuntimeError('Need one authoritative native FCStd source, or source_fcstd in manifest.')
    return found[0]

def records(manifest):
    return manifest.get('components', manifest.get('parts',[]) + manifest.get('references',[]))

def mesh_path(info):
    name = info.get('assembly_mesh') or info.get('mesh') or info.get('stl')
    if not name: return None
    path = Path(name)
    if path.is_absolute(): return path
    for option in (ROOT/path, ROOT/'exports'/path, ROOT/'meshes'/path):
        if option.exists(): return option
    raise FileNotFoundError(name)

def skipped(info):
    return info.get('role') in ('keepout','clearance','construction') or info.get('render') is False

if '--section-only' in sys.argv:
    sys.path.insert(0,'/usr/lib/freecad-python3/lib')
    import FreeCAD as App, Part, MeshPart
    m = json.loads(MANIFEST_PATH.read_text())
    native = source_file(m)
    section_manifest_sha = sha(MANIFEST_PATH)
    section_native_sha = sha(native)
    doc = App.openDocument(str(native))
    target = OUT/'sections'
    target.mkdir(exist_ok=True)
    specs = m.get('render_sections', [
        {'name':'lcd_connector','axis':'X','at':5.2,'retain':'upper','label':'X = 5.2 mm · Through direct J2 socket row','notes':['Female contacts face up; LCD male pins face down.','Exact socket / clone-module fit is unverified.']},
        {'name':'lcd_support_usb_lan','axis':'X','at':86.2,'retain':'upper','label':'X = 86.2 mm · Through two right LCD mounting posts','notes':['12 mm supports attach LCD to carrier PCB.','No shell, tray or case-mounted support.']}])
    result = []
    for spec in specs:
        axis = spec.get('axis','Y').upper(); at = float(spec['at'])
        lo=[-200.,-200.,-200.]; hi=[400.,400.,400.]; k='XYZ'.index(axis)
        if spec.get('thickness'):
            lo[k]=at-float(spec['thickness'])/2;hi[k]=at+float(spec['thickness'])/2
        elif spec.get('retain','upper')=='lower': hi[k]=at
        else: lo[k]=at
        box=Part.makeBox(*(hi[j]-lo[j] for j in range(3)), App.Vector(*lo))
        for info in records(m):
            if skipped(info): continue
            obj=doc.getObject(info.get('object',info.get('object_name','')))
            if obj is None or not hasattr(obj,'Shape'): continue
            bb0=obj.Shape.BoundBox
            lower0=[bb0.XMin,bb0.YMin,bb0.ZMin];upper0=[bb0.XMax,bb0.YMax,bb0.ZMax]
            if any(upper0[j]<lo[j] or lower0[j]>hi[j] for j in range(3)):continue
            shape=obj.Shape.common(box)
            if shape.isNull() or shape.Area < 1e-8: continue
            name=spec['name']+'_'+obj.Name+'.stl'
            MeshPart.meshFromShape(Shape=shape,LinearDeflection=.07,AngularDeflection=.18,Relative=False).write(str(target/name))
            bb=shape.BoundBox
            result.append({'cut':spec['name'],'name':info.get('name',obj.Label),'source_object':obj.Name,
                'mesh':name,'color':info.get('color',[.6,.6,.6]),'valid':shape.isValid(),'volume_mm3':shape.Volume,
                'area_mm2':shape.Area,'shape_type':shape.ShapeType,'solid_count':len(shape.Solids),
                'bbox_mm':[bb.XMin,bb.XMax,bb.YMin,bb.YMax,bb.ZMin,bb.ZMax]})
    if sha(MANIFEST_PATH) != section_manifest_sha or sha(native) != section_native_sha:
        raise RuntimeError('Native CAD or manifest changed during section generation; refusing mixed-build section binding.')
    report={'method':'FreeCAD Part.Shape.common with exact manifest section slabs (or requested halfspace); actual planar cut faces retained',
            'source_fcstd':native.name,'source_fcstd_sha256':section_native_sha, 'source_manifest_sha256':section_manifest_sha,
            'section_specs':specs,'meshes':result}
    (target/'sections.json').write_text(json.dumps(report,indent=2))
    print('SECTION_MESHES_COMPLETE',len(result),flush=True)
    sys.exit(0)

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy.ndimage import maximum_filter

# The pixel kernel is compiled locally from this small self-contained source.
# It accelerates the exact same barycentric z-buffer, WITHOUT mesh decimation.
C_KERNEL = r"""
#include <cmath>
#include <cstdint>
#include <algorithm>
extern "C" void draw_triangles(int n, const int64_t *inds, const double *p,
 const uint8_t *colors, float *depth, uint8_t *rgb, int16_t *ids,
 int width, int height, int id) {
 for(int ni=0; ni<n; ++ni){
  const int64_t k=inds[ni]; const double *a=p+9*k, *b=a+3, *c=a+6;
  int xmin=std::max(0,(int)std::floor(std::min(a[0],std::min(b[0],c[0]))));
  int xmax=std::min(width-1,(int)std::ceil(std::max(a[0],std::max(b[0],c[0]))));
  int ymin=std::max(0,(int)std::floor(std::min(a[1],std::min(b[1],c[1]))));
  int ymax=std::min(height-1,(int)std::ceil(std::max(a[1],std::max(b[1],c[1]))));
  double den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1]);
  if(std::abs(den)<1e-9)continue;
  for(int y=ymin;y<=ymax;++y)for(int x=xmin;x<=xmax;++x){
   const double xx=x+.5,yy=y+.5;
   double u=((b[1]-c[1])*(xx-c[0])+(c[0]-b[0])*(yy-c[1]))/den;
   double v=((c[1]-a[1])*(xx-c[0])+(a[0]-c[0])*(yy-c[1]))/den;
   double w=1-u-v,z=u*a[2]+v*b[2]+w*c[2];
   const int off=y*width+x;
   if(u>=-1e-5 && v>=-1e-5 && w>=-1e-5 && z>depth[off]){
    depth[off]=(float)z; ids[off]=(int16_t)id;
    rgb[off*3]=colors[k*3];rgb[off*3+1]=colors[k*3+1];rgb[off*3+2]=colors[k*3+2];
   }
  }
 }
}
"""
cache=OUT/'cache';cache.mkdir(exist_ok=True)
kernel_source=cache/'raster_kernel.cpp';kernel_library=cache/'raster_kernel.so'
if not kernel_library.exists() or not kernel_source.exists() or kernel_source.read_text()!=C_KERNEL:
    kernel_source.write_text(C_KERNEL)
    subprocess.run(['g++','-O3','-shared','-fPIC',str(kernel_source),'-o',str(kernel_library)],check=True)
_KERNEL=ctypes.CDLL(str(kernel_library));_DRAW=_KERNEL.draw_triangles
_DRAW.argtypes=[ctypes.c_int]+[ctypes.c_void_p]*6+[ctypes.c_int]*3
_DRAW.restype=None

M = json.loads(MANIFEST_PATH.read_text())
if not str(M.get('revision','')).startswith('E'):raise RuntimeError('Refusing to render a non-REV E build manifest.')
MANIFEST_SNAPSHOT_SHA256 = sha(MANIFEST_PATH)
RENDER_SCRIPT_SNAPSHOT_SHA256 = sha(Path(__file__).resolve())
NATIVE = source_file(M)
NATIVE_SNAPSHOT_SHA256 = sha(NATIVE)
SOURCE_MESH_HASHES={}
W,H=2400,1800
WHITE=(238,244,248); MUTED=(152,171,187); TEAL=(88,214,191); GOLD=(245,191,101)
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
F={n:ImageFont.truetype(FONT,n) for n in (20,22,23,25,27,28,30,32,36,44,58,66)}
B={n:ImageFont.truetype(BOLD,n) for n in (22,23,25,27,28,30,32,36,44,58,66)}

def read_stl(path):
    raw=path.read_bytes(); SOURCE_MESH_HASHES[str(path.relative_to(ROOT))]=hashlib.sha256(raw).hexdigest()
    count=struct.unpack_from('<I',raw,80)[0]
    if len(raw) == 84+50*count:
        dtype=np.dtype([('n','<f4',(3,)),('v','<f4',(3,3)),('a','<u2')])
        return np.frombuffer(raw,dtype=dtype,count=count,offset=84)['v'].astype(np.float64)
    import re
    vals=[list(map(float,x)) for x in re.findall(r'vertex\s+([-+eE.\d]+)\s+([-+eE.\d]+)\s+([-+eE.\d]+)',raw.decode())]
    return np.array(vals).reshape(-1,3,3)

ITEMS=[]
for n,info in enumerate(records(M)):
    if skipped(info): continue
    path=mesh_path(info)
    if path is None: continue
    mesh=read_stl(path)
    if not mesh.size: continue
    color=np.array(info.get('color',[.55,.6,.65])[:3],float)
    if color.max()>1: color/=255
    ITEMS.append({'mesh':mesh,'color':color,'source':str(path.relative_to(ROOT)),
        'name':info.get('name',info.get('object',f'part_{n}')), 'object':info.get('object',''),
        'group':info.get('group',info.get('layer',info.get('role',''))), 'info':info,'shift':[0,0,0]})

EXPECTED_AMP_OBJECTS={'Amp_PCB','Amp_IC','Amp_Passives','Amp_TerminalReference','Amp_TerminalMetal','Amp_HeaderCollar','Amp_HeaderPins','Amp_SocketBody','Amp_SocketTails'}
if not EXPECTED_AMP_OBJECTS.issubset({it['object'] for it in ITEMS}):
    raise RuntimeError('REV E amplifier mesh set is incomplete: '+str(sorted(EXPECTED_AMP_OBJECTS-{it['object'] for it in ITEMS})))
if any(it['object']=='Amp_TerminalPlanningMax' for it in ITEMS):
    raise RuntimeError('Terminal planning keepout must be excluded from installed renders.')

def translated(it,z): return {**it,'mesh':it['mesh']+np.array([0,0,z]),'shift':[0,0,z]}

def bounds(it): return np.stack([it['mesh'].min(axis=(0,1)),it['mesh'].max(axis=(0,1))])

def find_item(*tokens):
    for token in tokens:
        found=[it for it in ITEMS if token.lower() in (it['name']+' '+it['object']).lower()]
        if found:return found[0]
    return None

def center(it,top=False):
    bb=bounds(it); c=bb.mean(axis=0)
    if top:c[2]=bb[1,2]
    return c

def canvas(title,sub,num):
    yy=np.linspace(0,1,H)[:,None,None]
    arr=np.tile((np.array([21,33,47])[None,None,:]*(1-yy)+np.array([10,18,27])[None,None,:]*yy).astype(np.uint8),(1,W,1))
    im=Image.fromarray(arr)
    d=ImageDraw.Draw(im)
    d.text((100,66),'COMPANION  /  REV E  /  CASE-FREE',font=B[25],fill=TEAL)
    d.text((100,121),title,font=B[66],fill=WHITE)
    d.text((103,216),sub,font=F[28],fill=MUTED)
    d.rounded_rectangle((2020,63,2295,127),radius=14,fill=(31,48,65),outline=(60,86,107),width=2)
    d.text((2047,83),f'FREECAD  /  {num}',font=B[23],fill=WHITE)
    d.line((100,1585,2300,1585),fill=(55,77,96),width=2)
    d.text((100,1622),'DRAFT · HARDWARE / TERMINAL ID CONDITIONAL · NOT PHYSICAL FIT APPROVAL',font=B[27],fill=GOLD)
    d.text((100,1671),'Pi: official STEP  |  Amp board / parts: Adafruit 2022 STEP  |  Speaker terminal: drawing-derived reference',font=F[25],fill=MUTED)
    d.text((100,1711),'Sockets: generic · LCD / keys: drawing-derived · Sensors: estimates · No speaker / cooler / enclosure modeled',font=F[23],fill=MUTED)
    return im

def renderer(im,items,view,rect,padding=.055,worldup=(0.,1.,0.)):
    start=time.monotonic()
    view=np.asarray(view,dtype=float);view/=np.linalg.norm(view)
    worldup=np.asarray(worldup,dtype=float)
    right=np.cross(worldup,view);right/=np.linalg.norm(right)
    up=np.cross(view,right);up/=np.linalg.norm(up)
    rot=np.array([right,up,view])
    pp=np.concatenate([it['mesh'] for it in items])@rot.T
    lo,hi=pp.min(axis=(0,1)),pp.max(axis=(0,1))
    x0,y0,x1,y1=rect;scale=min((x1-x0)/(hi[0]-lo[0]),(y1-y0)/(hi[1]-lo[1]))*(1-2*padding)
    mid=(lo+hi)/2;cx=(x0+x1)/2;cy=(y0+y1)/2
    def project(point):
        pp=np.asarray(point)@rot.T
        return cx+(pp[0]-mid[0])*scale,cy-(pp[1]-mid[1])*scale
    rgb=np.zeros((H,W,3),np.uint8);depth=np.full((H,W),-np.inf,np.float32);objid=np.full((H,W),-1,np.int16)
    light=np.array([.7,-.6,1.8 if view[2]>=0 else -1.8]);light/=np.linalg.norm(light)
    fill=np.array([1.,.5,.6 if view[2]>=0 else -.6]);fill/=np.linalg.norm(fill)
    for idx,it in enumerate(items):
        mesh=it['mesh'];p=mesh@rot.T
        projected=np.empty_like(p);projected[:,:,0]=cx+(p[:,:,0]-mid[0])*scale;projected[:,:,1]=cy-(p[:,:,1]-mid[1])*scale;projected[:,:,2]=p[:,:,2]
        norms=np.cross(mesh[:,1]-mesh[:,0],mesh[:,2]-mesh[:,0]);norms/=np.maximum(np.linalg.norm(norms,axis=1)[:,None],1e-12)
        shade=.48+.40*np.maximum(0,norms@light)+.12*np.maximum(0,norms@fill)
        cols=np.clip(255*(it['color']**.8)[None,:]*shade[:,None]+4,0,255).astype(np.uint8)
        visible=np.nonzero(norms@view>=-1e-7)[0]
        visible=np.ascontiguousarray(visible,dtype=np.int64)
        projected=np.ascontiguousarray(projected,dtype=np.float64)
        cols=np.ascontiguousarray(cols,dtype=np.uint8)
        _DRAW(len(visible),visible.ctypes.data,projected.ctypes.data,cols.ctypes.data,
              depth.ctypes.data,rgb.ctypes.data,objid.ctypes.data,W,H,idx)
    mask=np.isfinite(depth);zfill=np.where(mask,depth,-1e5);local=maximum_filter(zfill,size=11)
    ao=np.where(mask,np.clip(1-.035*np.maximum(0,local-zfill),.74,1),1);rgb=(rgb*ao[:,:,None]).astype(np.uint8)
    shadow=Image.fromarray((mask*125).astype(np.uint8),'L').filter(ImageFilter.GaussianBlur(25))
    shift=Image.new('L',(W,H));shift.paste(shadow,(20,25));im.paste((2,7,12),(0,0,W,H),shift)
    im.paste(Image.fromarray(rgb),(0,0),Image.fromarray((mask*255).astype(np.uint8),'L'))
    pts=np.argwhere(mask);bbox=[int(pts[:,1].min()),int(pts[:,0].min()),int(pts[:,1].max()),int(pts[:,0].max())]
    return project,{'pixel_bounds':bbox,'viewport':list(rect),'clipped':bool(bbox[0]==0 or bbox[1]==0 or bbox[2]==W-1 or bbox[3]==H-1),
        'meshes':[{'source':it['source'],'translation_mm':it['shift']} for it in items],
        'visible_pixels_by_mesh':{it['source']:int((objid==j).sum()) for j,it in enumerate(items)},
        'view_vector':view.tolist(),'world_up':worldup.tolist(),'render_seconds':round(time.monotonic()-start,2)}

def note(im,x,y,lines,color=MUTED):
    d=ImageDraw.Draw(im)
    for i,line in enumerate(lines):d.text((x,y+36*i),line,font=F[23],fill=color)

def callout(im,project,point,xy,title,details=(),color=TEAL,side='left'):
    d=ImageDraw.Draw(im);x,y=xy
    d.text((x,y),title,font=B[25],fill=WHITE)
    if isinstance(details,str):details=[details]
    for i,line in enumerate(details):d.text((x,y+37+31*i),line,font=F[22],fill=MUTED)
    width=max([d.textlength(title,font=B[25])]+[d.textlength(line,font=F[22]) for line in details])
    target=project(point)
    anchor=(x+width+16 if side=='left' else x-16,y+18)
    elbow=(anchor[0]+(28 if side=='left' else -28),anchor[1])
    d.line([anchor,elbow,target],fill=color,width=2);r=5;d.ellipse((target[0]-r,target[1]-r,target[0]+r,target[1]+r),fill=color)

def maybe_callout(im,p,tokens,xy,title,details,side='left',top=True):
    obj=find_item(*tokens)
    if obj:callout(im,p,center(obj,top=top),xy,title,details,side=side)

def dimension(im,p,a,b,label,offset=(0,0),textoff=(0,0)):
    d=ImageDraw.Draw(im);aa=np.array(p(a));bb=np.array(p(b));v=bb-aa;v/=np.linalg.norm(v);off=np.array(offset);p1=aa+off;p2=bb+off
    d.line([tuple(aa),tuple(p1)],fill=MUTED,width=2);d.line([tuple(bb),tuple(p2)],fill=MUTED,width=2);d.line([tuple(p1),tuple(p2)],fill=TEAL,width=2)
    normal=np.array([-v[1],v[0]])
    for pt,s in [(p1,1),(p2,-1)]:d.polygon([tuple(pt),tuple(pt+s*v*13+normal*5),tuple(pt+s*v*13-normal*5)],fill=TEAL)
    d.text(tuple((p1+p2)/2+np.array(textoff)),label,font=B[23],fill=WHITE)

RESULTS={}
def report():
    data={'renderer':'CPU orthographic z-buffer from actual exported CAD STL meshes; opaque surfaces; deterministic lighting',
        'display_mesh_decimation':'none; original exported triangles retained; locally compiled C++ barycentric pixel kernel', 'renderer_script_sha256':RENDER_SCRIPT_SNAPSHOT_SHA256, 'canvas_px':[W,H],'source_manifest':str(MANIFEST_PATH.relative_to(ROOT)),'source_manifest_sha256':MANIFEST_SNAPSHOT_SHA256,
        'source_fcstd':NATIVE.name,'source_fcstd_sha256':NATIVE_SNAPSHOT_SHA256,'source_mesh_sha256':SOURCE_MESH_HASHES,
        'rendered_png_sha256':{name:sha(OUT/name) for name in RESULTS},
        'amplifier_reference_status':{'module':'Adafruit #3006 selected','board_components':'Official Adafruit 2022 STEP','terminal':'Separate drawing-derived reference using Adafruit 724 / 4UCON 19963; exact current #3006 terminal not verified','speaker':'Not selected or modeled','contact_engagement':'Unresolved','retention':'Unresolved','nominal_full_y_envelope_mm':73.36,'hidden_planning_y_envelope_mm':74.86},
        'warnings':['Case-free REV E; previous enclosure not included','No physical fit test',
                    'Connector engagement and board spacing remain conditional on exact selected hardware',
                    'Official Pi STEP is distinct from generic KiCad packages and nominal drawing/envelope references',
                    'Adafruit #3006 amplifier is selected; official 2022 STEP includes its board and components, not the current pre-soldered terminal',
                    'Green terminal is a drawing-derived reference using Adafruit 724 / 4UCON 19963; exact current terminal identity is unverified',
                    'Amplifier connector contact engagement and mechanical retention are unresolved; no speaker or speaker wire is modeled',
                    'Sensor module geometry and front-package allowance are estimates, not exact vendor CAD',
                    'Active Cooler exact CAD unavailable; nominal keepout omitted from installed views',
                    'GPIO 25 mm extender and retention hardware remain unresolved; absent geometry is not fitted hardware',
                    'Exploded illustration changes only Z; it is not an assembly clearance certification'],
        'views':RESULTS,
        'installed_mesh_count':len(ITEMS), 'original_triangle_count':sum(len(it['mesh']) for it in ITEMS),
        'excluded_components':[{'object':c.get('object'),'role':c.get('role')} for c in records(M) if skipped(c)],
        'source_files_unchanged_during_render':{'manifest':sha(MANIFEST_PATH)==MANIFEST_SNAPSHOT_SHA256,'fcstd':sha(NATIVE)==NATIVE_SNAPSHOT_SHA256,
          'all_loaded_meshes':all(sha(ROOT/name)==expected for name,expected in SOURCE_MESH_HASHES.items()),
          'renderer_script':sha(Path(__file__).resolve())==RENDER_SCRIPT_SNAPSHOT_SHA256}}
    if 'SECTIONS' in globals():data['section_generation']=SECTIONS
    if 'SUPPORT_REPORT' in globals():
        data['support_clearance_report']={'path':'reports/lcd_support_ports.json','sha256':SUPPORT_REPORT_SHA,'unchanged_during_render':sha(SUPPORT_REPORT_PATH)==SUPPORT_REPORT_SHA,'status':SUPPORT_REPORT['status'],'bound_native_fcstd_sha256':SUPPORT_REPORT.get('native_fcstd_sha256')}
    data['nominal_geometry_dimensions_mm']=M.get('dimensions_mm')
    data['pi_top_to_carrier_bottom_mm']=M['params']['PiCarrierGap']
    (ROOT/'reports').mkdir(exist_ok=True)
    (ROOT/'reports/render_validation.json').write_text(json.dumps(data,indent=2))

def save(im,name,r):
    im.save(OUT/name);RESULTS[name]=r;report();print('RENDERED',str(OUT/name),flush=True)

def render_hero():
    # 01. Front/right side shows the side-actuated keys and outward sensor faces.
    im=canvas('Selected amplifier. Case-free layout.',
              '90 × 60 mm carrier · Upright microphone / Adafruit #3006 / light sensor · PCB-soldered right-side keys','01')
    p,r=renderer(im,ITEMS,[1.15,-1.45,1.65],(390,350,2010,1430),.045,worldup=(0,0,1))
    callout(im,p,[50,-30,44.2],(100,340),'DIRECT-MATING LCD',
            ['86 × 50 mm drawing-derived board','12 mm rear gap remains conditional'])
    callout(im,p,[90.75,-32.5,30.6],(1850,580),'RIGHT-SIDE KEYS',
            ['Actuator faces +X','Press inward −X'],side='right')
    callout(im,p,[28.0,-61.37,35],(100,1190),'UPRIGHT MICROPHONE',
            ['Acoustic face points outward','Estimated board / header geometry'])
    maybe_callout(im,p,('Amp_PCB',),(100,770),'ADAFRUIT #3006 SELECTED',
            ['Vertical edge mount · Direct J6','Board / parts: 2022 vendor STEP','Terminal shown: reference only'])
    callout(im,p,[72.08,-63.1,37],(1810,1210),'UPRIGHT LIGHT SENSOR',
            ['Optical face points outward','Direct right-angle female socket'],side='right')
    note(im,590,1490,['Amp screw access: outward · Wire entry: up · Speaker and wires not selected / modeled'],color=TEAL)
    r['configuration']='Case-free REV E compact assembly; selected Adafruit #3006 upright between microphone and light sensor, optical/acoustic faces outward +KiCad Y (world −Y), right key faces +X'
    r['amplifier_source_caveat']='Official Adafruit 2022 STEP board and parts; separate green terminal is drawing-derived reference only, not verified current #3006 terminal CAD.'
    r['speaker_status']='Unselected and not modeled; no speaker wires are shown.'
    r['nominal_carrier_mm']=[90,60]
    r['nominal_pi_pcb_mm']=[85,56]
    save(im,'01_case_free_assembled_hero.png',r)


if '--hero-only' in sys.argv:
    render_hero()
    sys.exit(0)

# 04. Generate real planar section faces from the native FreeCAD BREP.
section_path=OUT/'sections/sections.json'
stale=not section_path.exists()
if not stale:
    previous=json.loads(section_path.read_text())
    stale=previous.get('source_fcstd_sha256')!=sha(NATIVE) or previous.get('source_manifest_sha256')!=sha(MANIFEST_PATH)
if stale or '--refresh-sections' in sys.argv:
    env=dict(os.environ,QT_QPA_PLATFORM='offscreen',PYTHONUTF8='1',LC_ALL='C.UTF-8')
    subprocess.run(['/usr/bin/python3',str(Path(__file__).resolve()),'--section-only'],check=True,env=env)
SECTIONS=json.loads(section_path.read_text())
if SECTIONS.get('source_fcstd_sha256') != NATIVE_SNAPSHOT_SHA256 or SECTIONS.get('source_manifest_sha256') != MANIFEST_SNAPSHOT_SHA256:
    raise RuntimeError('Section meshes are not bound to the current native CAD and manifest.')
if any(not row.get('valid',False) for row in SECTIONS['meshes']):
    raise RuntimeError('At least one generated BREP section shape is invalid.')

def section_items(cut):
    return [{'mesh':read_stl(OUT/'sections'/row['mesh']),'color':np.array(row['color'][:3]),
             'source':'renders/sections/'+row['mesh'],'name':row['name'],'shift':[0,0,0]} for row in SECTIONS['meshes'] if row['cut']==cut]


def render_support():
    global SUPPORT_REPORT_PATH, SUPPORT_REPORT, SUPPORT_REPORT_SHA
    # 05. Urgent load-path / port-clearance detail, bound to exact BREP results.
    SUPPORT_REPORT_PATH=ROOT/'reports/lcd_support_ports.json'
    SUPPORT_REPORT=json.loads(SUPPORT_REPORT_PATH.read_text())
    SUPPORT_REPORT_SHA=sha(SUPPORT_REPORT_PATH)
    if SUPPORT_REPORT.get('native_fcstd_sha256') and SUPPORT_REPORT['native_fcstd_sha256']!=NATIVE_SNAPSHOT_SHA256:
        raise RuntimeError('Support clearance report is not bound to the current native FCStd.')
    SUPPORT_SPEC=next(spec for spec in SECTIONS['section_specs'] if spec['name']=='lcd_support_usb_lan')
    SUPPORT_OBJECTS={'CarrierPCB','LCD_PCB','LCDSpacer1','LCDSpacer2','LCDFasteners1','LCDFasteners2','Pi_ports','Pi_surface_shells'}
    SUPPORT_ROWS=[row for row in SECTIONS['meshes'] if row['cut']==SUPPORT_SPEC['name'] and row['source_object'] in SUPPORT_OBJECTS]
    support_items=[{'mesh':read_stl(OUT/'sections'/row['mesh']),'color':np.array(row['color'][:3]),
        'source':'renders/sections/'+row['mesh'],'name':row['name'],'shift':[0,0,0]} for row in SUPPORT_ROWS]
    if not support_items:raise RuntimeError('Missing actual X=86.2 support / port section')
    nominal=SUPPORT_REPORT['minimum_nominal_hardware_to_any_official_port_mm']
    conservative=SUPPORT_REPORT['minimum_3mm_max_head_to_any_official_port_mm']
    hw=SUPPORT_REPORT['hardware_selection']
    assert SUPPORT_REPORT['carrier_bottom_Z']==25.0
    assert not hw['exact_hardware_selected_or_verified']
    assert not hw['nuts_washers_or_hanging_studs_installed']
    post1=next(x for x in SUPPORT_REPORT['posts'] if x['number']==1)
    post2=next(x for x in SUPPORT_REPORT['posts'] if x['number']==2)
    rjgap=post2['hardware_vs_ports']['bottom_head_nominal']['nearest']['distance_mm']
    rjgate=post2['hardware_vs_ports']['bottom_head_3mm_max_envelope']['nearest']['distance_mm']
    usbtop=hw['bottom_nominal_head_Z_min_mm']-nominal
    rjtop=hw['bottom_nominal_head_Z_min_mm']-rjgap
    im=canvas('LCD hardware above the Pi ports.',
              'X = 86.2 mm · Actual BREP section through both right LCD supports · Unchanged 25 mm carrier stack','05')
    p,r=renderer(im,support_items,[-1,0,0],(620,410,1780,1310),.055,worldup=(0,0,1))
    callout(im,p,[86.2,-11.2,32.6],(100,350),'12 mm FEMALE SPACER',
            ['Spacer sits ABOVE the carrier','No continuous post into Pi ports'])
    callout(im,p,[86.2,-53.1,36.5],(1820,350),'OPPOSING 6 mm SCREWS',
            ['Lower shaft up · Upper shaft down','Nominal M3 selection envelopes'],side='right')
    callout(im,p,[86.2,-24,25],(100,650),'CARRIER BOTTOM: Z 25',
            ['Carrier top: Z 26.6 mm','LCD rear: Z 38.6 mm'])
    callout(im,p,[86.2,-53.1,22.6],(1820,690),'LOWER HEAD: Z 22.6',
            ['Nominal head OD 5.4 × 2.4 mm','No nut, washer or hanging stud'],side='right')
    callout(im,p,[86.2,-9.1,usbtop],(100,1070),'USB2 MAX Z: 16.025',
            ['3D envelope beyond this cut plane','Official Pi port geometry'])
    dimension(im,p,[86.2,-9.1,usbtop],[86.2,-9.1,22.6],f'{nominal:.3f} mm',offset=(-110,0),textoff=(-164,-16))
    dimension(im,p,[86.2,-53.1,rjtop],[86.2,-53.1,22.6],f'{rjgap:.3f} mm',offset=(90,0),textoff=(13,-16))
    d=ImageDraw.Draw(im)
    for y,label in [(9.1,'USB2'),(27.5,'USB3'),(47,'RJ45 / LAN')]:
        q=p([86.2,-y,0]);d.text((q[0]-30,1280),label,font=B[23],fill=MUTED)
    note(im,100,1380,[f'Nearest nominal clearance: {nominal:.3f} mm (USB2); {rjgap:.3f} mm (RJ45).',
                      f'Conservative OD 5.5 × 3 mm head gate: {conservative:.3f} mm (USB2); {rjgate:.3f} mm (RJ45).'],color=TEAL)
    note(im,100,1470,['Distances are full 3D BREP minima; extrema can lie outside this section plane. Hardware remains unselected.',
                      'Pi PCB ends at X = 85 mm; this X = 86.2 mm cut shows the projecting ports. No cooler or case is shown.'])
    r['section_spec']=SUPPORT_SPEC
    r['section_method']=SECTIONS['method']
    r['included_source_objects']=[row['source_object'] for row in SUPPORT_ROWS]
    r['omitted_noncritical_objects']='Only LCD board, carrier, right LCD spacers/complete screws and official port geometry are included in this targeted section.'
    r['clearance_report_sha256']=SUPPORT_REPORT_SHA
    r['clearance_mm']={'minimum_nominal_usb2':nominal,'minimum_nominal_rj45':rjgap,'max_3mm_head_usb2':conservative,'max_3mm_head_rj45':rjgate}
    r['key_z_planes_mm']={'carrier_bottom':25,'carrier_top':26.6,'lcd_rear':38.6,'lower_head_bottom':22.6,'usb2_top':usbtop}
    r['section_is_full_3d_minimum_measurement']=False
    r['measurement_note']='Dimensions display full 3D exact-BREP minimum distances from the clearance report on an X=86.2 illustration; reported closest points can lie away from the section plane.'
    save(im,'05_lcd_support_port_section.png',r)


if '--support-only' in sys.argv:
    render_support()
    sys.exit(0)

# The following pages keep every assembled mesh at its native placement.
# No photo, proxy product geometry or laterally moved component is used.

render_hero()

# 02. A lower viewpoint exposes the official Pi and the carrier support stack.
im=canvas('Open underside. Official Pi geometry.',
          'No base cover or tray · PCB-owned supports · Pi ports remain visible below the carrier','02')
p,r=renderer(im,ITEMS,[1.1,-1.25,-1.5],(400,340,2000,1430),.045,worldup=(0,0,1))
pi=next((it for it in ITEMS if it['object']=='Pi_pcb'),None)
if pi:callout(im,p,center(pi),(100,350),'RASPBERRY PI 5',
              ['Actual official reference STEP','85 × 56 mm PCB'])
callout(im,p,[61.5,-52.5,12.5],(1800,350),'25 mm PCB GAP',
        ['Insulating supports: nominal','Exact GPIO extender unresolved'],side='right')
callout(im,p,[87,-42,25],(1830,1190),'90 × 60 mm CARRIER',
        ['No enclosure load path','Electrical + fit gates remain open'],side='right')
maybe_callout(im,p,('Amp_SocketBody','Amp_PCB'),(100,1240),'PCB-DIRECT EDGE MODULES',
        ['Selected amp + estimated sensors','Contact / retention tests required'])
note(im,720,1490,['Cooler allocation is hidden. Fan, exhaust and lead-tail fit still need a physical test.'],color=GOLD)
save(im,'02_case_free_pi_underside.png',r)

# 03. Explode strictly along Z. Native XY positions, rotations and scale stay fixed.
def explode_z(it):
    if 'explode_z_mm' in it['info']:return float(it['info']['explode_z_mm'])
    group=str(it['group']).lower(); name=(it['name']+' '+it['object']).lower();zc=center(it)[2]
    if group in ('pi','cooler'):return 0.
    if group=='lcd':return 100.
    if group=='carrier':return 45.
    if it['object']=='PiUpperFasteners':return 45.
    if it['object'].startswith('PiSpacer'):return 22.
    if it['object'].startswith(('LCDSpacer','LCDFasteners')):return 76.
    if group=='hardware':return 100. if zc>=38.6 else (76. if zc>26.6 else 22.)
    if 'lcd' in name or 'display' in name:return 100.
    if 'raspberry' in name:return 0.
    return 45.
exploded=[translated(it,explode_z(it)) for it in ITEMS]
im=canvas('Same X,Y. One vertical stack.',
          'Exploded in Z only · LCD, keys, sensors and selected amp stay at their assembled lateral coordinates','03')
p,r=renderer(im,exploded,[1.05,-1.25,.9],(530,300,1850,1490),.035,worldup=(0,0,1))
callout(im,p,[50,-30,144.2],(1820,350),'LCD MODULE',
        ['Male pins face downward','No remote cable placement'],side='right')
callout(im,p,[86.2,-53.1,108.6],(1810,810),'FOUR PCB-OWNED POSTS',
        ['12 mm LCD standoffs: nominal','No shell needed for support'],side='right')
amp=find_item('Amp_PCB')
if amp:callout(im,p,center(amp)+np.array([0,0,explode_z(amp)]),(100,690),'AMP + UPRIGHT SENSORS',
        ['#3006 board: official 2022 STEP','Terminal reference · Fit unverified'])
callout(im,p,[90.75,-32.5,75.6],(1810,1130),'CARRIER + SIDE KEYS',
        ['All keys solder to the PCB','No case-mounted keycaps'],side='right')
callout(im,p,[40,-30,0],(100,1320),'RASPBERRY PI',
        ['Official STEP reference','Speaker remains unselected'])
note(im,635,1505,['Separation is illustrative. No X/Y movement, rotation or scaling.'],color=TEAL)
r['pcb_translation_check']='Every exploded item has translation [0, 0, Z]; no X/Y movement, rotation or scaling.'
r['all_translations_z_only']=all(it['shift'][0]==0 and it['shift'][1]==0 for it in exploded)
save(im,'03_case_free_exploded_z_only.png',r)

specs=SECTIONS['section_specs']
# Prefer the manifest's LCD socket and selected amplifier connector sections.
ordered=[]
for term in ('lcd_connector','amp_connector','amplifier'):
    match=next((s for s in specs if term in s['name'].lower() and s not in ordered),None)
    if match:ordered.append(match)
ordered += [s for s in specs if s not in ordered]
selected=ordered[:2]
im=canvas('Socket engagement. Real section faces.',
          'Actual FreeCAD BREP sections · Opaque cut surfaces · Clearance is not a physical-fit certification','04')
section_results=[]
d=ImageDraw.Draw(im)
for i,spec in enumerate(selected):
    its=section_items(spec['name'])
    if not its:raise RuntimeError('No section meshes for '+spec['name'])
    axis=spec.get('axis','Y').upper();lower=spec.get('retain','upper')=='lower'
    view=np.zeros(3);view['XYZ'.index(axis)]=1 if lower else -1
    rect=(100,445,1140,1300) if i==0 else (1260,445,2300,1300)
    is_lcd='lcd' in spec['name'].lower() and ('connector' in spec['name'].lower() or 'socket' in spec['name'].lower())
    is_amp='amp' in spec['name'].lower()
    label='A / DIRECT LCD SOCKET' if is_lcd else ('B / SELECTED AMP + DIRECT J6' if is_amp else 'B / UPRIGHT SENSOR + PI PORTS')
    d.text((rect[0]+25,320),label,font=B[28],fill=TEAL)
    slab=spec.get('thickness',0)
    label2=spec.get('label',f'{axis} = {spec["at"]:g} mm · {slab:g} mm actual BREP slab')
    d.text((rect[0]+25,371),label2,font=F[23],fill=MUTED)
    p,r=renderer(im,its,view,rect,.10,worldup=(0,0,1))
    r['section_spec']=spec;section_results.append(r)
    x=float(spec['at'])
    if is_lcd:
        callout(im,p,[x,-25,39.4],(150,520),'LCD REAR PCB',[],side='left')
        callout(im,p,[x,-30,30.8],(150,1210),'UP-FACING FEMALE',[],side='left')
        dimension(im,p,[x,-55,26.6],[x,-55,38.6],'12 mm',offset=(55,0),textoff=(12,-16))
        notes=['12 = 8.5 + 8.38 − 4.88 mm: nominal mating only.',
               'Socket contact depth and selected LCD still unverified.',
               'Four 12 mm PCB-owned LCD posts; no case support.']
    elif is_amp:
        amp=find_item('Amp_PCB')
        terminal=find_item('Amp_TerminalReference')
        socket=find_item('Amp_SocketBody')
        if amp:callout(im,p,[x,center(amp)[1],center(amp)[2]],(1320,500),'UPRIGHT #3006 PCB',[],side='left')
        if terminal:callout(im,p,[x,center(terminal)[1],center(terminal)[2]],(1850,460),'TERMINAL REFERENCE',[],side='right')
        if socket:callout(im,p,[x,center(socket)[1],center(socket)[2]],(1300,1210),'HORIZONTAL FEMALE J6',[],side='left')
        notes=['Board / components: official Adafruit 2022 STEP.',
               'Terminal: drawing-derived reference, not exact current CAD.',
               'Mating contact engagement and retention unresolved.']
    else:
        callout(im,p,[x,-62.17,35],(1590,520),'UPRIGHT SENSOR',[],side='left')
        callout(im,p,[x,-53,27.87],(1290,1240),'HORIZONTAL FEMALE',[],side='left')
        callout(im,p,[x,-26,8],(1830,1190),'OFFICIAL PI PORTS',[],side='right')
        notes=['Nominal socket tails end at Z = 23.3 mm.',
               'Below-board / port separation depends on exact hardware.',
               'Sensor header, rear parts and retention require validation.']
    note(im,rect[0]+25,1360,notes)
note(im,125,1515,['Carrier bottom / top: Z 25 / 26.6 mm · LCD rear: Z 38.6 mm · No exact Active Cooler CAD shown'],color=GOLD)
save(im,'04_case_free_actual_brep_sections.png',{'panels':section_results,'section_method':SECTIONS['method']})
if '--skip-support' not in sys.argv:
    render_support()
print('RENDER_COMPLETE',flush=True)
