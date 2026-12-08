"""Elektriker override of scripts/garments/v3/fit_helmet.py.

The Elektriker look wears the plain KASK PRIMERO AIR EN 397 (WHE00113, orange),
not the HI VIZ variant (WHE00114) the shared step was written for: the
sobral.ch photo shows no reflective stickers, only the black KASK logo (the
scan helmet carries it on the front). So this copy
  * leaves out the crown, side and front-notch reflective decals,
  * keeps the front KASK logo decal and pushes the scan helmet's front
    (embossed KASK, part of Worker_neutral) behind the CAD shell, where it
    poked through and doubled the decal; makes the lamp clips and the rear
    KASK emboss black (white in the shared step; black in the product photo),
  * hides the scan's helmet harness (Worker_neutral_helmet_trim) with the
    scan helmet: the CAD helmet brings its own liner and chinstrap,
  * imports v3_common from scripts/garments/v3 (two folders up).

Garment pipeline v3, step 2a: fit clean CAD KASK PRIMERO AIR HI VIZ helmet
(public/models/sobral-whe00113.glb) onto the scan head, add HI-VIZ reflective
stickers and front KASK logo, and preserve Worker_boots detailed textures.

Usage:
    blender -b assets-src/strassenbau-v3/strassenbau-v3.blend \
        --python scripts/garments/v3/fit_helmet.py -- strassenbau
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

argv = sys.argv[sys.argv.index('--') + 1:]
LOOK = argv[0] if argv else 'strassenbau'
DIR = os.path.dirname(bpy.data.filepath)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from v3_common import ROOT  # noqa: E402
KASK_GLB = os.path.join(ROOT, 'public', 'models', 'sobral-whe00113.glb')


def act(*objs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]


def make_flat_mat(name, rgba, roughness=0.4, metalness=0.0, role='neutral'):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metalness
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(bsdf.outputs[0], out.inputs['Surface'])
    m['sobralRole'] = role
    return m


def make_kask_front_logo_tex(path):
    """Generate crisp anti-aliased transparent PNG for the black KASK front logo."""
    W, H = 512, 192
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    def fill_poly(pts, mask):
        n = len(pts)
        inside = np.zeros_like(mask)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            cond = ((y1 > yy) != (y2 > yy)) & (xx < (x2 - x1) * (yy - y1) / ((y2 - y1) if abs(y2 - y1) > 1e-6 else 1e-6) + x1)
            inside ^= cond
        return mask | inside

    m = np.zeros((H, W), dtype=bool)
    # K left
    m = fill_poly([(30, 32), (56, 32), (56, 160), (30, 160)], m)
    m = fill_poly([(56, 94), (104, 32), (134, 32), (78, 98)], m)
    m = fill_poly([(56, 94), (78, 90), (136, 160), (106, 160)], m)
    # A (chevron)
    m = fill_poly([(145, 160), (186, 32), (212, 32), (171, 160)], m)
    m = fill_poly([(186, 32), (212, 32), (253, 160), (227, 160)], m)
    # S
    m = fill_poly([(268, 32), (358, 32), (358, 56), (268, 56)], m)
    m = fill_poly([(268, 32), (294, 32), (294, 106), (268, 106)], m)
    m = fill_poly([(268, 84), (358, 84), (358, 108), (268, 108)], m)
    m = fill_poly([(332, 84), (358, 84), (358, 160), (332, 160)], m)
    m = fill_poly([(268, 136), (358, 136), (358, 160), (268, 160)], m)
    # K right
    m = fill_poly([(378, 32), (404, 32), (404, 160), (378, 160)], m)
    m = fill_poly([(404, 94), (452, 32), (482, 32), (426, 98)], m)
    m = fill_poly([(404, 94), (426, 90), (484, 160), (454, 160)], m)

    rgba = np.zeros((H, W, 4), np.float32)
    rgba[..., :3] = 0.02
    rgba[..., 3] = m.astype(np.float32)
    im = bpy.data.images.new('kask_logo_tmp', W, H, alpha=True)
    im.pixels.foreach_set(rgba[::-1].ravel())
    im.filepath_raw = path
    im.file_format = 'PNG'
    im.save()
    bpy.data.images.remove(im)
    return path


def surface_patch_from_uv_grid(name, shell_obj, pts_grid, offset=0.0005, mat=None, uvs_grid=None):
    """Project a (ny, nx, 3) grid of ray origins/directions onto shell_obj and build a smooth decal patch."""
    ny, nx = pts_grid.shape[:2]
    deps = bpy.context.evaluated_depsgraph_get()
    verts = []
    uvs = []
    faces = []
    idx_map = {}

    for iy in range(ny):
        for ix in range(nx):
            orig, direction = pts_grid[iy, ix]
            ok, loc, nrm, _ = shell_obj.ray_cast(Vector(orig), Vector(direction))
            if ok:
                idx_map[(iy, ix)] = len(verts)
                verts.append(loc + nrm.normalized() * offset)
                if uvs_grid is not None:
                    uvs.append(uvs_grid[iy, ix])
                else:
                    uvs.append((ix / max(nx - 1, 1), 1.0 - iy / max(ny - 1, 1)))

    for iy in range(ny - 1):
        for ix in range(nx - 1):
            k = [(iy, ix), (iy, ix + 1), (iy + 1, ix + 1), (iy + 1, ix)]
            if all(p in idx_map for p in k):
                faces.append([idx_map[p] for p in k])

    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if uvs:
        uvl = me.uv_layers.new(name='UVMap')
        for p in me.polygons:
            for li, vi in zip(p.loop_indices, p.vertices):
                uvl.data[li].uv = uvs[vi]
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    act(obj)
    bpy.ops.object.shade_smooth()
    return obj


def main():
    # re-run on a blend that already has the CAD helmet: fit to the kept scan
    # helmet again (the shared step would take the CAD helmet for the scan)
    prev_scan = bpy.data.objects.get('Worker_helmet_scan')
    if prev_scan:
        cad = bpy.data.objects.get('Worker_helmet')
        if cad:
            bpy.data.objects.remove(cad, do_unlink=True)
        prev_scan.name = 'Worker_helmet'
    scan_helmet = bpy.data.objects.get('Worker_helmet')
    if scan_helmet:
        mw = np.array(scan_helmet.matrix_world)
        co_scan = np.array([v.co for v in scan_helmet.data.vertices]) @ mw[:3, :3].T + mw[:3, 3]
        scan_lo, scan_hi = co_scan.min(0), co_scan.max(0)
        scan_helmet.name = 'Worker_helmet_scan'
        scan_helmet.hide_render = True
        scan_helmet.hide_set(True)
    trim = bpy.data.objects.get('Worker_neutral_helmet_trim')
    if trim:
        trim.name = 'Worker_neutral_helmet_trim_scan'
        trim.hide_render = True
        trim.hide_set(True)
    else:
        scan_lo = np.array([-0.1097, -0.1482, 0.7956])
        scan_hi = np.array([0.1052, 0.1215, 0.9496])

    # Remove old KASK_* objects if re-running
    for o in list(bpy.data.objects):
        if o.name.startswith('KASK_') or o.name == 'Worker_helmet':
            bpy.data.objects.remove(o, do_unlink=True)

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=KASK_GLB)
    kask_objs = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    # Clean any non-mesh parent empties created by glTF import
    kask_empties = [o for o in bpy.data.objects if o not in before and o.type != 'MESH']

    # Remove demo Sobral prints from standalone helmet
    drop_names = {'Print_HejRear', 'Print_SobralFront', 'Print_WearSideA', 'Print_WorkSideA'}
    kept = []
    for o in kask_objs:
        if any(o.name.startswith(d) for d in drop_names):
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            kept.append(o)

    # Bake world transforms and compute OuterShell bounds
    for o in kept:
        act(o)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for e in kask_empties:
        bpy.data.objects.remove(e, do_unlink=True)

    outer = next(o for o in kept if o.name.startswith('OuterShell'))
    co_cad = np.array([v.co for v in outer.data.vertices])
    cad_lo, cad_hi = co_cad.min(0), co_cad.max(0)

    # Align CAD OuterShell onto scan helmet bounds (slight backward/downward fit to match head)
    scale_xy = (scan_hi[0] - scan_lo[0]) / (cad_hi[0] - cad_lo[0]) * 1.01
    scale_z = scale_xy
    cad_center = (cad_lo + cad_hi) / 2
    scan_center = (scan_lo + scan_hi) / 2

    # Slight forward tilt (-3 deg around X) to match head pitch
    rot = Euler((math.radians(-3.5), 0.0, 0.0), 'XYZ').to_matrix().to_4x4()
    offset = Vector((
        scan_center[0] - cad_center[0] * scale_xy,
        scan_center[1] - cad_center[1] * scale_xy + 0.002,
        scan_hi[2] - cad_hi[2] * scale_z - 0.003,
    ))

    for o in kept:
        base = o.name.split('.')[0]
        is_strap = base in ('ChinStrap', 'ChinBuckle_Black', 'ChinBuckle_OrangeRelease', 'StrapHardware')
        for v in o.data.vertices:
            p = Vector((v.co.x * scale_xy, v.co.y * scale_xy, v.co.z * scale_z))
            if is_strap and p.z < 0.0:
                # Pull chinstrap loop up ~26% and back to hug the scan jawline cleanly on side profiles
                p.z *= 0.74
                p.y += 0.016 * (-p.z / 0.17)
            p = rot @ p + offset
            v.co = p
        o.data.update()

    # Materials: shell -> 'helmet', everything else -> neutral/dark/white/orange non-tinted
    mat_shell = make_flat_mat('helmet', (1.0, 0.16, 0.0, 1.0), roughness=0.25, metalness=0.05, role='helmet')
    mat_refl = make_flat_mat('kask_reflector', (0.62, 0.64, 0.65, 1.0), roughness=0.28, metalness=0.25, role='kask_fixed')
    mat_dark = make_flat_mat('kask_hardware', (0.04, 0.04, 0.045, 1.0), roughness=0.45, metalness=0.05, role='kask_fixed')
    mat_strap = make_flat_mat('kask_strap', (0.03, 0.03, 0.035, 1.0), roughness=0.80, metalness=0.0, role='kask_fixed')
    mat_orange_clip = make_flat_mat('kask_buckle_orange', (0.95, 0.25, 0.02, 1.0), roughness=0.35, metalness=0.0, role='kask_fixed')
    mat_white = make_flat_mat('kask_clips_white', (0.88, 0.89, 0.90, 1.0), roughness=0.35, metalness=0.0, role='kask_fixed')

    shell_parts = []
    other_parts = []
    for o in kept:
        base = o.name.split('.')[0]
        if base in ('OuterShell', 'CrownMouldLine', 'VentDeflectors'):
            o.data.materials.clear()
            o.data.materials.append(mat_shell)
            shell_parts.append(o)
        elif base in ('LampClip_Front_A', 'LampClip_Front_B', 'LampClip_Rear_A', 'LampClip_Rear_B', 'KASK_Emboss'):
            # PRIMERO AIR orange (sobral.ch photo): black lamp clips and logo
            o.data.materials.clear()
            o.data.materials.append(mat_dark)
            other_parts.append(o)
        elif base in ('ChinBuckle_OrangeRelease',):
            o.data.materials.clear()
            o.data.materials.append(mat_orange_clip)
            other_parts.append(o)
        elif base in ('ChinStrap',):
            o.data.materials.clear()
            o.data.materials.append(mat_strap)
            other_parts.append(o)
        else:
            o.data.materials.clear()
            o.data.materials.append(mat_dark)
            other_parts.append(o)

    # Merge OuterShell + CrownMouldLine + VentDeflectors into 'Worker_helmet'
    act(*shell_parts)
    bpy.ops.object.join()
    wh = bpy.context.view_layer.objects.active
    wh.name = 'Worker_helmet'

    # Rename other parts cleanly with KASK_ prefix
    for o in other_parts:
        if not o.name.startswith('KASK_'):
            o.name = 'KASK_' + o.name.split('.')[0]

    # Add HI-VIZ Reflective Stickers & Front KASK Logo onto Worker_helmet surface
    wco = np.array([v.co for v in wh.data.vertices])
    wc = (wco.min(0) + wco.max(0)) / 2

    # 1) Front KASK logo patch (forehead: y ~ front, z ~ 0.865..0.900)
    logo_png = make_kask_front_logo_tex(os.path.join(DIR, 'kask-front-logo.png'))
    logo_img = bpy.data.images.load(logo_png, check_existing=False)
    mat_logo = bpy.data.materials.new('kask_front_logo')
    mat_logo.use_nodes = True
    mat_logo['sobralRole'] = 'neutral'
    nt = mat_logo.node_tree; nt.nodes.clear()
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = logo_img; tex.extension = 'CLIP'
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Roughness'].default_value = 0.35
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(tex.outputs['Alpha'], bsdf.inputs['Alpha'])
    nt.links.new(bsdf.outputs[0], out.inputs['Surface'])
    mat_logo.blend_method = 'BLEND' if hasattr(mat_logo, 'blend_method') else 'HASHED'

    ny, nx = 10, 24
    xs = np.linspace(-0.040, 0.040, nx)
    zs = np.linspace(wc[2] + 0.010, wc[2] - 0.016, ny)
    grid_logo = np.zeros((ny, nx, 2, 3), np.float64)
    for iy, z in enumerate(zs):
        for ix, x in enumerate(xs):
            grid_logo[iy, ix, 0] = (x, wc[1] - 0.25, z)
            grid_logo[iy, ix, 1] = (-x * 0.2, 1.0, 0.0)
    surface_patch_from_uv_grid('KASK_Logo_Front', wh, grid_logo, offset=0.0006, mat=mat_logo)
    # the scan's own helmet front (the embossed KASK of the scanned helmet)
    # is part of Worker_neutral and pokes up to 2 cm through the CAD shell
    # over the forehead (ray probe: x -0.025..0.05, z 0.85..0.873). Push those
    # neutral vertices just behind the CAD shell's front surface.
    wn = bpy.data.objects.get('Worker_neutral')
    if wn:
        hinv = wh.matrix_world.inverted()
        nmw = wn.matrix_world
        ninv = nmw.inverted()
        moved = 0
        for v in wn.data.vertices:
            g = nmw @ v.co
            if not (-0.05 < g.x < 0.075 and 0.840 < g.z < 0.890 and g.y < wc[1] - 0.06):
                continue
            o = hinv @ Vector((g.x, g.y - 0.3, g.z))
            d = (hinv.to_3x3() @ Vector((0, 1, 0))).normalized()
            ok, loc, nor, idx = wh.ray_cast(o, d)
            if not ok:
                continue
            hy = (wh.matrix_world @ loc).y
            if g.y < hy + 0.003:
                v.co = ninv @ Vector((g.x, hy + 0.004, g.z))
                moved += 1
        wn.data.update()
        print('neutral verts pushed behind the helmet front:', moved)

    # (no HI-VIZ reflective decals on the plain PRIMERO AIR)

    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
    print('FITTED KASK PRIMERO AIR -> Worker_helmet + front logo (no HI-VIZ decals)')


if __name__ == '__main__':
    main()
