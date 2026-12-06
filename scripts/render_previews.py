import bpy
import os
import math
import mathutils

MODELS = [
    {
        "path": "public/models/sobral-worker-desktop-simplified-draco-webp-q90.glb",
        "out": "public/previews/worker-front.png",
        "colors": {
            "Worker_helmet": "#ffcf24",
            "Worker_fabric_primary": "#242935",
            "Worker_trousers": "#242935",
            "Worker_boots": "#1d1d1b"
        }
    },
    {
        "path": "public/models/sobral-1751-klein.glb",
        "out": "public/previews/1751-front.png",
        "colors": {}
    },
    {
        "path": "public/models/sobral-hakro-polo-klein.glb",
        "out": "public/previews/hakro-polo-front.png",
        "colors": {}
    },
    {
        "path": "public/models/sobral-scan-gaertner.glb",
        "out": "public/previews/scan-gaertner-front.png",
        "colors": {
            "Worker_helmet": "#1D1D1B",
            "Worker_fabric_primary": "#3E4B3C",
            "Worker_trousers": "#3E4B3C",
            "Worker_boots": "#1D1D1B"
        }
    },
    {
        "path": "public/models/sobral-scan-strassenbau.glb",
        "out": "public/previews/scan-strassenbau-front.png",
        "colors": {
            "Worker_helmet": "#FF6B00",
            "Worker_fabric_primary": "#E4F21C",
            "Worker_trousers": "#E4F21C",
            "Worker_boots": "#1D1D1B"
        }
    },
    {
        "path": "public/models/sobral-scan-sanitaer.glb",
        "out": "public/previews/scan-sanitaer-front.png",
        "colors": {
            "Worker_helmet": "#6E747C",
            "Worker_fabric_primary": "#1A2232",
            "Worker_trousers": "#1A2232",
            "Worker_boots": "#1D1D1B"
        }
    },
    {
        "path": "public/models/sobral-scan-schreiner.glb",
        "out": "public/previews/scan-schreiner-front.png",
        "colors": {
            "Worker_helmet": "#1D1D1B",
            "Worker_fabric_primary": "#1D1D1B",
            "Worker_trousers": "#1D1D1B",
            "Worker_boots": "#1D1D1B"
        }
    },
    {
        "path": "public/models/sobral-scan-elektriker.glb",
        "out": "public/previews/scan-elektriker-front.png",
        "colors": {
            "Worker_helmet": "#FF6B00",
            "Worker_fabric_primary": "#1A2232",
            "Worker_trousers": "#4A5058",
            "Worker_boots": "#1D1D1B"
        }
    },
]

def hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip('#')
    return [int(hex_str[i:i+2], 16) / 255.0 for i in (0, 2, 4)]

def apply_tint(obj, hex_color):
    rgb = hex_to_rgb(hex_color)
    for slot in obj.material_slots:
        mat = slot.material
        if not mat or not mat.node_tree:
            continue
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        principled = None
        tex_node = None
        for n in nodes:
            if n.type == 'BSDF_PRINCIPLED':
                principled = n
            elif n.type == 'TEX_IMAGE':
                tex_node = n
        
        if principled:
            if tex_node:
                mix = nodes.new(type='ShaderNodeMix')
                mix.data_type = 'RGBA'
                mix.blend_type = 'MULTIPLY'
                mix.inputs['Factor'].default_value = 1.0
                mix.inputs[6].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
                links.new(tex_node.outputs['Color'], mix.inputs[7])
                links.new(mix.outputs[2], principled.inputs['Base Color'])
            else:
                principled.inputs['Base Color'].default_value = (rgb[0], rgb[1], rgb[2], 1.0)

def render_preview(cfg):
    model_path = cfg["path"]
    out_path = cfg["out"]
    colors = cfg.get("colors", {})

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

    # Apply tint colors
    for obj in mesh_objs:
        if obj.name in colors:
            apply_tint(obj, colors[obj.name])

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

    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 45
    cam_obj = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    cam_dist = size.z * 1.55 if size.z > size.x else max_dim * 1.6
    cam_obj.location = mathutils.Vector((center.x, center.y - cam_dist, center.z))
    cam_obj.rotation_euler = mathutils.Euler((math.radians(90), 0, 0), 'XYZ')

    # Front light matching Three.js
    front_light_data = bpy.data.lights.new(name="FrontLight", type='SUN')
    front_light_data.energy = 4.0
    front_light_obj = bpy.data.objects.new("FrontLight", front_light_data)
    # Point directly from camera direction towards +Y
    front_light_obj.rotation_euler = mathutils.Euler((math.radians(75), math.radians(5), math.radians(-15)), 'XYZ')
    scene.collection.objects.link(front_light_obj)

    fill_light_data = bpy.data.lights.new(name="FillLight", type='SUN')
    fill_light_data.energy = 2.0
    fill_light_obj = bpy.data.objects.new("FillLight", fill_light_data)
    fill_light_obj.rotation_euler = mathutils.Euler((math.radians(80), math.radians(-10), math.radians(30)), 'XYZ')
    scene.collection.objects.link(fill_light_obj)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    scene.render.filepath = os.path.abspath(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"Rendered {out_path}")

for item in MODELS:
    if os.path.exists(item["path"]):
        render_preview(item)
