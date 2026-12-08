"""Garment pipeline, step 3: the web files.

From the look's .blend (build_garments.py, zones painted with paint_zones.py):

  public/models/sobral-scan-<look>-v2.glb         desktop figure
  public/models/sobral-scan-<look>-v2-mobile.glb  mobile figure: the mobile
        scan's body/helmet/boots with the same garment shells, decimated,
        so both read the same maps (no second layout, no matching)
  public/models/masks/<look>-v2-zones.png         zone map (PaintUV)
  public/models/masks/<look>-v2-shade.png         fold shading (PaintUV)

The garments keep their scan materials (role names/extras), with the baked
photo as base colour on PaintUV; TEXCOORD_1 is the same layout, which the
site's zone shader reads.

Usage:
    blender -b assets-src/strassenbau-v2/strassenbau.blend --python scripts/garments/build_web.py -- strassenbau
"""
import os
import shutil
import sys

import bpy

argv = sys.argv[sys.argv.index('--') + 1:]
LOOK = argv[0]
DIR = os.path.dirname(bpy.data.filepath)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODELS = os.path.join(ROOT, 'public', 'models')
MOBILE_SRC = os.path.join(MODELS, f'sobral-scan-{LOOK}-mobile.glb')
GARMENTS = ('Worker_fabric_primary', 'Worker_trousers')
MOBILE_RATIO = 0.3     # garment shells on mobile: share of desktop faces
PHOTO_JPEG_Q = 88


def act(*objs):
    for x in bpy.context.selected_objects:
        x.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]


def src_path(name):
    return os.path.join(DIR, f'{LOOK}-{name}.png')


# maps for the site
zones_src = src_path('zones') if os.path.exists(src_path('zones')) else src_path('guess')
os.makedirs(os.path.join(MODELS, 'masks'), exist_ok=True)
shutil.copyfile(zones_src, os.path.join(MODELS, 'masks', f'{LOOK}-v2-zones.png'))
shutil.copyfile(src_path('shade'), os.path.join(MODELS, 'masks', f'{LOOK}-v2-shade.png'))
print('ZONES from', os.path.basename(zones_src))

# baked photo as JPEG (embedded in the GLB)
photo = bpy.data.images.load(src_path('photo'), check_existing=True)
photo_jpg = os.path.join(DIR, f'{LOOK}-photo.jpg')
sc = bpy.context.scene
sc.render.image_settings.file_format = 'JPEG'
sc.render.image_settings.quality = PHOTO_JPEG_Q
photo.save_render(photo_jpg, scene=sc)
photo_web = bpy.data.images.load(photo_jpg, check_existing=True)


def web_material(scan_obj):
    """The scan garment's material (name + extras = role), its textures
    replaced by the baked photo on the first UV layer (PaintUV)."""
    mat = scan_obj.data.materials[0]
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    for n in [n for n in nt.nodes if n.type in ('TEX_IMAGE', 'NORMAL_MAP', 'UVMAP', 'SEPARATE_COLOR', 'SEPRGB', 'EMISSION', 'MATH', 'COMBINE_COLOR', 'ATTRIBUTE') or n.name.startswith('BK_') or n.name == 'BAKE_TARGET']:
        nt.nodes.remove(n)
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    nt.links.new(bsdf.outputs[0], out.inputs['Surface'])
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = photo_web
    nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.85
    bsdf.inputs['Metallic'].default_value = 0.0
    return mat


def prepare_shells():
    shells = []
    for name in GARMENTS:
        sh = bpy.data.objects.get(name); scan = bpy.data.objects.get(name + '_scan')
        if sh is None or scan is None:
            continue
        sh.data.materials.clear(); sh.data.materials.append(web_material(scan))
        uvs = sh.data.uv_layers
        for u in [u for u in uvs if u.name != 'PaintUV']:
            uvs.remove(u)
        uvs['PaintUV'].active_render = True
        two = uvs.new(name='SobralUV')                     # TEXCOORD_1 for the zone shader
        buf = [0.0] * (len(sh.data.loops) * 2)
        uvs['PaintUV'].data.foreach_get('uv', buf); two.data.foreach_set('uv', buf)
        uvs.active = uvs['PaintUV']
        shells.append(sh)
    return shells


def export(path, objs):
    act(*objs)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format='GLB', use_selection=True,
        export_draco_mesh_compression_enable=True,
        export_image_format='AUTO', export_yup=True, export_extras=True,
        export_attributes=False)
    print('WROTE', path, f'{os.path.getsize(path) / 1e6:.1f} MB')


shells = prepare_shells()
for name in GARMENTS:
    o = bpy.data.objects.get(name + '_scan')
    if o is not None:
        bpy.data.objects.remove(o, do_unlink=True)
for o in bpy.data.objects:                 # scratch objects from the build
    if o.type == 'MESH' and o.name.endswith('_slot'):
        bpy.data.objects.remove(o, do_unlink=True)
desktop_objs = [o for o in bpy.data.objects if o.type == 'MESH' and not o.hide_render]
for o in desktop_objs:
    o.hide_set(False)
export(os.path.join(MODELS, f'sobral-scan-{LOOK}-v2.glb'), desktop_objs)

# mobile: mobile scan figure + decimated shells
if os.path.exists(MOBILE_SRC):
    for o in desktop_objs:
        if o not in shells:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.orphans_purge(do_recursive=True)   # free the material names (roles) for the import
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=MOBILE_SRC)
    for o in [o for o in bpy.data.objects if o not in before]:
        if o.type == 'MESH' and o.name.split('.')[0] in GARMENTS:
            bpy.data.objects.remove(o, do_unlink=True)
    for sh in shells:
        act(sh)
        m = sh.modifiers.new('dec', 'DECIMATE'); m.ratio = MOBILE_RATIO
        bpy.ops.object.modifier_apply(modifier='dec')
    mob = [o for o in bpy.data.objects if o.type == 'MESH']
    export(os.path.join(MODELS, f'sobral-scan-{LOOK}-v2-mobile.glb'), mob)
