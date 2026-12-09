import bpy,json
from pathlib import Path
from mathutils import Vector
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import EXPERIMENT_ROOT as ROOT
ROOT.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(ROOT.parent/'sobral-worker-desktop-raw.glb'))
report=[]
for o in bpy.context.scene.objects:
 if o.type!='MESH':continue
 m=o.data; uv=m.uv_layers.active
 report.append(dict(name=o.name,vertices=len(m.vertices),triangles=sum(len(p.vertices)-2 for p in m.polygons),bounds=[list(o.matrix_world@Vector(c)) for c in o.bound_box],uv=uv.name if uv else None,uv_bounds=([min(x.uv[i] for x in uv.data) for i in range(2)],[max(x.uv[i] for x in uv.data) for i in range(2)]) if uv else None,materials=[s.material.name for s in o.material_slots],parent=o.parent.name if o.parent else None))
print(json.dumps(report,indent=2))
(ROOT/'blender-inspection.json').write_text(json.dumps(report,indent=2))
for i in bpy.data.images:print('IMAGE',i.name,list(i.size))
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'reference.blend'))
