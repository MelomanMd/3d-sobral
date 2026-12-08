"""Garment pipeline, step 1: clean garment meshes with a paint layout.

The scan's garment meshes are triangle soup (thousands of loose pieces,
folded faces, doubled layers), so nothing laid out on them stays clean.
Here each garment becomes a closed, even shell with the scan's shape:

    scan garment -> drop degenerate faces -> solidify (GARMENT_THICKNESS)
    -> voxel remesh (VOXEL) -> drop loose bits -> decimate -> light smooth
    -> joined, one Smart UV layout 'PaintUV' for all garments of the look
       (the site reads one zone map per figure; desktop and mobile share it)

and the scan is baked onto that layout (Cycles, selected to active):

    <look>-photo.png   the scan photo (prints/labels keep it; paint reference)
    <look>-guess.png   first guess of the zone map, from the previous build
                       (zones + navy field of the *-uv1.glb), to be corrected
                       by hand in Blender (see paint_zones.py)
    <look>-shade.png   fold shading (the previous build's shade map)

Output: <out_dir>/<look>.blend with the figure, the shells named as the scan
garments, and the images above.

Usage:
    blender -b --python scripts/garments/build_garments.py -- \
        public/models/sobral-scan-strassenbau-uv1.glb assets-src/strassenbau-v2 strassenbau
"""
import math
import os
import sys

import bmesh
import bpy

argv = sys.argv[sys.argv.index('--') + 1:]
SRC_GLB, OUT_DIR, LOOK = argv[0], argv[1], argv[2]
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MASKS = os.path.join(ROOT, 'public', 'models', 'masks')
OLD_ZONES = os.path.join(MASKS, f'{LOOK}-zones.png')
OLD_SHADE = os.path.join(MASKS, f'{LOOK}-zones-shade.png')

GARMENTS = {                       # scan mesh -> target triangles (desktop)
    'Worker_fabric_primary': 200000,
    'Worker_trousers': 120000,
}
GARMENT_THICKNESS = 0.003          # m: the sheet gets this thick so it can be voxelised
VOXEL = 0.0025                     # m: voxel size of the shell
LOOSE_SHARE = 0.002                # voxel pieces smaller than this share of faces go
SMOOTH_ITERS = 2                   # light smoothing of the voxel steps
UV_SMOOTH_ITERS = 20               # smoothing of the copy that is unwrapped
TEX = 4096                         # px: baked maps
BAKE_RAY = 0.006                   # m: max ray distance shell <-> scan
BAKE_MARGIN = 16                   # px: island bleed

os.makedirs(OUT_DIR, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_GLB)


def act(*objs):
    for x in bpy.context.selected_objects:
        x.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[-1]


def drop_loose(o, share):
    bm = bmesh.new(); bm.from_mesh(o.data)
    seen, comps = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        st, c = [f], [f]; seen.add(f.index)
        while st:
            g = st.pop()
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index); st.append(h); c.append(h)
        comps.append(c)
    drop = [f for c in comps if len(c) < share * len(bm.faces) for f in c]
    bmesh.ops.delete(bm, geom=drop, context='FACES')
    bm.to_mesh(o.data); bm.free()
    return len(comps), len(drop)


def shell(src, target):
    o = src.copy(); o.data = src.data.copy(); o.data.materials.clear()
    bpy.context.scene.collection.objects.link(o)
    o.modifiers.clear()
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.0002)
    bm.to_mesh(o.data); bm.free()
    act(o)
    m = o.modifiers.new('solid', 'SOLIDIFY')
    m.thickness = GARMENT_THICKNESS; m.offset = 0.0; m.use_even_offset = False; m.use_quality_normals = True
    bpy.ops.object.modifier_apply(modifier='solid')
    o.data.remesh_voxel_size = VOXEL
    bpy.ops.object.voxel_remesh()
    nc, nd = drop_loose(o, LOOSE_SHARE)
    m = o.modifiers.new('dec', 'DECIMATE'); m.ratio = min(1.0, target / max(len(o.data.polygons) * 2, 1))
    bpy.ops.object.modifier_apply(modifier='dec')
    m = o.modifiers.new('sm', 'SMOOTH'); m.factor = 0.5; m.iterations = SMOOTH_ITERS
    bpy.ops.object.modifier_apply(modifier='sm')
    for uv in list(o.data.uv_layers):
        o.data.uv_layers.remove(uv)
    bpy.ops.object.shade_smooth()
    print(f'SHELL {src.name}: voxel pieces {nc} ({nd} faces dropped), {len(o.data.polygons)} faces')
    return o


