"""Fixed experiment for sobral-worker-desktop-raw.glb ONLY."""
import bpy,bmesh,json,sys,time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import EXPERIMENT_ROOT as ROOT
from render_worker import render_views
ratio=float(sys.argv[sys.argv.index('--')+1]);res=int(sys.argv[sys.argv.index('--')+2])
percent=f'{ratio*100:05.2f}'.rstrip('0').rstrip('.').replace('.','p')
tag=f'worker-desktop-crease-baked-{percent}pct-{res}'
out=ROOT/'variants';out.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/'reference.blend'))
scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=1
scene.render.bake.use_selected_to_active=True;scene.render.bake.use_clear=False
scene.render.bake.normal_space='TANGENT';scene.render.bake.normal_r='POS_X';scene.render.bake.normal_g='POS_Y';scene.render.bake.normal_b='POS_Z'
scene.render.bake.cage_extrusion=.003;scene.render.bake.max_ray_distance=.025
scene.render.bake.margin=2 if res==1024 else 4
scene.render.bake.margin_type='EXTEND'
high=[o for o in scene.objects if o.type=='MESH'];pairs=[];stats=[]
for material in {s.material for o in high for s in o.material_slots}:
 material['worker_original_name']=material.name;material.name='HIGH_'+material.name
image=bpy.data.images.new(tag+'-normal',width=res,height=res,alpha=False,float_buffer=False)
image.colorspace_settings.name='Non-Color'
a=np.empty((res*res,4),dtype=np.float32);a[:]=(.5,.5,1,1);image.pixels.foreach_set(a.ravel())
for source in high:
 name=source.name;source.name='HIGH_'+name;source.data.name='HIGH_'+name
 low=source.copy();low.data=source.data.copy();scene.collection.objects.link(low);low.name=name;low.data.name=name
 for i,slot in enumerate(low.material_slots):
  original_name=slot.material['worker_original_name'];low.data.materials[i]=slot.material.copy();low.data.materials[i].name=original_name+'_LOW'
 bpy.ops.object.select_all(action='DESELECT');low.select_set(True);bpy.context.view_layer.objects.active=low
 # Weld geometric duplicates only. UVs remain per-loop; never unwrap or repack.
 bm=bmesh.new();bm.from_mesh(low.data);bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=1e-7);bm.to_mesh(low.data);bm.free();low.data.update()
 dec=low.modifiers.new('Worker crease transfer reduction','DECIMATE');dec.ratio=ratio;dec.use_collapse_triangulate=True
 bpy.ops.object.modifier_apply(modifier=dec.name)
 # Triangles establish exactly the same tangent basis for baking and export.
 tri=low.modifiers.new('Export triangles','TRIANGULATE');bpy.ops.object.modifier_apply(modifier=tri.name)
 for p in low.data.polygons:p.use_smooth=True
 for m in low.data.materials:
  node=m.node_tree.nodes.new('ShaderNodeTexImage');node.name='WorkerBakeTarget';node.image=image
  m.node_tree.nodes.active=node;node.select=True
 pairs.append((source,low));stats.append(dict(name=name,triangles=len(low.data.polygons),vertices=len(low.data.vertices),source_triangles=len(source.data.polygons)))
for source,low in pairs:
 for obj in high+[p[1] for p in pairs]:obj.hide_render=True
 source.hide_render=False;low.hide_render=False
 bpy.ops.object.select_all(action='DESELECT');source.select_set(True);low.select_set(True);bpy.context.view_layer.objects.active=low
 print('BAKE',tag,low.name,flush=True)
 bpy.ops.object.bake(type='NORMAL')
# Open scan seams and tight folds can project onto a back-facing sheet.
# Fall back at missed or backwards-facing samples to the original normal atlas.
# The affected texel count is measured per variant; introduces no lighting or color.
pixels=np.empty(res*res*4,dtype=np.float32);image.pixels.foreach_get(pixels);pixels=pixels.reshape(res,res,4)
source_normal=next(n.image for n in high[0].data.materials[0].node_tree.nodes if n.type=='TEX_IMAGE' and n.image and 'Image_2' in n.image.name)
fallback=source_normal.copy();fallback.scale(res,res)
old=np.empty(res*res*4,dtype=np.float32);fallback.pixels.foreach_get(old);old=old.reshape(res,res,4)
miss=(pixels[:,:,:3].max(axis=2)<.01) | (pixels[:,:,2]<.5)
miss_count=int(miss.sum());pixels[miss]=old[miss];image.pixels.foreach_set(pixels.ravel());image.update()
print('BAKE_MISSED_TEXELS',miss_count,flush=True)
image.filepath_raw=str(out/f'{tag}-normal.png');image.file_format='PNG';image.save()
for source,low in pairs:
 bpy.data.objects.remove(source,do_unlink=True);low.hide_render=False
 for m in low.data.materials:
  nodes=m.node_tree.nodes;links=m.node_tree.links;p=next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
  n=nodes.new('ShaderNodeNormalMap');n.space='TANGENT';n.uv_map=low.data.uv_layers.active.name
  links.new(nodes['WorkerBakeTarget'].outputs['Color'],n.inputs['Color']);links.new(n.outputs['Normal'],p.inputs['Normal'])
  m.name=m.name.removesuffix('_LOW')
bpy.ops.object.select_all(action='DESELECT')
for _,o in pairs:o.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(out/f'{tag}.glb'),export_format='GLB',use_selection=True,export_tangents=True,export_normals=True,export_materials='EXPORT',export_image_format='AUTO',export_yup=True)
from repair_worker_tangents import repair_worker_export
repair_worker_export(out/f'{tag}.glb')
(ROOT/f'{tag}-stats.json').write_text(json.dumps(dict(ratio=ratio,resolution=res,missed_texels=miss_count,meshes=stats),indent=2))
render_views(tag,[p[1] for p in pairs])
print('VARIANT_COMPLETE',tag,flush=True)
