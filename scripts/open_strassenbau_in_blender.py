"""Open the Strassenbau scan look in Blender, recoloured as on the site.

Imports the uv1 GLB and rebuilds, as Blender shader nodes, what the site's
zone shader does (src/core/viewer.js applyFabricZones) on the jacket and the
trousers:

    zones   = strassenbau-zones.png via the second UV layer (SobralUV; the
              importer names it UVMap.001): R primary, G tape, B navy
    shade   = strassenbau-zones-shade.png via SobralUV, x shadeScale
    navy field: vertex attribute _SobralSec, its 0.5 contour is the panel
            edge; values above 1.5 (mobile jacket) mean the field alone
            draws the navy and the zone map's navy reads primary
    colour  = R*tint*shade + G*tape*clamp(shade, .75, 1.25)
            + B*tint2*shade + (1-R-G-B)*scan photo

Usage (GUI):
    blender --python scripts/open_strassenbau_in_blender.py
    blender --python scripts/open_strassenbau_in_blender.py -- --mobile --palette "Leuchtrot / Schwarz"
Options after "--":
    --mobile            the mobile GLB
    --palette NAME      one of PALETTES (default Leuchtgelb / Marineblau)
    --render PATH       render a front view to PATH and quit (headless check)
"""
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, 'public', 'models')
ZONES = os.path.join(MODELS, 'masks', 'strassenbau-zones.png')
SHADE = os.path.join(MODELS, 'masks', 'strassenbau-zones-shade.png')
MESHES = ('Worker_fabric_primary', 'Worker_trousers')

# same as src/core/products.js (sobral_scan_strassenbau)
PALETTES = {
    'Leuchtgelb / Marineblau': ('#E4F21C', '#1E2740'),
    'Leuchtgelb / Schwarz': ('#EDF801', '#1D1D1B'),
    'Leuchtorange / Marineblau': ('#FE5500', '#1E2740'),
    'Leuchtrot / Schwarz': ('#FD062B', '#1D1D1B'),
}
TAPE = '#A9AAA6'
SHADE_SCALE = 1.25

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
mobile = '--mobile' in argv
palette = argv[argv.index('--palette') + 1] if '--palette' in argv else 'Leuchtgelb / Marineblau'
render_to = argv[argv.index('--render') + 1] if '--render' in argv else None
if palette not in PALETTES:
    sys.exit(f'unknown palette {palette!r}; one of: {", ".join(PALETTES)}')
glb = os.path.join(MODELS, 'sobral-scan-strassenbau-mobile-uv1.glb' if mobile else 'sobral-scan-strassenbau-uv1.glb')


