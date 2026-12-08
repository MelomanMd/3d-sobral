"""Gaertner v3 hardware + scan texture fixes, run on gaertner-v3.blend after
the unwrap (re-runnable: it removes its own HW_* objects and always starts
from the original images).

  * wrists: the hands (part of Worker_neutral) end in an open, ragged rim
    just below the rib cuffs; through the gap between rim and cuff one sees
    the inside of the hand (skin texture, light): a white fringe at both
    wrists (qa_pick: Worker_neutral). A rib-knit inner cuff (tape channel,
    so it takes the cuff colour) closes the gap: it hugs the wrist 1.5 mm
    off the skin from 1.2 cm below the sleeve hem to 1.2 cm up inside it.
  * armhole: at the wearer's right front armhole a small sleeve-cap fragment
    lies 2-3 mm over the torso cloth and shows as dark shards; sleeve-chart
    faces lying that close in front of torso-chart faces there are removed
    (the torso cloth under them is whole).
  * hood-back print (Worker_neutral_logo, cut from the scan): the scan shows
    a white HH workwear patch, the product (sobral.ch photos) a tonal dark HH
    with an orange slash: the overlay's RGBA is recoloured.
  * 3D zip pullers: front zip slider + rubber pull at the bottom of the
    wearer's left front edge, and one puller at the top of each hand-pocket
    zip. They sit on the torso shell (rays hit the torso chart only) and are
    lifted until no vertex is below the cloth.

Pieces use PaintUV on the fixed 'black_hw' swatch in the free atlas corner
(painted by blueprint_3d.py, ATLAS_SWATCH).

    blender -b assets-src/gaertner-v3/gaertner-v3.blend --python scripts/garments/v3/looks/gaertner/hardware.py -- gaertner
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from v3_common import ROOT, load_config  # noqa: E402

LOOK = 'gaertner'
CFG = load_config(LOOK)
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
TORSO_RECT = (0.03, 0.52, 0.47, 0.96)
SWATCH_BLACK = (0.08, 0.08)          # centre of the black_hw swatch (Blender UV), see blueprint ATLAS_SWATCH
SWATCH_KNIT = (0.14, 0.08)           # centre of the rib-knit swatch (tape channel), blueprint ATLAS_SWATCH_KNIT
TORSO_CY = 0.02
POCKET_ZIPS = ((-81.0, 0.118, 0.345), (75.0, 0.118, 0.345))


def act(*objs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# ---------------------------------------------------------------------------
# texture fixes
# ---------------------------------------------------------------------------
def image_rgba(img):
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    return px.reshape(h, w, 4)


def restore_neutral_image():
    """Earlier runs pointed the hands at a re-painted copy of the scan atlas: undo."""
    neutral = bpy.data.objects.get('Worker_neutral')
    if neutral is None:
        return
    mat = neutral.data.materials[0]
    src = mat.get('gaertner_wrist_src')
    if src and src in bpy.data.images:
        tex = next(n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE'
                   and any(l.to_socket.name == 'Base Color' for l in n.outputs[0].links))
        tex.image = bpy.data.images[src]
        del mat['gaertner_wrist_src']


def fix_hood_logo():
    logo = bpy.data.objects.get('Worker_neutral_logo')
    if logo is None:
        print('hood logo: none'); return
    mat = logo.data.materials[0]
    tex = next(n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE')
    img = tex.image
    src = bpy.data.images.get('hh_logo_scan')
    if src is None:                                  # keep the scan's patch once, as the source
        src = img.copy()
        src.name = 'hh_logo_scan'
        src.use_fake_user = True
        if not src.packed_file:
            src.pack()
    px = image_rgba(src).copy()
    r, g, b, a = px[..., 0], px[..., 1], px[..., 2], px[..., 3]
    red = np.clip((r - g) / 0.25, 0, 1) * (r > 0.35)
    # tonal print: a dark, slightly warm HH, half-transparent so it follows the
    # hood colour; the slash stays orange
    tone = np.array([0.075, 0.062, 0.062], np.float32)
    orange = np.array([0.93, 0.45, 0.15], np.float32)
    rgb = tone[None, None] * (1 - red[..., None]) + orange[None, None] * red[..., None]
    alpha = a * (0.55 * (1 - red) + 1.0 * red)
    px[..., :3] = rgb
    px[..., 3] = alpha
    img.pixels.foreach_set(px.ravel())
    img.pack()
    print(f'HOOD LOGO: tonal dark print ({int((a > 0.5).sum())} print texels)')


# ---------------------------------------------------------------------------
# zip pullers
# ---------------------------------------------------------------------------
def torso_bvh(jacket):
    me = jacket.data
    uvl = me.uv_layers['PaintUV']
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float64); me.vertices.foreach_get('co', co)
    mw = jacket.matrix_world
    co = co.reshape(-1, 3) @ np.array(mw.to_3x3()).T + np.array(mw.translation)
    luv = np.empty(len(me.loops) * 2, np.float64); uvl.data.foreach_get('uv', luv); luv = luv.reshape(-1, 2)
    u0, v0, u1, v1 = TORSO_RECT
    polys, keep_v = [], np.zeros(nv, bool)
    for p in me.polygons:
        c = luv[list(p.loop_indices)].mean(0)
        if u0 <= c[0] <= u1 and v0 <= c[1] <= v1:
            polys.append(tuple(p.vertices))
            keep_v[list(p.vertices)] = True
    bvh = BVHTree.FromPolygons([Vector(v) for v in co], polys)
    full = BVHTree.FromPolygons([Vector(v) for v in co], [tuple(p.vertices) for p in me.polygons])
    return bvh, full, co, keep_v


def frame_at(loc, n):
    n = n.normalized()
    up = Vector((0, 0, 1))
    up = (up - n * up.dot(n)).normalized()
    right = up.cross(n).normalized()
    return Matrix((right, up, n)).transposed().to_4x4()


def make_wrist_cuffs(jacket, neutral):
    """Rib-knit inner cuff per wrist, between the hand and the sleeve hem."""
    hem = CFG['sleeve_hem_z']
    nv = len(neutral.data.vertices)
    hco = np.empty(nv * 3, np.float64); neutral.data.vertices.foreach_get('co', hco)
    mw = neutral.matrix_world
    hco = hco.reshape(-1, 3) @ np.array(mw.to_3x3()).T + np.array(mw.translation)
    jfull = torso_bvh(jacket)[1]
    z0, z1 = hem - 0.012, hem + 0.012
    nz, na = 12, 48
    cuffs = []
    for side, lbl in ((-1, 'R'), (1, 'L')):
        hm = side * hco[:, 0] > 0.19
        bm = bmesh.new()
        rings = []
        for iz, z in enumerate(np.linspace(z0, z1, nz)):
            zb = min(z, hem - 0.002)              # inside the sleeve: hug the wrist where it is still visible
            band = hco[hm & (np.abs(hco[:, 2] - zb) < 0.005)]
            c0 = band[:, :2].mean(0)
            band = band[np.hypot(band[:, 0] - c0[0], band[:, 1] - c0[1]) < 0.065]
            cx, cy = band[:, :2].mean(0)
            ring = []
            for ia in range(na):
                a = 2 * math.pi * ia / na
                dx, dy = math.cos(a), math.sin(a)
                dots = (band[:, 0] - cx) * dx + (band[:, 1] - cy) * dy
                perp = np.abs(-(band[:, 0] - cx) * dy + (band[:, 1] - cy) * dx)
                near = (dots > 0) & (perp < 0.008)
                r_h = float(np.max(dots[near])) if near.any() else 0.03
                # 0.9 mm off the skin at the bottom edge (no sliver of the hand's
                # inside shows), 1.5 mm higher up; small rib ridges
                r = r_h + (0.0009 if iz < 2 else 0.0015) + 0.0004 * math.cos(24 * a)
                t_in = max(0.0, (z - hem) / 0.012)
                r += 0.002 * t_in
                if z > hem - 0.004:                    # stay 2 mm inside the sleeve wall
                    hit = jfull.ray_cast(Vector((cx, cy, z)), Vector((dx, dy, 0.0)), 0.2)
                    if hit[0] is not None:
                        dw = math.hypot(hit[0].x - cx, hit[0].y - cy)
                        r = max(min(r, dw - 0.002), r_h + 0.0008)
                ring.append(bm.verts.new((cx + dx * r, cy + dy * r, z)))
            rings.append(ring)
        for iz in range(nz - 1):
            for ia in range(na):
                bm.faces.new((rings[iz][ia], rings[iz][(ia + 1) % na], rings[iz + 1][(ia + 1) % na], rings[iz + 1][ia]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(f'HW_wristcuff_{lbl}')
        bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new(me.name, me)
        bpy.context.scene.collection.objects.link(ob)
        uvl = me.uv_layers.new(name='PaintUV')
        for l in uvl.data:
            l.uv = SWATCH_KNIT
        act(ob); bpy.ops.object.shade_smooth()
        cuffs.append(ob)
        print(f'WRIST CUFF {lbl}: z {z0:.3f}..{z1:.3f}, centre ({cx:.3f}, {cy:.3f})')
    return cuffs


def drop_armhole_overlap(jacket):
    """Delete sleeve-chart faces lying < 4.5 mm in front of torso-chart cloth at the front armholes."""
    bvh_t, _, co, _ = torso_bvh(jacket)
    me = jacket.data
    uvl = me.uv_layers['PaintUV']
    luv = np.empty(len(me.loops) * 2, np.float64); uvl.data.foreach_get('uv', luv); luv = luv.reshape(-1, 2)
    bm = bmesh.new(); bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    mwi = np.array(jacket.matrix_world)
    kill = []
    for f in bm.faces:
        c = luv[[l.index for l in f.loops]].mean(0)
        if not ((0.53 <= c[0] <= 0.73 or 0.77 <= c[0] <= 0.97) and 0.52 <= c[1] <= 0.96):
            continue
        p = co[[v.index for v in f.verts]].mean(0)
        if not (0.12 < abs(p[0]) < 0.23 and 0.38 < p[2] < 0.50 and p[1] < -0.02):
            continue
        hit = bvh_t.find_nearest(Vector(p), 0.0045)
        if hit[0] is None:
            continue
        # the fragment lies over the torso cloth, on its outer side (outward =
        # away from the body axis; the shell's winding is not reliable here)
        out = Vector((p[0], p[1] - TORSO_CY, 0.0)).normalized()
        if (Vector(p) - hit[0]).dot(out) > 0.0003:
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.to_mesh(me); bm.free(); me.update()
    print(f'ARMHOLE: removed {len(kill)} sleeve-cap faces lying on the torso cloth')


def box(name, sx, sy, sz, bevel):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, sx * 0.3, sy * 0.3, sz * 0.3), segments=2, affect='EDGES')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    uvl = me.uv_layers.new(name='PaintUV')
    for l in uvl.data:
        l.uv = SWATCH_BLACK
    return ob


def lift_clear(ob, bvh, n, clearance=0.0005):
    """Move ob along n until every vertex is >= clearance above the cloth."""
    me = ob.data
    worst = 0.0
    for v in me.vertices:
        p = ob.matrix_world @ v.co
        hit = bvh.ray_cast(p + n * 0.03, -n, 0.06)
        if hit[0] is None:
            continue
        h = (p - hit[0]).dot(n)
        worst = max(worst, clearance - h)
    if worst > 0:
        ob.matrix_world = Matrix.Translation(n * worst) @ ob.matrix_world
    return worst


def puller(name, loc, n, bvh, length, tilt_deg=0.0, slider=True):
    rot = frame_at(loc, n)
    parts = []
    if slider:
        s = box(name + '_slider', 0.0058, 0.0080, 0.0030, 0.0007)
        s.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation((0, 0, 0.0016))
        parts.append(s)
    # rubber pull: a rounded flat tab hanging from the slider, 10 deg off the cloth
    t = box(name + '_tab', 0.0068, length, 0.0022, 0.0010)
    t.matrix_world = (Matrix.Translation(loc) @ rot @ Euler((math.radians(10), 0, math.radians(tilt_deg))).to_matrix().to_4x4()
                      @ Matrix.Translation((0, -0.0030 - 0.5 * length, 0.0028)))
    parts.append(t)
    # the tab follows the cloth: lift each part off it
    lifts = [lift_clear(p, bvh, n) for p in parts]
    for p in parts:
        act(p); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    print(f'  {name}: at {tuple(round(c, 3) for c in loc)}, lift {", ".join(f"{l * 1000:.1f}" for l in lifts)} mm')
    return parts


def check_sleeve_gap(parts, full, n, name):
    """Count puller vertices with other cloth (a hanging sleeve) closer than 1.5 mm in front."""
    bad = 0
    for p in parts:
        for v in p.data.vertices:
            hit = full.ray_cast(v.co + n * 0.0002, n, 0.0015)
            if hit[0] is not None:
                bad += 1
    print(f'  {name}: {bad} vertices with cloth < 1.5 mm in front')
    return bad


def make_pullers(jacket):
    bvh, full, co, keep_v = torso_bvh(jacket)
    objs = []
    # front zip: slider at the bottom of the wearer's left front edge (on the teeth)
    front = keep_v & (co[:, 0] > 0) & (co[:, 1] < -0.04) & (np.abs(co[:, 2] - 0.006) < 0.004)
    xe = float(np.percentile(co[front, 0], 3))
    hit = bvh.ray_cast(Vector((xe + 0.0032, -0.6, 0.006)), Vector((0, 1, 0)), 1.0)
    if hit[0] is not None:
        n = Vector((0.0, -1.0, 0.0)).lerp(hit[1].normalized(), 0.5).normalized()
        ps = puller('HW_frontzip', hit[0], n, bvh, length=0.022, tilt_deg=-3)
        check_sleeve_gap(ps, full, n, 'HW_frontzip')
        objs += ps
    else:
        print('front zip: no hit at the left edge')
    # hand-pocket zips: puller at the top, hanging down along the zip
    for phi, z0, z1 in POCKET_ZIPS:
        a = math.radians(phi)
        z = z1 - 0.006
        d = Vector((math.sin(a), -math.cos(a), 0.0))
        o = Vector((0.0, TORSO_CY, z)) + d * 0.6
        hit = bvh.ray_cast(o, -d, 1.0)
        if hit[0] is None:
            print(f'pocket zip {phi}: no hit'); continue
        n = d.lerp(hit[1].normalized(), 0.5).normalized()
        nm = f'HW_pocketzip_{"R" if phi < 0 else "L"}'
        ps = puller(nm, hit[0], n, bvh, length=0.016, tilt_deg=0)
        if check_sleeve_gap(ps, full, n, nm) > 0:
            print(f'  {nm}: the sleeve lies on the pocket zip here: puller dropped')
            for p in ps:
                bpy.data.objects.remove(p, do_unlink=True)
            continue
        objs += ps
    return objs


def main():
    for o in list(bpy.data.objects):
        if o.name.startswith('HW_'):
            bpy.data.objects.remove(o, do_unlink=True)
    restore_neutral_image()
    fix_hood_logo()
    jacket = bpy.data.objects['Worker_fabric_primary']
    drop_armhole_overlap(jacket)
    hw = make_pullers(jacket)
    hw += make_wrist_cuffs(jacket, bpy.data.objects['Worker_neutral'])
    if hw:
        act(*hw)
        bpy.ops.object.join()
        bpy.context.view_layer.objects.active.name = 'HW_jacket'
        print(f'ADDED hardware: HW_jacket ({len(bpy.data.objects["HW_jacket"].data.polygons)} polys)')
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)


if __name__ == '__main__':
    main()