# --- the source material, rebuilt as emission of one channel -------------
def lin_img(path, non_color):
    img = bpy.data.images.load(path, check_existing=True)
    if non_color:
        img.colorspace_settings.name = 'Non-Color'
    return img


def source_emission(src, what):
    """Make the scan garment's material emit one quantity: 'photo', 'guess'
    (zone RGB after the navy field, as the site shader computes it) or
    'shade'."""
    mat = src.data.materials[0]
    nt = mat.node_tree; N, L = nt.nodes, nt.links
    for n in [n for n in N if n.name.startswith('BK_')]:
        N.remove(n)
    out = next(n for n in N if n.type == 'OUTPUT_MATERIAL' and n.is_active_output)

    def node(t, **kw):
        n = N.new(t); n.name = 'BK_' + n.name
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def math_(op, a, b=None):
        n = node('ShaderNodeMath', operation=op)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    uvs = src.data.uv_layers
    sob = (uvs.get('SobralUV') or uvs[1]).name
    em = node('ShaderNodeEmission')
    if what == 'photo':
        tex = next(l.from_node for l in nt.links if l.to_node.type == 'BSDF_PRINCIPLED'
                   and l.to_socket.name == 'Base Color' and l.from_node.type == 'TEX_IMAGE')
        L.new(tex.outputs['Color'], em.inputs['Color'])
    else:
        uvm = node('ShaderNodeUVMap', uv_map=sob)
        img = node('ShaderNodeTexImage', image=lin_img(OLD_SHADE if what == 'shade' else OLD_ZONES, True))
        L.new(uvm.outputs[0], img.inputs[0])
        if what == 'shade':
            L.new(img.outputs['Color'], em.inputs['Color'])
        else:
            sep = node('ShaderNodeSeparateColor'); L.new(img.outputs['Color'], sep.inputs[0])
            r, g, b = sep.outputs[0], sep.outputs[1], sep.outputs[2]
            attr = next((a.name for a in src.data.attributes if a.name.lower().lstrip('_') == 'sobralsec'), None)
            if attr:
                w = node('ShaderNodeAttribute', attribute_name=attr, attribute_type='GEOMETRY').outputs['Fac']
                only = math_('GREATER_THAN', w, 1.5)
                sec = math_('GREATER_THAN', math_('SUBTRACT', w, math_('MULTIPLY', only, 2.0)), 0.5)
                r = math_('ADD', r, math_('MULTIPLY', b, only))
                b = math_('MULTIPLY', b, math_('SUBTRACT', 1.0, only))
                b = math_('ADD', b, math_('MULTIPLY', r, sec))
                r = math_('MULTIPLY', r, math_('SUBTRACT', 1.0, sec))
            comb = node('ShaderNodeCombineColor')
            L.new(r, comb.inputs[0]); L.new(g, comb.inputs[1]); L.new(b, comb.inputs[2])
            L.new(comb.outputs[0], em.inputs['Color'])
    L.new(em.outputs[0], out.inputs['Surface'])


shells = {}
for name, target in GARMENTS.items():
    src = bpy.data.objects.get(name)
    if src is None:
        continue
    shells[name] = shell(src, target)

# One layout for all garments of the look: the site reads one zone map for
# the whole figure. The shells are joined (a material slot per garment),
# laid out and baked together, then split again.
for k, (name, sh) in enumerate(shells.items()):
    mat = bpy.data.materials.new(f'{name}_slot'); sh.data.materials.append(mat)
