import bpy,os,sys,argparse
from mathutils import Vector
p=argparse.ArgumentParser();p.add_argument('--blend',required=True);p.add_argument('--output',required=True);a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))
s=bpy.context.scene
for o in s.objects:
 if o.type=='MESH' and o.name!='Hachiware_RealtimeMesh':o.hide_render=True
s.render.engine='BLENDER_WORKBENCH';s.display.shading.light='STUDIO';s.display.shading.color_type='MATERIAL';s.display.shading.show_shadows=True;s.display.shading.show_cavity=True
s.render.film_transparent=True;s.render.resolution_x=256;s.render.resolution_y=256;s.render.resolution_percentage=100
cam=s.camera;cam.location=(5.4,-8,2.1);target=Vector((5.4,0,1.3));cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.type='ORTHO';cam.data.ortho_scale=3.0
out=os.path.abspath(a.output);os.makedirs(out,exist_ok=True)
for clip in ['Idle','Wave','Hop','Listen','Talk','Sleep']:
 bpy.data.objects['Hachiware_Rig'].animation_data.action=bpy.data.actions['Hachiware_'+clip+'_bones']
 bpy.data.objects['Hachiware_RealtimeMesh'].data.shape_keys.animation_data.action=bpy.data.actions['Hachiware_'+clip+'_face']
 for j in range(12):
  s.frame_set(1+j*6);s.render.filepath=out+f'/{clip}_{j:02}.png';bpy.ops.render.render(write_still=True)
