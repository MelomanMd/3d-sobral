"""Schreiner v3 hardware: hidden filler geometry (no visible add-ons).

The scan trousers end exactly where the vest starts (no overlap) and the
figure has no torso under the vest, so after the clean hem cut you could see
through the waist. HW_waist_filler is a dark tube that follows the vest hem
line, inset 4 mm inside both the vest and the trousers, from 3.5 cm below the
hem to 3 cm above it. It reads as the dark waistband / shirt between the two
garments. UVs on the fixed black swatch (does not take the palette colour).

    blender -b assets-src/schreiner-v3/schreiner-v3.blend --python scripts/garments/v3/looks/schreiner/hardware.py -- schreiner
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import json  # noqa: E402

import numpy as np  # noqa: E402
from schreiner_common import SWATCH_UV, TORSO_YC, cuff_z, vest_hem_z  # noqa: E402

LAYOUT_JSON = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..', '..', 'assets-src', 'schreiner-layout.json'))


def act(*objs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]


def set_uv(obj, key):
    me = obj.data
    uvl = me.uv_layers.get('PaintUV') or me.uv_layers.new(name='PaintUV')
    u0, v0, u1, v1 = SWATCH_UV[key]
    c = (0.5 * (u0 + u1), 0.5 * (v0 + v1))
    for l in uvl.data:
        l.uv = c
    me.uv_layers.active = uvl
    uvl.active_render = True


def inner_radius(objs, o, d, z):
    """Smallest distance from the axis point o to the shells along d."""
    best = None
    for ob in objs:
        ok, hit, _, _ = ob.ray_cast(o, d)
        if ok:
            r = (Vector((hit.x, hit.y, 0)) - Vector((o.x, o.y, 0))).length
            best = r if best is None else min(best, r)
    return best


def make_waist_filler(vest, trousers):
    na = 96
    offs = [-0.035, -0.02, -0.008, 0.0, 0.010, 0.020, 0.030]
    bm = bmesh.new()
    rings = []
    for dz in offs:
        ring = []
        for i in range(na):
            phi = 360.0 * i / na - 180.0
            a = math.radians(phi)
            d = Vector((math.sin(a), -math.cos(a), 0.0))
            z = vest_hem_z(phi) + dz
            o = Vector((0.0, TORSO_YC, z))
            rs = [r for r in (inner_radius([vest], o, d, z), inner_radius([trousers], o, d, z)) if r is not None]
            r = (min(rs) if rs else 0.15) - 0.004
            ring.append(bm.verts.new(o + d * max(r, 0.06)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        for i in range(na):
            j = (i + 1) % na
            bm.faces.new((rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('HW_waist_filler')
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new('HW_waist_filler', me)
    bpy.context.scene.collection.objects.link(obj)
    set_uv(obj, 'black_hw')
    act(obj); bpy.ops.object.shade_smooth()
    return obj


def tuck_boot_tops(boots, trousers):
    """The scan boot tops reach 1-4 cm above the trouser cuff on the outer
    side and poke through the leg there (ragged dark scraps). Boot vertices
    above the cuff line - 12 mm are pulled in towards the leg centre to 4 mm
    inside the trouser tube (no repaint; the texture rides along)."""
    L = json.load(open(LAYOUT_JSON))
    me = boots.data
    mw = np.array(boots.matrix_world); inv = np.linalg.inv(mw)
    co = np.array([v.co[:] for v in me.vertices])
    cw = co @ mw[:3, :3].T + mw[:3, 3]
    moved = 0
    for name, sgn in (('leg_negX', -1), ('leg_posX', 1)):
        l = L[name]
        zs, cx, cy = np.array(l['centre_z']), np.array(l['centre_x']), np.array(l['centre_y'])
        for i in np.flatnonzero(sgn * cw[:, 0] > 0):
            p = cw[i]
            c = np.array([np.interp(p[2], zs, cx), np.interp(p[2], zs, cy)])
            phi = math.degrees(math.atan2(p[0] - c[0], -(p[1] - c[1])))
            zc = cuff_z(phi)
            w = max(0.0, min(1.0, (p[2] - (zc - 0.012)) / 0.010))
            if w <= 0.0:
                continue
            d2 = p[:2] - c; r = float(np.hypot(*d2))
            if r < 1e-4:
                continue
            o = Vector((c[0], c[1], p[2])); dirv = Vector((d2[0] / r, d2[1] / r, 0.0))
            ok, hit, _, _ = trousers.ray_cast(o, dirv)
            if not ok:
                continue
            r_in = (Vector((hit.x, hit.y, 0)) - Vector((c[0], c[1], 0))).length - 0.004
            if r <= r_in:
                continue
            r_new = r + (max(r_in, 0.02) - r) * w * w * (3 - 2 * w)
            q = np.array([c[0] + d2[0] / r * r_new, c[1] + d2[1] / r * r_new, p[2], 1.0])
            me.vertices[i].co = (inv @ q)[:3].tolist()
            moved += 1
    me.update()
    print(f'  BOOTS tops tucked into the trouser cuffs: {moved} verts')


def main():
    for o in list(bpy.data.objects):
        if o.name.startswith('HW_'):
            bpy.data.objects.remove(o, do_unlink=True)
    vest = bpy.data.objects['Worker_fabric_primary']
    trousers = bpy.data.objects['Worker_trousers']
    filler = make_waist_filler(vest, trousers)
    tuck_boot_tops(bpy.data.objects['Worker_boots'], trousers)
    filler.name = 'HW_trousers'          # build_web_v3 joins HW_trousers into Worker_trousers
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
    print(f'ADDED hardware: HW_trousers (waist filler, {len(filler.data.polygons)} polys)')


if __name__ == '__main__':
    main()
