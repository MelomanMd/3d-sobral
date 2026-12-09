"""Matched, fixed-camera evaluation for this worker only; no application changes."""
import bpy, math, json, sys
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import EXPERIMENT_ROOT as ROOT

def render_views(tag, objects, modes=('original','clay')):
 scene=bpy.context.scene
 scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=24
 scene.cycles.use_denoising=True
 scene.render.resolution_x=640;scene.render.resolution_y=640;scene.render.resolution_percentage=100
 scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGBA'
 scene.render.film_transparent=True
 scene.world=bpy.data.worlds.new('EvaluationWorld') if not scene.world else scene.world
 scene.world.use_nodes=True;scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.22,.22,.22,1)
 scene.world.node_tree.nodes['Background'].inputs[1].default_value=.5
 scene.view_settings.view_transform='AgX'
 for name,location,power,size in [('Key',(-3,-4,4),450,3),('Fill',(3,-2,1),180,3),('Rim',(1,3,3),350,2)]:
  data=bpy.data.lights.new(name,'AREA');data.energy=power;data.shape='DISK';data.size=size
  o=bpy.data.objects.new(name,data);scene.collection.objects.link(o);o.location=location;o.rotation_euler=(Vector((0,0,0))-o.location).to_track_quat('-Z','Y').to_euler()
 data=bpy.data.cameras.new('EvaluationCamera');cam=bpy.data.objects.new('EvaluationCamera',data);scene.collection.objects.link(cam);scene.camera=cam;data.type='ORTHO'
 # Coordinates after glTF Y-up -> Blender Z-up import. Front faces -Y.
 views={'front':((0,-4,0),(0,0,0),2.12),'back':((0,4,0),(0,0,0),2.12),'side':((4,0,0),(0,0,0),2.12),'closeup':((1.1,-3,.55),(0,0,.36),.92)}
 saved=[]
 for m in {s.material for o in objects for s in o.material_slots}:
  p=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
  for key in ['Base Color','Metallic','Roughness']:
   sock=p.inputs[key];saved.append((m,sock,sock.default_value[: ] if key=='Base Color' else sock.default_value,[(l.from_socket,l.to_socket) for l in sock.links]))
 for mode in modes:
  if mode=='clay':
   for m,sock,val,links in saved:
    for l in list(sock.links):m.node_tree.links.remove(l)
    sock.default_value=(.42,.42,.42,1) if sock.name=='Base Color' else (0 if sock.name=='Metallic' else .7)
  out=ROOT/'renders'/tag/mode;out.mkdir(parents=True,exist_ok=True)
  for name,(pos,target,scale) in views.items():
   cam.location=pos;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler();data.ortho_scale=scale
   scene.render.filepath=str(out/f'{name}.png');bpy.ops.render.render(write_still=True)
  if mode=='clay':
   for m,sock,val,links in saved:
    sock.default_value=val
    for a,b in links:m.node_tree.links.new(a,b)
 for o in list(scene.objects):
  if o.type in {'LIGHT','CAMERA'}:bpy.data.objects.remove(o,do_unlink=True)

if __name__=='__main__':
 path=Path(sys.argv[sys.argv.index('--')+1]);bpy.ops.wm.read_factory_settings(use_empty=True)
 bpy.ops.import_scene.gltf(filepath=str(path));render_views(path.stem,[o for o in bpy.context.scene.objects if o.type=='MESH'])