def lin(hex_):
    """sRGB hex -> linear RGBA (three.js converts palette colours the same way)."""
    out = []
    for i in (1, 3, 5):
        c = int(hex_[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def image(path):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = 'Non-Color'
    return img


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
tint, tint2 = (lin(h) for h in PALETTES[palette])
tape = lin(TAPE)
zones_img, shade_img = image(ZONES), image(SHADE)


def build(mat, uv_name, attr_name):
    nt = mat.node_tree
    N, L = nt.nodes, nt.links
    bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
    photo = next((l.from_node for l in nt.links if l.to_socket == bsdf.inputs['Base Color'] and l.from_node.type == 'TEX_IMAGE'), None)

    def node(t, x, y, **kw):
        n = N.new(t); n.location = (x, y)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def math(op, a, b=None, x=0, y=0, clamp=False):
        n = node('ShaderNodeMath', x, y, operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def vmul(vec, fac, x, y):
        n = node('ShaderNodeVectorMath', x, y, operation='SCALE')
        L.new(vec, n.inputs[0]); L.new(fac, n.inputs['Scale'])
        return n.outputs[0]

    def vadd(a, b, x, y):
        n = node('ShaderNodeVectorMath', x, y, operation='ADD')
        L.new(a, n.inputs[0]); L.new(b, n.inputs[1])
        return n.outputs[0]

    def rgb(c, x, y):
        n = node('ShaderNodeRGB', x, y); n.outputs[0].default_value = c
        return n.outputs[0]

    X = -1800
    uvm = node('ShaderNodeUVMap', X, 200, uv_map=uv_name)
    zt = node('ShaderNodeTexImage', X + 200, 300, image=zones_img, interpolation='Linear')
    st = node('ShaderNodeTexImage', X + 200, 0, image=shade_img, interpolation='Linear')
    L.new(uvm.outputs[0], zt.inputs[0]); L.new(uvm.outputs[0], st.inputs[0])
    sep = node('ShaderNodeSeparateColor', X + 450, 300)
    L.new(zt.outputs['Color'], sep.inputs[0])
    r, g, b = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    sepS = node('ShaderNodeSeparateColor', X + 450, 0)
    L.new(st.outputs['Color'], sepS.inputs[0])
    shade = math('MULTIPLY', sepS.outputs[0], SHADE_SCALE, X + 650, 0)

    # navy field (_SobralSec)
    at = node('ShaderNodeAttribute', X + 200, -300, attribute_name=attr_name, attribute_type='GEOMETRY')
    w = at.outputs['Fac']
    only = math('GREATER_THAN', w, 1.5, X + 450, -300)
    w2 = math('SUBTRACT', w, math('MULTIPLY', only, 2.0, X + 650, -400), X + 850, -300)
    sec = math('GREATER_THAN', w2, 0.5, X + 1050, -300)
    # field-only: the zone map's navy reads primary
    r = math('ADD', r, math('MULTIPLY', b, only, X + 650, 450), X + 850, 450)
    b = math('MULTIPLY', b, math('SUBTRACT', 1.0, only, X + 650, 150), X + 850, 150)
    # the field paints navy over primary
    b = math('ADD', b, math('MULTIPLY', r, sec, X + 1050, 150), X + 1250, 150)
    r = math('MULTIPLY', r, math('SUBTRACT', 1.0, sec, X + 1050, 450), X + 1250, 450)
    keep = math('SUBTRACT', math('SUBTRACT', math('SUBTRACT', 1.0, r, X + 1450, -100), g, X + 1600, -100), b, X + 1750, -100, clamp=True)

    tshade = math('MAXIMUM', math('MINIMUM', shade, 1.25, X + 850, -100), 0.75, X + 1050, -100)
    c = vmul(rgb(tint, X + 1250, 650), math('MULTIPLY', r, shade, X + 1450, 650), X + 1650, 650)
    c = vadd(c, vmul(rgb(tape, X + 1250, 850), math('MULTIPLY', g, tshade, X + 1450, 850), X + 1650, 850), X + 1850, 700)
    c = vadd(c, vmul(rgb(tint2, X + 1250, 1050), math('MULTIPLY', b, shade, X + 1450, 1050), X + 1650, 1050), X + 2050, 800)
    if photo is not None:
        c = vadd(c, vmul(photo.outputs['Color'], keep, X + 1950, 300), X + 2250, 600)
    L.new(c, bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.85


done = []
for ob in bpy.data.objects:
    if ob.type != 'MESH' or ob.name.split('.')[0] not in MESHES:
        continue
    # the glTF importer names them UVMap.001 and _SOBRALSEC
    uvs = ob.data.uv_layers
    uv_name = (uvs.get('SobralUV') or (uvs[1] if len(uvs) > 1 else uvs[0])).name
    attr = next((a.name for a in ob.data.attributes if a.name.lower().lstrip('_') == 'sobralsec'), '_SobralSec')
    if attr not in ob.data.attributes:
        print(f'WARNING {ob.name}: no _SobralSec attribute, navy-field panels will read primary')
    for slot in ob.material_slots:
        if slot.material and slot.material.use_nodes and slot.material.name not in done:
            build(slot.material, uv_name, attr)
            done.append(slot.material.name)
print(f'OPENED {os.path.basename(glb)} palette {palette!r}, materials: {", ".join(done) or "none"}')

# Material preview in every 3D view
for area in (bpy.context.screen.areas if bpy.context.screen else []):
    if area.type == 'VIEW_3D':
        area.spaces[0].shading.type = 'MATERIAL'

if render_to:
    import math as m
    from mathutils import Vector
    sc = bpy.context.scene
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    sc.collection.objects.link(cam)
    cam.data.lens = 50
    target = Vector((0, 0, 0.35))
    cam.location = Vector((0, -1.4, 0.35))
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy = 3.0; sun.rotation_euler = (m.radians(50), 0, m.radians(20))
    sc.collection.objects.link(sun)
    sc.world = sc.world or bpy.data.worlds.new('w')
    sc.world.use_nodes = True
    sc.world.node_tree.nodes['Background'].inputs[1].default_value = 0.6
    sc.camera = cam
    sc.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
    sc.render.resolution_x, sc.render.resolution_y = 600, 900
    sc.render.filepath = render_to
    bpy.ops.render.render(write_still=True)
    print('RENDERED', render_to)
    sys.exit(0)
