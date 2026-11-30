import bpy
import os
import math
import mathutils

MODELS = [
    ("public/models/sobral-worker.glb", "public/previews/worker-front.png", "worker"),
    ("public/models/sobral-1751-klein.glb", "public/previews/1751-front.png", "trousers"),
    ("public/models/sobral-hakro-polo-klein.glb", "public/previews/hakro-polo-front.png", "polo"),
    ("public/models/sobral-scan-gaertner.glb", "public/previews/scan-gaertner-front.png", "scan"),
    ("public/models/sobral-scan-strassenbau.glb", "public/previews/scan-strassenbau-front.png", "scan"),
    ("public/models/sobral-scan-sanitaer.glb", "public/previews/scan-sanitaer-front.png", "scan"),
    ("public/models/sobral-scan-schreiner.glb", "public/previews/scan-schreiner-front.png", "scan"),
    ("public/models/sobral-scan-elektriker.glb", "public/previews/scan-elektriker-front.png", "scan"),
]

def render_preview(model_path, out_path, model_type):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'

    bpy.ops.import_scene.gltf(filepath=model_path)
    
    mesh_objs = [o for o in scene.objects if o.type == 'MESH']
    if not mesh_objs:
        print(f"No meshes found in {model_path}")
        return

    min_c = mathutils.Vector((float('inf'), float('inf'), float('inf')))
    max_c = mathutils.Vector((float('-inf'), float('-inf'), float('-inf')))

    for obj in mesh_objs:
        for v in obj.bound_box:
            world_v = obj.matrix_world @ mathutils.Vector(v)
            for i in range(3):
                min_c[i] = min(min_c[i], world_v[i])
                max_c[i] = max(max_c[i], world_v[i])

    center = (min_c + max_c) / 2.0
    size = max_c - min_c
    max_dim = max(size.x, size.y, size.z)

    # For full body figure (scan or worker), focus camera nicely on torso/3/4 view or full figure
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 45
    cam_obj = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Position camera: full height framing with a bit of margin
    cam_dist = size.z * 1.55 if size.z > size.x else max_dim * 1.6
    cam_obj.location = mathutils.Vector((center.x, center.y - cam_dist, center.z))
    cam_obj.rotation_euler = mathutils.Euler((math.radians(90), 0, 0), 'XYZ')

    # Add Lights
    key_light_data = bpy.data.lights.new(name="KeyLight", type='SUN')
    key_light_data.energy = 4.0
    key_light_obj = bpy.data.objects.new("KeyLight", key_light_data)
    key_light_obj.rotation_euler = mathutils.Euler((math.radians(45), math.radians(15), math.radians(-30)), 'XYZ')
    scene.collection.objects.link(key_light_obj)

    fill_light_data = bpy.data.lights.new(name="FillLight", type='SUN')
    fill_light_data.energy = 2.5
    fill_light_obj = bpy.data.objects.new("FillLight", fill_light_data)
    fill_light_obj.rotation_euler = mathutils.Euler((math.radians(60), math.radians(-20), math.radians(140)), 'XYZ')
    scene.collection.objects.link(fill_light_obj)

    rim_light_data = bpy.data.lights.new(name="RimLight", type='SUN')
    rim_light_data.energy = 1.5
    rim_light_obj = bpy.data.objects.new("RimLight", rim_light_data)
    rim_light_obj.rotation_euler = mathutils.Euler((math.radians(-30), math.radians(0), math.radians(0)), 'XYZ')
    scene.collection.objects.link(rim_light_obj)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    scene.render.filepath = os.path.abspath(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"Rendered {out_path}")

for item in MODELS:
    if os.path.exists(item[0]):
        render_preview(item[0], item[1], item[2])