act(*shells.values())
bpy.ops.object.join()
joint = bpy.context.view_layer.objects.active
joint.name = f'{LOOK}_garments'
uv = joint.data.uv_layers.new(name='PaintUV'); joint.data.uv_layers.active = uv
# The voxel shell is bumpy at the voxel scale: unwrapped as is, every bump
# starts an island (thousands of crumbs, a quarter of the sheet used). A
# smoothed copy with the same topology unwraps into large islands; its UVs
# go back to the shell.
flat = joint.copy(); flat.data = joint.data.copy(); bpy.context.scene.collection.objects.link(flat)
act(flat)
m = flat.modifiers.new('sm', 'SMOOTH'); m.factor = 1.0; m.iterations = UV_SMOOTH_ITERS
bpy.ops.object.modifier_apply(modifier='sm')
flat.data.uv_layers.active = flat.data.uv_layers['PaintUV']
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.0, area_weight=0.0)
bpy.ops.uv.pack_islands(margin=0.0015, rotate=True, shape_method='CONCAVE')
bpy.ops.object.mode_set(mode='OBJECT')
buf = [0.0] * (len(flat.data.loops) * 2)
flat.data.uv_layers['PaintUV'].data.foreach_get('uv', buf)
uv.data.foreach_set('uv', buf)
bpy.data.objects.remove(flat, do_unlink=True)
act(joint)
me = joint.data
a3 = sum(p.area for p in me.polygons)
uvd = [0.0] * (len(me.loops) * 2); uv.data.foreach_get('uv', uvd)
a2 = 0.0
for p in me.polygons:
    ids = list(p.loop_indices); u0 = uvd[ids[0] * 2:ids[0] * 2 + 2]
    for a, b in zip(ids[1:-1], ids[2:]):
        ua, ub = uvd[a * 2:a * 2 + 2], uvd[b * 2:b * 2 + 2]
        a2 += abs((ua[0] - u0[0]) * (ub[1] - u0[1]) - (ub[0] - u0[0]) * (ua[1] - u0[1])) / 2
print(f'LAYOUT {joint.name}: {len(me.polygons)} faces, uv fill {a2:.3f}, {math.sqrt(a2 * TEX * TEX / (a3 * 1e6)):.2f} px/mm at {TEX}')

srcs = [bpy.data.objects[n] for n in shells]
for what, non_color in (('photo', False), ('guess', True), ('shade', True)):
    for src in srcs:
        source_emission(src, what)
    img = bpy.data.images.new(f'{LOOK}-{what}', TEX, TEX, alpha=False)
    if non_color:
        img.colorspace_settings.name = 'Non-Color'
    for m in joint.data.materials:
        m.use_nodes = True
        tn = m.node_tree.nodes.get('BAKE_TARGET') or m.node_tree.nodes.new('ShaderNodeTexImage')
        tn.name = 'BAKE_TARGET'; tn.image = img; m.node_tree.nodes.active = tn
    act(*srcs, joint)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 1; sc.cycles.device = 'CPU'
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.cage_extrusion = BAKE_RAY / 2
    sc.render.bake.max_ray_distance = BAKE_RAY
    sc.render.bake.margin = BAKE_MARGIN
    sc.render.bake.target = 'IMAGE_TEXTURES'
    bpy.ops.object.bake(type='EMIT')
    img.filepath_raw = os.path.join(OUT_DIR, f'{LOOK}-{what}.png'); img.file_format = 'PNG'
    img.save()
    print(f'BAKED {what}')

# split by garment again
act(joint)
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.separate(type='MATERIAL')
bpy.ops.object.mode_set(mode='OBJECT')
for o in list(bpy.context.selected_objects):
    m = o.data.materials[o.data.polygons[0].material_index] if o.data.polygons else None
    if m and m.name.endswith('_slot'):
        shells[m.name[:-5]] = o
        o.data.materials.clear()

# the shells take the scan garments' names; the scan garments are kept hidden
for name, sh in shells.items():
    src = bpy.data.objects[name]
    src.name = name + '_scan'; src.hide_render = True; src.hide_set(True)
    sh.name = name
    sh.data.materials.clear()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, f'{LOOK}.blend'))
print('SAVED', os.path.join(OUT_DIR, f'{LOOK}.blend'))
