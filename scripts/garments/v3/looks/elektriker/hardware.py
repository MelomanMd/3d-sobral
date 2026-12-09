"""Elektriker v3 hardware step: scan clean-up on the unwrapped blend plus the
one zip puller the product photos show.

  * Hood loop: on the wearer's left the scan's hood front edge curls into a
    free-standing loop (a ~3 cm wide double-walled band arching from the
    hood fold down to the folded collar wing, x 0.13..0.18, z 0.60..0.64).
    Faces within 10 mm of three polylines traced along it (and no more than
    8 mm below them, so the wing under the arch stays) are removed, the cut
    edge is smoothed along itself, small holes are closed and the new faces
    take the PaintUV of their neighbours.
  * Face texture: the scan atlas puts the face islands next to black strap /
    hair and orange helmet islands; faces at the island borders pick those up
    (black blotch of the scan's chinstrap on the wearer's left jaw, black
    specks in the beard edges, orange rim on the nose tip). Inside the UV
    footprint of the lower face every texel that reads as neither skin, beard
    nor lip is refilled from its skin / beard neighbours (as the shared
    clean_hand_texture does for hands).
  * HAJO front zip puller: the HAJO photos show a black slider + puller at the
    top of the closed front zip. ADRIAN shows none (the front zip sits under
    the storm flap, the hand pockets are zipless welts), so it gets none.
    The puller lies on the hoodie surface (Worker_neutral_upper) and uses the
    'black_hw' swatch tile, which blueprint_3d.py paints fixed black.

    blender -b assets-src/elektriker-v3/elektriker-v3.blend \
        --python scripts/garments/v3/looks/elektriker/hardware.py -- elektriker
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
LOOK = argv[0] if argv else 'elektriker'
OUT_DIR = os.path.dirname(bpy.data.filepath)

# keep in sync with blueprint_3d.py (painted fixed black there)
SWATCH_UV = {'black_hw': (0.30, 0.06, 0.34, 0.10)}

# hood loop, traced on this scan (metres, scan frame: z up, front -y)
LOOP_POLYLINES = (
    [(0.146, 0.007, 0.637), (0.153, -0.018, 0.639), (0.153, -0.028, 0.636), (0.149, -0.040, 0.632),
     (0.143, -0.052, 0.626), (0.135, -0.066, 0.616), (0.128, -0.074, 0.611)],
    [(0.141, -0.004, 0.634), (0.165, -0.014, 0.634), (0.167, -0.024, 0.630), (0.162, -0.042, 0.619),
     (0.157, -0.053, 0.612)],
    [(0.154, 0.017, 0.634), (0.160, 0.012, 0.631), (0.159, -0.001, 0.629), (0.165, -0.011, 0.625),
     (0.173, -0.018, 0.619), (0.171, -0.030, 0.611), (0.168, -0.041, 0.605), (0.166, -0.048, 0.601)],
)
LOOP_RADIUS = 0.010
LOOP_BELOW = 0.008

# lower face: chin, jaw, mouth, nose tip (scan frame)
FACE_BOX = dict(x=(-0.078, 0.078), y=(-0.30, -0.015), z=(0.655, 0.758))


def act(*objs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]


# ------------------------------------------------------------------ hood loop
def trim_hood_loop(obj):
    if obj.get('elektriker_loop_trimmed'):
        print('hood loop: already trimmed'); return
    me = obj.data
    mw = np.array(obj.matrix_world)
    nf = len(me.polygons)
    fc = np.empty(nf * 3, np.float32); me.polygons.foreach_get('center', fc)
    fc = fc.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    best_d = np.full(nf, np.inf); best_z = np.zeros(nf)
    for line in LOOP_POLYLINES:
        P = np.array(line)
        for a, b in zip(P[:-1], P[1:]):
            ab = b - a
            t = np.clip(((fc - a) @ ab) / (ab @ ab), 0.0, 1.0)
            q = a + t[:, None] * ab
            d = np.linalg.norm(fc - q, axis=1)
            better = d < best_d
            best_d[better] = d[better]; best_z[better] = q[better, 2]
    sel = (best_d < LOOP_RADIUS) & (fc[:, 2] > best_z - LOOP_BELOW)
    if not sel.any():
        print('hood loop: nothing selected'); return
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    uvl = bm.loops.layers.uv.get('PaintUV')
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.flatnonzero(sel)], context='FACES')
    # straighten the cut: smooth boundary vertices along the boundary
    mwi = obj.matrix_world.inverted()
    c0 = mwi @ Vector(np.mean([p for line in LOOP_POLYLINES for p in line], axis=0).tolist())
    bv = [v for v in bm.verts if v.is_boundary and (v.co - c0).length < 0.06]
    for _ in range(8):
        new = {}
        for v in bv:
            nb = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
            if len(nb) == 2:
                new[v] = v.co * 0.5 + (nb[0].co + nb[1].co) * 0.25
        for v, c in new.items():
            v.co = c
    # close the small holes the cut opened into the shell walls
    near = [e for e in bm.edges if e.is_boundary and (e.verts[0].co - c0).length < 0.06]
    r = bmesh.ops.holes_fill(bm, edges=near, sides=60)
    if uvl is not None:
        for f in r['faces']:
            for lp in f.loops:
                src = [l2 for l2 in lp.vert.link_loops if l2.face not in r['faces']]
                if src:
                    lp[uvl].uv = src[0][uvl].uv
    bm.normal_update()
    bm.to_mesh(me); bm.free(); me.update()
    obj['elektriker_loop_trimmed'] = 1
    print(f'hood loop: removed {int(sel.sum())} faces, smoothed {len(bv)} cut verts, filled {len(r["faces"])} holes')


# --------------------------------------------------------------- face texture
def clean_face_texture(neutral, sc):
    if not neutral or not neutral.data.materials or not neutral.data.materials[0].use_nodes:
        return
    mat = neutral.data.materials[0]
    tex_node = next((n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image
                     and any(l.to_socket.name == 'Base Color' for l in n.outputs[0].links)), None)
    if tex_node is None:
        print('face texture: no base colour image'); return
    img = tex_node.image
    W, H = img.size
    px = np.empty(W * H * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(H, W, 4)
    me = neutral.data
    mw = np.array(neutral.matrix_world)
    nf = len(me.polygons)
    fc = np.empty(nf * 3, np.float32); me.polygons.foreach_get('center', fc)
    fc = fc.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    bx = FACE_BOX
    in_box = ((fc[:, 0] > bx['x'][0]) & (fc[:, 0] < bx['x'][1]) & (fc[:, 1] > bx['y'][0]) & (fc[:, 1] < bx['y'][1])
              & (fc[:, 2] > bx['z'][0]) & (fc[:, 2] < bx['z'][1]))
    uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[0].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    ls = np.empty(nf, np.int32); me.polygons.foreach_get('loop_start', ls)
    lt = np.empty(nf, np.int32); me.polygons.foreach_get('loop_total', lt)
    faces = np.flatnonzero(in_box & (lt == 3))
    a, b, c = uv[ls[faces]], uv[ls[faces] + 1], uv[ls[faces] + 2]
    foot = np.zeros((H, W), bool)
    for u_ in np.linspace(0.0, 1.0, 9):
        for v_ in np.linspace(0.0, 1.0 - u_, max(int(round((1.0 - u_) * 8)) + 1, 1)):
            p = a + (b - a) * u_ + (c - a) * v_
            foot[np.clip((p[:, 1] * H).astype(int), 0, H - 1), np.clip((p[:, 0] * W).astype(int), 0, W - 1)] = True
    for _ in range(3):
        f2 = foot.copy()
        f2[1:] |= foot[:-1]; f2[:-1] |= foot[1:]; f2[:, 1:] |= foot[:, :-1]; f2[:, :-1] |= foot[:, 1:]
        foot = f2
    r, g, bl = px[..., 0], px[..., 1], px[..., 2]
    mx = np.maximum(np.maximum(r, g), bl)
    sat = (r - bl) / np.maximum(r, 1e-4)
    skin = (r > 0.30) & (r > g * 1.06) & (g > bl * 0.92) & (sat > 0.10) & (sat < 0.62)
    # beard: warm brown, darker than skin (not the neutral black of the strap)
    beard = (r > 0.22) & (r < 0.62) & (r >= g * 1.04) & (g >= bl * 0.95) & (sat > 0.10) & (sat < 0.62)
    lips = (r > 0.35) & (r > g * 1.18) & (bl > g * 0.85) & (mx < 0.95)
    good = foot & (skin | beard | lips)
    bad = foot & ~(skin | beard | lips)
    if not bad.any() or not good.any():
        print('face texture: nothing to clean'); return
    rgb = px[..., :3].copy()
    known = good.copy(); todo = bad.copy()
    for _ in range(96):
        if not todo.any():
            break
        acc = np.zeros_like(rgb); cnt = np.zeros((H, W), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            k = np.roll(np.roll(known, dy, 0), dx, 1)
            acc += np.roll(np.roll(rgb, dy, 0), dx, 1) * k[..., None]
            cnt += k
        fill = todo & (cnt > 0)
        rgb[fill] = acc[fill] / cnt[fill, None]
        known |= fill; todo &= ~fill
    if todo.any():
        rgb[todo] = np.median(rgb[good], axis=0)
    px[bad, :3] = rgb[bad]
    img.pixels.foreach_set(px.ravel())
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 90
    out = os.path.join(OUT_DIR, f'{LOOK}-v3-face-clean.jpg')
    img.save_render(out, scene=sc)
    new = bpy.data.images.load(out, check_existing=False)
    for nd in mat.node_tree.nodes:
        if nd.type == 'TEX_IMAGE' and nd.image == img:
            nd.image = new
    print(f'face texture: refilled {int(bad.sum())} of {int(foot.sum())} lower-face texels -> {out}')


# --------------------------------------------------------------------- puller
def set_uv_swatch(obj, key):
    me = obj.data
    uvl = me.uv_layers.get('PaintUV') or me.uv_layers.new(name='PaintUV')
    me.uv_layers.active = uvl
    uvl.active_render = True
    u0, v0, u1, v1 = SWATCH_UV[key]
    for l in uvl.data:
        l.uv = (0.5 * (u0 + u1), 0.5 * (v0 + v1))


def make_box(name, sx, sy, sz, bevel):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, sx * 0.3, sy * 0.3, sz * 0.3),
                    segments=2, affect='EDGES')
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    set_uv_swatch(ob, 'black_hw')
    return ob


def surface_frame(obj, origin, direction):
    mwi = obj.matrix_world.inverted()
    o = mwi @ Vector(origin)
    d = (mwi.to_3x3() @ Vector(direction)).normalized()
    ok, loc, nrm, _ = obj.ray_cast(o, d)
    if not ok:
        return None, None
    loc = obj.matrix_world @ loc
    n = (obj.matrix_world.to_3x3().inverted().transposed() @ nrm).normalized()
    if n.dot(Vector(direction)) > 0:
        n = -n
    up = Vector((0, 0, 1))
    right = up.cross(n).normalized()
    up = n.cross(right).normalized()
    return loc, Matrix((right, up, n)).transposed().to_4x4()


def make_hajo_puller(hoodie):
    """Black slider at the top of the HAJO zip and a tab hanging from it,
    following the hoodie surface (the tab is bent to the surface below)."""
    loc, rot = surface_frame(hoodie, (0.002, -0.5, 0.586), (0, 1, 0))
    if loc is None:
        print('HAJO puller: zip not found'); return []
    slider = make_box('HW_hajo_slider', 0.0060, 0.0085, 0.0030, 0.0007)
    slider.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation((0, 0, 0.0012))
    act(slider); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # tab: follow the surface downwards in 4 segments, 0.9 mm off the cloth
    length, w, t = 0.020, 0.0058, 0.0018
    pts = []
    for k in range(5):
        zz = loc.z - 0.003 - length * k / 4
        l2, r2 = surface_frame(hoodie, (loc.x, -0.5, zz), (0, 1, 0))
        if l2 is None:
            break
        n2 = r2.col[2].to_3d()
        pts.append((l2 + n2 * (0.0009 + t * 0.5 + 0.0008 * (k == 0)), n2))
    if len(pts) < 3:
        return [slider]
    verts, faces = [], []
    for p, n in pts:
        side = Vector((1, 0, 0))
        for sx in (-1, 1):
            for sz in (-1, 1):
                verts.append(tuple(p + side * sx * w * 0.5 + n * sz * t * 0.5))
    nring = len(pts)
    for i in range(nring - 1):
        a = 4 * i; b = 4 * (i + 1)
        # ring order: (-x,-n) 0, (-x,+n) 1, (+x,-n) 2, (+x,+n) 3
        for q in ((0, 1), (1, 3), (3, 2), (2, 0)):
            faces.append((a + q[0], b + q[0], b + q[1], a + q[1]))
    faces.append((0, 2, 3, 1))
    e = 4 * (nring - 1)
    faces.append((e + 0, e + 1, e + 3, e + 2))
    me = bpy.data.meshes.new('HW_hajo_tab'); me.from_pydata(verts, [], faces); me.update()
    tab = bpy.data.objects.new('HW_hajo_tab', me)
    bpy.context.scene.collection.objects.link(tab)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.bevel(bm, geom=[ed for ed in bm.edges if ed.calc_length() < w * 1.01], offset=0.0006,
                    segments=2, affect='EDGES')
    bm.to_mesh(me); bm.free()
    set_uv_swatch(tab, 'black_hw')
    print(f'HAJO puller at {tuple(round(c, 4) for c in loc)}, tab {len(pts)} rings')
    return [slider, tab]


def main():
    for o in list(bpy.data.objects):
        if o.name.startswith('HW_'):
            bpy.data.objects.remove(o, do_unlink=True)
    sc = bpy.context.scene
    trim_hood_loop(bpy.data.objects['Worker_fabric_primary'])
    clean_face_texture(bpy.data.objects.get('Worker_neutral'), sc)
    hw = make_hajo_puller(bpy.data.objects['Worker_neutral_upper'])
    if hw:
        act(*hw)
        bpy.ops.object.join()
        bpy.context.view_layer.objects.active.name = 'HW_jacket'
        bpy.ops.object.shade_flat()
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
    print('ELEKTRIKER hardware step done')


if __name__ == '__main__':
    main()
