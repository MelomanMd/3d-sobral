"""Garment pipeline v3, step 4: package clean Strassenbau v3 web GLBs
(desktop + mobile) and copy 4K semantic/PBR maps to public/models/masks/.

Joins HW_jacket -> Worker_fabric_primary and HW_trousers -> Worker_trousers,
sets clean PaintUV + SobralUV (TEXCOORD_1) + normalMap + lightweight base map,
keeps KASK CAD helmet + stickers + Worker_boots textures, and exports Draco GLBs.

Usage:
    blender -b assets-src/strassenbau-v3/strassenbau-v3.blend \
        --python scripts/garments/v3/build_web_v3.py -- strassenbau
"""
import os
import shutil
import sys

import bpy

argv = sys.argv[sys.argv.index('--') + 1:]
LOOK = argv[0] if argv else 'strassenbau'

DIR = os.path.dirname(bpy.data.filepath)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v3_common import ROOT  # noqa: E402
MODELS = os.path.join(ROOT, 'public', 'models')
MASKS = os.path.join(MODELS, 'masks')
os.makedirs(MASKS, exist_ok=True)

MOBILE_RATIO = 0.38


def act(*objs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]


def main():
    # 1. Copy maps to public/models/masks/
    for suffix in ('zones', 'detail', 'shade', 'pbr'):
        src = os.path.join(DIR, f'{LOOK}-v3-{suffix}.png')
        dst = os.path.join(MASKS, f'{LOOK}-v3-{suffix}.png')
        shutil.copyfile(src, dst)
        print('COPIED', dst, f'{os.path.getsize(dst) / 1024:.0f} KB')

    # 2. Prepare lightweight 1024x1024 scan-photo JPEG & 2048x2048 normal JPEG for GLB
    sc = bpy.context.scene
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 85

    photo_src = bpy.data.images.load(os.path.join(DIR, f'{LOOK}-v3-scan-photo.png'), check_existing=True)
    photo_src.scale(1024, 1024)
    photo_jpg = os.path.join(DIR, f'{LOOK}-v3-base.jpg')
    photo_src.save_render(photo_jpg, scene=sc)
    photo_img = bpy.data.images.load(photo_jpg, check_existing=True)

    nrm_src = bpy.data.images.load(os.path.join(DIR, f'{LOOK}-v3-scan-normal.png'), check_existing=True)
    nrm_src.colorspace_settings.name = 'Non-Color'
    nrm_src.scale(2048, 2048)
    nrm_jpg = os.path.join(DIR, f'{LOOK}-v3-normal.jpg')
    sc.render.image_settings.quality = 90
    nrm_src.save_render(nrm_jpg, scene=sc)
    nrm_img = bpy.data.images.load(nrm_jpg, check_existing=True)
    nrm_img.colorspace_settings.name = 'Non-Color'

    def make_garment_mat(mat_name, role):
        m = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Roughness'].default_value = 0.85
        bsdf.inputs['Metallic'].default_value = 0.0
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = photo_img
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])

        ntex = nt.nodes.new('ShaderNodeTexImage')
        ntex.image = nrm_img
        nmap = nt.nodes.new('ShaderNodeNormalMap')
        nmap.inputs['Strength'].default_value = 0.25
        nt.links.new(ntex.outputs['Color'], nmap.inputs['Color'])
        nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

        out = nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(bsdf.outputs[0], out.inputs['Surface'])
        m['sobralRole'] = role
        return m

    mat_jacket = make_garment_mat('fabric_primary', 'fabric_primary')
    mat_trousers = make_garment_mat('trousers', 'trousers')

    # 3. Join hardware into garment meshes & finalize UV layers (UVMap = SobralUV = PaintUV)
    pairs = [
        ('Worker_fabric_primary', 'HW_jacket', mat_jacket),
        ('Worker_trousers', 'HW_trousers', mat_trousers),
    ]
    garment_objs = []
    for main_name, hw_name, mat in pairs:
        main_obj = bpy.data.objects[main_name]
        hw_obj = bpy.data.objects.get(hw_name)
        for obj in ([main_obj, hw_obj] if hw_obj else [main_obj]):
            obj.data.materials.clear()
            obj.data.materials.append(mat)
            uvs = obj.data.uv_layers
            for u in [u for u in uvs if u.name != 'PaintUV']:
                uvs.remove(u)
            uvs['PaintUV'].name = 'UVMap'
            uvs['UVMap'].active_render = True
            uvs.active = uvs['UVMap']
        if hw_obj:
            act(hw_obj, main_obj)
            bpy.ops.object.join()
            main_obj = bpy.context.view_layer.objects.active
            main_obj.name = main_name

        # Add TEXCOORD_1 ('SobralUV') identical to UVMap for viewer.js compatibility
        uvs = main_obj.data.uv_layers
        two = uvs.new(name='SobralUV')
        buf = [0.0] * (len(main_obj.data.loops) * 2)
        uvs['UVMap'].data.foreach_get('uv', buf)
        two.data.foreach_set('uv', buf)
        uvs.active = uvs['UVMap']
        garment_objs.append(main_obj)

    # Remove hidden *_scan objects
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o.name.endswith('_scan'):
            bpy.data.objects.remove(o, do_unlink=True)

    export_objs = [o for o in bpy.data.objects if o.type == 'MESH' and not o.hide_render]
    for o in export_objs:
        o.hide_set(False)

    def export_glb(path, objs):
        act(*objs)
        bpy.ops.export_scene.gltf(
            filepath=path,
            export_format='GLB',
            use_selection=True,
            export_draco_mesh_compression_enable=True,
            export_image_format='AUTO',
            export_yup=True,
            export_extras=True,
            export_attributes=False,
        )
        print('WROTE', path, f'{os.path.getsize(path) / 1e6:.2f} MB')

    desktop_glb = os.path.join(MODELS, f'sobral-scan-{LOOK}-v3.glb')
    export_glb(desktop_glb, export_objs)

    # Mobile: decimate main garment shells + hidden/dense KASK parts cleanly
    for g in garment_objs:
        act(g)
        m = g.modifiers.new('dec', 'DECIMATE')
        m.ratio = MOBILE_RATIO
        bpy.ops.object.modifier_apply(modifier='dec')
    for kname, kr in (('Worker_helmet', 0.30), ('KASK_ImpactLiner', 0.12), ('KASK_KASK_Emboss', 0.30)):
        ko = bpy.data.objects.get(kname)
        if ko and len(ko.data.polygons) > 2000:
            act(ko)
            m = ko.modifiers.new('dec', 'DECIMATE')
            m.ratio = kr
            bpy.ops.object.modifier_apply(modifier='dec')
    # Save scaled JPEGs to disk and reload so Blender exports compact JPEGs (not raw PNGs)
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 80
    photo_img.scale(512, 512)
    photo_mob_jpg = os.path.join(DIR, f'{LOOK}-v3-base-mob.jpg')
    photo_img.save_render(photo_mob_jpg, scene=sc)
    photo_mob = bpy.data.images.load(photo_mob_jpg, check_existing=False)

    nrm_img.scale(512, 512)
    nrm_mob_jpg = os.path.join(DIR, f'{LOOK}-v3-normal-mob.jpg')
    nrm_img.save_render(nrm_mob_jpg, scene=sc)
    nrm_mob = bpy.data.images.load(nrm_mob_jpg, check_existing=False)
    nrm_mob.colorspace_settings.name = 'Non-Color'
    for m in (mat_jacket, mat_trousers):
        for nd in m.node_tree.nodes:
            if nd.type == 'TEX_IMAGE':
                nd.image = nrm_mob if nd.image == nrm_img else photo_mob

    mobile_glb = os.path.join(MODELS, f'sobral-scan-{LOOK}-v3-mobile.glb')
    export_glb(mobile_glb, export_objs)


if __name__ == '__main__':
    main()
