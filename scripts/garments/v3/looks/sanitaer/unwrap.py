"""Sanitaer override of scripts/garments/v3/unwrap_panel_shells.py.

What differs from the shared step (the Sanitaer jacket is worn OPEN over a
grey hoodie, so its inside is visible):
  * Lining = every inner wall of the solidified shells (jacket parts and
    trousers), found by which side of the raw scan surface a face lies on
    (scan normal) plus a lenient radial check, then majority-smoothed. The
    shared step sent only collar/hem/placket faces to the lining; all other
    inner-wall faces stayed on the outer charts, overlapping the outside in
    PaintUV, so the open front showed outer-panel paint inside and the bakes
    (photo, AO) mixed inner and outer walls.
  * The untextured stand-in cuff tubes (Worker_fabric_primary_cuffs) are
    removed; looks/sanitaer/hardware.py builds knit cuffs instead.
  * Optional per-look jacket hem cut: config jacket_hem_z far below the hem
    skips it (the scan hem is already clean and dips 5 cm at the back).

Original docstring follows.

Garment pipeline v3, step 1: separate scan parts, remesh cleanly, and unwrap
into distortion-free sewing-pattern cylindrical panel UVs ('PaintUV').

Unlike v2 (which voxel-remeshed the entire jacket as one blob—fusing arms to
the torso—and used Smart UV Project), here:
  1. Each anatomical part (torso, sleeve_R, sleeve_L, hood, leg_R, leg_L) is
     separated BEFORE remeshing so armpits and inner thighs never fuse.
  2. Each part is cleanly solidified, voxel-remeshed, decimated, and smoothed.
  3. Each part is unwrapped onto a fixed sewing-pattern UV chart in [0, 1]^2
     with explicit margins so horizontal tapes and vertical seams stay straight.
  4. High-res scan photo, normal map, and fold shading are baked from the raw
     scan onto 'PaintUV' for blueprint authoring and PBR rendering.

Usage:
    blender -b --python scripts/garments/v3/unwrap_panel_shells.py -- strassenbau
"""
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
LOOK = argv[0] if argv else 'strassenbau'

V3_SHARED = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, V3_SHARED)
from v3_common import ROOT  # noqa: E402
SRC_GLB = os.path.join(ROOT, 'public', 'models', f'sobral-scan-{LOOK}.glb')
LABELS_NPZ = os.path.join(ROOT, 'assets-src', f'{LOOK}-labels.npz')
LAYOUT_JSON = os.path.join(ROOT, 'assets-src', f'{LOOK}-layout.json')
OUT_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
os.makedirs(OUT_DIR, exist_ok=True)

TEX = 4096
VOXEL_SIZE = 0.0022
SOLIDIFY_THICK = 0.0025
SMOOTH_ITERS = 3
BAKE_RAY = 0.008
BAKE_MARGIN = 16
LABEL_SMOOTH_ITERS = 12

# Per-look numbers measured on each scan (metres, z up, front -y) live in
# scripts/garments/v3/looks/<look>/config.json; missing keys fall back to the
# Strassenbau values below (see v3_common.DEFAULT_CONFIG).
from v3_common import load_config  # noqa: E402
CFG = load_config(LOOK)
JACKET_TARGET_TRIS = CFG['jacket_target_tris']
# Hems cut flat (like the trouser cuffs): the scan's open edges are ragged by
# 3-4 cm, which reads as torn fabric. Shared with the look's blueprint_3d.py.
JACKET_HEM_Z = CFG['jacket_hem_z']
SLEEVE_HEM_Z = CFG['sleeve_hem_z']
SLEEVE_MIN_ABS_X = CFG['sleeve_min_abs_x']

PART_TARGETS = {
    'torso': 75000,
    'sleeve_R': 28000,
    'sleeve_L': 28000,
    'hood': 28000,
    'leg_R': 45000,
    'leg_L': 45000,
}

# Clean sewing-pattern atlas boxes: (u0, v0, u1, v1) inside [0, 1]^2
# Leave ~0.025 horizontal padding for triangles wrapping across +/-pi seam.
ATLAS_RECTS = {
    'torso':    (0.03, 0.52, 0.47, 0.96),
    'sleeve_L': (0.53, 0.52, 0.73, 0.96),
    'sleeve_R': (0.77, 0.52, 0.97, 0.96),
    'hood':     (0.03, 0.28, 0.30, 0.47),
    'lining':   (0.32, 0.28, 0.47, 0.47),
    'leg_L':    (0.53, 0.03, 0.73, 0.47),
    'leg_R':    (0.77, 0.03, 0.97, 0.47),
    'extra':    (0.03, 0.03, 0.47, 0.24),
}


def act(*objs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]


def world_co(obj):
    mw = np.array(obj.matrix_world)
    co = np.empty(len(obj.data.vertices) * 3, np.float32)
    obj.data.vertices.foreach_get('co', co)
    return co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]


def face_centers_and_normals(obj):
    co = world_co(obj)
    me = obj.data
    nf = len(me.polygons)
    fc = np.zeros((nf, 3), np.float32)
    fn = np.zeros((nf, 3), np.float32)
    mw_rot = np.array(obj.matrix_world)[:3, :3]
    me.polygons.foreach_get('center', fc.ravel())
    me.polygons.foreach_get('normal', fn.ravel())
    fc = fc @ mw_rot.T + np.array(obj.matrix_world)[:3, 3]
    fn = fn @ mw_rot.T
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-9)
    return co, fc, fn


def drop_loose(obj, min_share=0.01):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    seen, comps = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        st, c = [f], [f]
        seen.add(f.index)
        while st:
            g = st.pop()
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        st.append(h)
                        c.append(h)
        comps.append(c)
    drop = [f for c in comps if len(c) < min_share * len(bm.faces) for f in c]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context='FACES')
    bm.to_mesh(obj.data)
    bm.free()
    return len(comps), len(drop)


def split_by_labels(src_obj, face_labels, label_names):
    """Duplicate src_obj per label, keeping only faces with that label."""
    parts = {}
    for lab, pname in label_names.items():
        mask = (face_labels == lab)
        if not mask.any():
            continue
        o = src_obj.copy()
        o.data = src_obj.data.copy()
        o.name = f'{pname}_raw'
        o.data.materials.clear()
        bpy.context.scene.collection.objects.link(o)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.faces.ensure_lookup_table()
        del_faces = [f for i, f in enumerate(bm.faces) if not mask[i]]
        bmesh.ops.delete(bm, geom=del_faces, context='FACES')
        bm.to_mesh(o.data)
        bm.free()
        parts[pname] = o
        print(f'  SPLIT {pname}: {int(mask.sum())} raw faces')
    return parts


def clean_shell(part_obj, name, target_tris):
    o = part_obj
    o.name = name
    o.modifiers.clear()
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.0002)
    bm.to_mesh(o.data)
    bm.free()

    act(o)
    m = o.modifiers.new('solid', 'SOLIDIFY')
    m.thickness = SOLIDIFY_THICK
    m.offset = 0.0
    m.use_even_offset = False
    m.use_quality_normals = True
    bpy.ops.object.modifier_apply(modifier='solid')

    o.data.remesh_voxel_size = VOXEL_SIZE
    bpy.ops.object.voxel_remesh()
    nc, nd = drop_loose(o, 0.015)

    m = o.modifiers.new('dec', 'DECIMATE')
    m.ratio = min(1.0, target_tris / max(len(o.data.polygons) * 2, 1))
    bpy.ops.object.modifier_apply(modifier='dec')

    m = o.modifiers.new('sm', 'SMOOTH')
    m.factor = 0.5
    m.iterations = SMOOTH_ITERS
    bpy.ops.object.modifier_apply(modifier='sm')

    for uv in list(o.data.uv_layers):
        o.data.uv_layers.remove(uv)
    bpy.ops.object.shade_smooth()
    print(f'  SHELL {name}: comps={nc} dropped={nd}, polys={len(o.data.polygons)}')
    return o


def smooth_region(obj, centre, radius, iters=30, fac=0.6):
    """Falloff Laplacian smooth of the vertices within radius of centre
    (object has its transform applied). Irons out scan lumps whose overhang
    folds the cylindrical PaintUV, so a panel painted there shows holes."""
    me = obj.data
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float64)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    ne = len(me.edges)
    ev = np.empty(ne * 2, np.int64)
    me.edges.foreach_get('vertices', ev)
    ev = ev.reshape(-1, 2)
    d = np.linalg.norm(co - np.asarray(centre), axis=1)
    w = fac * np.clip(1.0 - d / radius, 0.0, 1.0) ** 2 * (3.0 - 2.0 * np.clip(1.0 - d / radius, 0.0, 1.0))
    act = w > 0
    if not act.any():
        return 0
    deg = np.bincount(ev.ravel(), minlength=nv).astype(np.float64)
    for _ in range(iters):
        acc = np.zeros_like(co)
        np.add.at(acc, ev[:, 0], co[ev[:, 1]])
        np.add.at(acc, ev[:, 1], co[ev[:, 0]])
        mean = acc / np.maximum(deg, 1.0)[:, None]
        co[act] += w[act, None] * (mean[act] - co[act])
    me.vertices.foreach_set('co', co.ravel())
    me.update()
    return int(act.sum())


def cut_hems_flat(obj):
    """Cut the jacket's bottom hem and both sleeve hems with horizontal planes
    and close the cut between the outer and inner wall of the shell with a
    narrow rim. (Pushing the low vertices up onto the plane instead leaves the
    outward-flared hem as a flat flange sticking out at the hips.)"""
    act(obj)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bm = bmesh.new(); bm.from_mesh(obj.data)
    n_faces = 0
    for cut, region in ((SLEEVE_HEM_Z, lambda c: abs(c.x) > SLEEVE_MIN_ABS_X),
                        (JACKET_HEM_Z, lambda c: abs(c.x) <= SLEEVE_MIN_ABS_X)):
        faces = [f for f in bm.faces if f.calc_center_median().z < cut + 0.03 and region(f.calc_center_median())]
        geom = list({v for f in faces for v in f.verts}) + list({e for f in faces for e in f.edges}) + faces
        res = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=(0, 0, cut), plane_no=(0, 0, 1),
                                     clear_inner=True)
        cut_edges = [e for e in res['geom_cut'] if isinstance(e, bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
        if not cut_edges:
            continue
        # one rim per pair of loops (outer + inner wall of each opening)
        loops = []
        left = set(cut_edges)
        while left:
            e0 = left.pop(); comp = {e0}; stack = [e0]
            while stack:
                e = stack.pop()
                for v in e.verts:
                    for e2 in v.link_edges:
                        if e2 in left:
                            left.discard(e2); comp.add(e2); stack.append(e2)
            loops.append(comp)
        loops.sort(key=len, reverse=True)
        # pair loops by the centre of their verts (outer/inner of the same opening)
        cent = [sum((v.co for e in L for v in e.verts), Vector()) / (2 * len(L)) for L in loops]
        used = set()
        for i, L in enumerate(loops):
            if i in used or len(L) < 8:
                continue
            j = min((k for k in range(len(loops)) if k != i and k not in used and len(loops[k]) >= 8),
                    key=lambda k: (cent[k] - cent[i]).length, default=None)
            if j is None:
                continue
            used.update((i, j))
            try:
                r = bmesh.ops.bridge_loops(bm, edges=list(L | loops[j]))
                n_faces += len(r['faces'])
            except Exception as ex:          # irregular loops: leave the cut open
                print('  HEM bridge skipped:', ex)
    bm.to_mesh(obj.data); bm.free(); obj.data.update()
    return n_faces


def smooth_face_labels(obj, lab, n_lab, iters):
    """Majority vote of each face with its edge neighbours, `iters` times:
    straightens the jagged part boundaries carried over from the raw scan."""
    me = obj.data
    nl = len(me.loops)
    le = np.empty(nl, np.int32); me.loops.foreach_get('edge_index', le)
    fs = np.empty(len(me.polygons), np.int32); ft = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get('loop_start', fs); me.polygons.foreach_get('loop_total', ft)
    lf = np.repeat(np.arange(len(me.polygons)), ft)
    order = np.argsort(le, kind='stable')
    e_sorted, f_sorted = le[order], lf[order]
    same = e_sorted[1:] == e_sorted[:-1]
    a, b = f_sorted[:-1][same], f_sorted[1:][same]       # faces sharing an edge
    lab = lab.copy()
    for _ in range(iters):
        votes = np.zeros((len(lab), n_lab), np.float32)
        votes[np.arange(len(lab)), lab] += 1.5
        np.add.at(votes, (a, lab[b]), 1.0)
        np.add.at(votes, (b, lab[a]), 1.0)
        lab = votes.argmax(1)
    return lab


SCAN_BVH = {}


def scan_bvh(obj):
    """BVH of the raw scan mesh in world space (cached per object name)."""
    if obj.name not in SCAN_BVH:
        co = world_co(obj)
        polys = [tuple(p.vertices) for p in obj.data.polygons]
        SCAN_BVH[obj.name] = BVHTree.FromPolygons([tuple(c) for c in co.tolist()], polys)
    return SCAN_BVH[obj.name]


def inner_wall(scan_obj, fc, fn):
    """True for faces of a solidified shell that lie on the inner side of the
    raw scan surface (behind its normal) and face the same way as the inner
    side (their normal opposes the scan normal)."""
    bvh = scan_bvh(scan_obj)
    out = np.zeros(len(fc), bool)
    for i, (c, n) in enumerate(zip(fc.tolist(), fn.tolist())):
        hit = bvh.find_nearest(c, 0.02)
        if hit[0] is None:
            continue
        loc, nrm = hit[0], hit[1]
        side = (c[0] - loc[0]) * nrm[0] + (c[1] - loc[1]) * nrm[1] + (c[2] - loc[2]) * nrm[2]
        facing = n[0] * nrm[0] + n[1] * nrm[1] + n[2] * nrm[2]
        out[i] = (side < 0.0) and (facing < 0.0)
    return out


class CylUnwrapper:
    def __init__(self, zs, cx, cy, seam_xy):
        self.zs = np.asarray(zs, np.float64)
        self.cx = np.asarray(cx, np.float64)
        self.cy = np.asarray(cy, np.float64)
        s = np.array([seam_xy[0], seam_xy[1]], np.float64)
        s /= np.linalg.norm(s)
        self.b1 = -s  # angle = 0 opposite the seam
        self.b2 = np.array([-self.b1[1], self.b1[0]])

    def centre(self, z):
        return np.stack([np.interp(z, self.zs, self.cx), np.interp(z, self.zs, self.cy)], -1)

    def unwrap_mesh(self, obj, rect, lining_rect=None, lining_h=(0.0, 1.0), lining_filter=None, rim_z=None):
        me = obj.data
        co = world_co(obj)
        _, _, fn = face_centers_and_normals(obj)
        nloops = len(me.loops)
        nf = len(me.polygons)
        lv = np.empty(nloops, np.int32)
        me.loops.foreach_get('vertex_index', lv)
        lface = np.empty(nloops, np.int32)
        f_start = np.empty(nf, np.int32)
        f_tot = np.empty(nf, np.int32)
        me.polygons.foreach_get('loop_start', f_start)
        me.polygons.foreach_get('loop_total', f_tot)
        for fi in range(nf):
            lface[f_start[fi]:f_start[fi] + f_tot[fi]] = fi

        # Check outward vs inward face normal relative to centerline radial
        fc = np.zeros((nf, 3), np.float32)
        mw_rot = np.array(obj.matrix_world)[:3, :3]
        me.polygons.foreach_get('center', fc.ravel())
        fc = fc @ mw_rot.T + np.array(obj.matrix_world)[:3, 3]
        frad = fc[:, :2] - self.centre(fc[:, 2])
        frad /= np.maximum(np.linalg.norm(frad, axis=1, keepdims=True), 1e-9)
        rdot = fn[:, 0] * frad[:, 0] + fn[:, 1] * frad[:, 1]
        if lining_filter is not None:
            inward_face = (rdot < 0.2) & lining_filter(fc, fn)
            inward_face = smooth_face_labels(obj, inward_face.astype(np.int64), 2, 3) == 1
            print(f'    lining faces: {int(inward_face.sum())} / {nf}')
        else:
            inward_face = rdot < -0.35

        p = co[lv]
        rad = p[:, :2] - self.centre(p[:, 2])
        a = np.arctan2(rad @ self.b2, rad @ self.b1)  # [-pi, pi]
        h = p[:, 2].copy()

        # Flat-cut hem rim (cut_hems_flat): its faces lie in the cut plane, so
        # by height alone every loop gets the same v and the rim bakes as a
        # zero-height UV line that samples the island border (white specks
        # along the hem). Spread it radially over the bottom 3.6mm instead,
        # inner wall -> outer wall, inside the navy hem trim.
        if rim_z is not None:
            rim_face = (np.abs(fn[:, 2]) > 0.7) & (fc[:, 2] < rim_z + 0.006)
            l_rim = rim_face[lface]
            if l_rim.any():
                r_loop = np.linalg.norm(rad, axis=1)
                r_lo = np.full(nf, np.inf)
                r_hi = np.full(nf, -np.inf)
                np.minimum.at(r_lo, lface, r_loop)
                np.maximum.at(r_hi, lface, r_loop)
                t_r = (r_loop - r_lo[lface]) / np.maximum(r_hi[lface] - r_lo[lface], 1e-6)
                h[l_rim] = rim_z + 0.0008 + 0.0028 * t_r[l_rim]

        # Keep each face continuous across the +/-pi seam
        a0 = a[f_start[lface]]
        a = a0 + (a - a0 + math.pi) % (2 * math.pi) - math.pi

        u0, v0, u1, v1 = rect
        hmin, hmax = float(h.min()), float(h.max())
        u = u0 + ((a + math.pi) / (2 * math.pi)) * (u1 - u0)
        v = v0 + ((h - hmin) / max(hmax - hmin, 1e-6)) * (v1 - v0)

        if lining_rect is not None:
            lu0, lv0, lu1, lv1 = lining_rect
            lh0, lh1 = lining_h
            in_l = inward_face[lface]
            u[in_l] = lu0 + np.clip((a[in_l] + math.pi) / (2 * math.pi), 0.0, 1.0) * (lu1 - lu0)
            v[in_l] = lv0 + np.clip((h[in_l] - lh0) / max(lh1 - lh0, 1e-6), 0.0, 1.0) * (lv1 - lv0)

        uv_layer = me.uv_layers.get('PaintUV') or me.uv_layers.new(name='PaintUV')
        me.uv_layers.active = uv_layer
        uv_layer.active_render = True
        uv_arr = np.stack([u, v], 1).astype(np.float32)
        uv_layer.data.foreach_set('uv', uv_arr.ravel())
        return {
            'hmin': hmin, 'hmax': hmax,
            'u0': u0, 'v0': v0, 'u1': u1, 'v1': v1,
        }


def clean_hand_texture(hands, sc):
    """The hands sample a shared scan atlas whose skin islands sit next to
    another worker's clothing (green, black, orange): faces at the island
    borders pick those texels up as olive / brown blotches on the backs of
    the hands. Inside the hands' UV footprint every texel that does not read
    as skin is refilled from the neighbouring skin."""
    if not hands or not hands.data.materials or not hands.data.materials[0].use_nodes:
        return
    mat = hands.data.materials[0]
    tex_node = next((n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image
                     and any(l.to_socket.name == 'Base Color' for l in n.outputs[0].links)), None)
    if tex_node is None:
        return
    img = tex_node.image
    W, H = img.size
    px = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    me = hands.data
    uvl = me.uv_layers[0]
    uv = np.empty(len(me.loops) * 2, np.float32)
    uvl.data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2)
    nf = len(me.polygons)
    ls = np.empty(nf, np.int32)
    me.polygons.foreach_get('loop_start', ls)
    a, b, c = uv[ls], uv[ls + 1], uv[ls + 2]
    # footprint: barycentric samples of every triangle, then a 3px dilation
    foot = np.zeros((H, W), bool)
    for u_ in np.linspace(0.0, 1.0, 7):
        for v_ in np.linspace(0.0, 1.0 - u_, max(int(round((1.0 - u_) * 6)) + 1, 1)):
            p = a + (b - a) * u_ + (c - a) * v_
            foot[np.clip((p[:, 1] * H).astype(int), 0, H - 1), np.clip((p[:, 0] * W).astype(int), 0, W - 1)] = True
    for _ in range(3):
        f2 = foot.copy()
        f2[1:] |= foot[:-1]; f2[:-1] |= foot[1:]; f2[:, 1:] |= foot[:, :-1]; f2[:, :-1] |= foot[:, 1:]
        foot = f2
    r, g, bl = px[..., 0], px[..., 1], px[..., 2]
    sat = (r - bl) / np.maximum(r, 1e-4)
    skin = (r > 0.30) & (r > g * 1.06) & (g > bl * 0.92) & (sat > 0.10) & (sat < 0.62)
    bad = foot & ~skin
    good = foot & skin
    if not bad.any() or not good.any():
        return
    rgb = px[..., :3].copy()
    known = good.copy()
    todo = bad.copy()
    for _ in range(64):
        if not todo.any():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros((H, W), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            k = np.roll(np.roll(known, dy, 0), dx, 1)
            acc += np.roll(np.roll(rgb, dy, 0), dx, 1) * k[..., None]
            cnt += k
        fill = todo & (cnt > 0)
        rgb[fill] = acc[fill] / cnt[fill, None]
        known |= fill
        todo &= ~fill
    if todo.any():
        rgb[todo] = np.median(rgb[good], axis=0)
    px[bad, :3] = rgb[bad]
    img.pixels.foreach_set(px.ravel())
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 90
    out = os.path.join(OUT_DIR, f'{LOOK}-v3-hands-clean.jpg')
    img.save_render(out, scene=sc)
    tex_node.image = bpy.data.images.load(out, check_existing=False)
    print(f'CLEANED {int(bad.sum())} non-skin hand texels -> {out}')


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    lab_data = np.load(LABELS_NPZ)
    layout_data = json.load(open(LAYOUT_JSON))
    parts_meta = {p['name']: p for p in layout_data['parts']}

    # 1. Separate and clean Jacket parts
    j_src = bpy.data.objects['Worker_fabric_primary']
    _, j_fc, _ = face_centers_and_normals(j_src)
    tree_j = KDTree(len(lab_data['jacket_fc']))
    for i, c in enumerate(lab_data['jacket_fc']):
        tree_j.insert(c.tolist(), i)
    tree_j.balance()
    j_idx = np.array([tree_j.find(c.tolist())[1] for c in j_fc])
    j_lab = lab_data['jacket_lab'][j_idx].astype(np.int64)
    # Assign inner faces (4) to nearest outer label (0,1,2,3)
    outer_mask = j_lab < 4
    if not outer_mask.all():
        tree_out = KDTree(int(outer_mask.sum()))
        outer_fc = j_fc[outer_mask]
        outer_lab = j_lab[outer_mask]
        for i, c in enumerate(outer_fc):
            tree_out.insert(c.tolist(), i)
        tree_out.balance()
        for fi in np.where(~outer_mask)[0]:
            j_lab[fi] = outer_lab[tree_out.find(j_fc[fi].tolist())[1]]

    print('Separating Worker_fabric_primary...')
    # In jacket_lab: 1 is -X (wearer's right), 2 is +X (wearer's left)
    # The jacket is remeshed as ONE shell and only then cut into panels: parts
    # remeshed separately end in rounded, jagged caps that overlap at the
    # shoulder and hood seams (torn-looking lines). Cut after the remesh, the
    # panels share their boundary vertices, which are welded again after the
    # unwrap: one continuous surface, the panels differ only by UV island.
    j_copy = j_src.copy()
    j_copy.data = j_src.data.copy()
    j_copy.data.materials.clear()
    bpy.context.scene.collection.objects.link(j_copy)
    j_whole = clean_shell(j_copy, 'shell_jacket', JACKET_TARGET_TRIS)
    n_bridged = cut_hems_flat(j_whole)
    # scan puckers whose overhang folds the torso UV where a panel is painted
    # (Strassenbau: right back armhole, x -0.155 z 0.49, under the navy insert)
    for sr in CFG['smooth_regions']:
        n_sm = smooth_region(j_whole, tuple(sr['centre']), sr['radius'])
        print(f"  SMOOTHED scan pucker at {sr['centre']}: {n_sm} vertices")
    print(f'  HEMS cut flat: jacket z={JACKET_HEM_Z}, sleeves z={SLEEVE_HEM_Z}, {n_bridged} rim faces')
    _, w_fc, _ = face_centers_and_normals(j_whole)
    tree_raw = KDTree(len(j_fc))
    for i, c in enumerate(j_fc):
        tree_raw.insert(c.tolist(), i)
    tree_raw.balance()
    w_lab = j_lab[np.array([tree_raw.find(c.tolist())[1] for c in w_fc])]
    w_lab = smooth_face_labels(j_whole, w_lab, 4, LABEL_SMOOTH_ITERS)
    j_parts = split_by_labels(j_whole, w_lab, {0: 'torso', 1: 'sleeve_negX', 2: 'sleeve_posX', 3: 'hood'})
    j_shells = {}
    for pname, o in j_parts.items():
        o.name = f'shell_{pname}'
        j_shells[pname] = o
    bpy.data.objects.remove(j_whole, do_unlink=True)

    # 2. Clean Trousers shell
    t_src = bpy.data.objects['Worker_trousers']
    t_copy = t_src.copy()
    t_copy.data = t_src.data.copy()
    t_copy.data.materials.clear()
    bpy.context.scene.collection.objects.link(t_copy)
    t_shell = clean_shell(t_copy, 'shell_trousers', 90000)
    # Level out ankle cuff bottom rim cleanly (above boot collar)
    for v in t_shell.data.vertices:
        if v.co.z < CFG['trouser_cuff_z']:
            v.co.z = CFG['trouser_cuff_z']
    t_shell.data.update()

    # 3. Unwrap each part onto PaintUV
    atlas_meta = {}

    yc = parts_meta['torso']['centre_y'][0]
    torso_u = CylUnwrapper([0, 1], [0, 0], [yc, yc], (0.0, -1.0))
    # Only send true collar interior / open-placket interior / bottom-hem interior to lining
    # (never outer chest/shoulder creases!)
    atlas_meta['torso'] = torso_u.unwrap_mesh(
        j_shells['torso'], ATLAS_RECTS['torso'],
        lining_rect=(0.32, 0.38, 0.47, 0.47), lining_h=tuple(CFG['torso_lining_h']),
        lining_filter=lambda fc, fn: inner_wall(j_src, fc, fn),
        rim_z=JACKET_HEM_Z,
    )

    hood_u = CylUnwrapper([0, 1], [0, 0], [yc, yc], (0.0, -1.0))
    atlas_meta['hood'] = hood_u.unwrap_mesh(
        j_shells['hood'], ATLAS_RECTS['hood'],
        lining_rect=(0.32, 0.34, 0.47, 0.375), lining_h=tuple(CFG['hood_lining_h']),
        lining_filter=lambda fc, fn: inner_wall(j_src, fc, fn)
    )

    # Match sleeves dynamically by centre_x sign!
    sl_meta_neg = parts_meta['sleeve_L'] if np.mean(parts_meta['sleeve_L']['centre_x']) < 0 else parts_meta['sleeve_R']
    sl_meta_pos = parts_meta['sleeve_R'] if np.mean(parts_meta['sleeve_R']['centre_x']) > 0 else parts_meta['sleeve_L']
    for pname, pm, rect_key, seam_dir in (
        ('sleeve_negX', sl_meta_neg, 'sleeve_R', (+1.0, 0.0)),  # -X arm (wearer's right), seam faces +X
        ('sleeve_posX', sl_meta_pos, 'sleeve_L', (-1.0, 0.0)),  # +X arm (wearer's left), seam faces -X
    ):
        cu = CylUnwrapper(pm['centre_z'], pm['centre_x'], pm['centre_y'], seam_dir)
        atlas_meta[pname] = cu.unwrap_mesh(
            j_shells[pname], ATLAS_RECTS[rect_key],
            lining_rect=(0.32, 0.30, 0.47, 0.335), lining_h=tuple(CFG['sleeve_lining_h']),
            lining_filter=lambda fc, fn: inner_wall(j_src, fc, fn),
            rim_z=SLEEVE_HEM_Z,
        )

    # Trousers: match leg_negX (-X, wearer's right) and leg_posX (+X, wearer's left) dynamically
    t_me = t_shell.data
    t_co = world_co(t_shell)
    _, t_fc, t_fn = face_centers_and_normals(t_shell)
    nf_t = len(t_me.polygons)
    nloops_t = len(t_me.loops)
    lv_t = np.empty(nloops_t, np.int32)
    t_me.loops.foreach_get('vertex_index', lv_t)
    f_start = np.empty(nf_t, np.int32)
    f_tot = np.empty(nf_t, np.int32)
    t_me.polygons.foreach_get('loop_start', f_start)
    t_me.polygons.foreach_get('loop_total', f_tot)
    lface_t = np.empty(nloops_t, np.int32)
    for fi in range(nf_t):
        lface_t[f_start[fi]:f_start[fi] + f_tot[fi]] = fi

    is_neg = t_fc[:, 0] < 0.0
    t_inner = inner_wall(t_src, t_fc, t_fn)
    pm_neg = parts_meta['leg_L'] if np.mean(parts_meta['leg_L']['centre_x']) < 0 else parts_meta['leg_R']
    pm_pos = parts_meta['leg_R'] if np.mean(parts_meta['leg_R']['centre_x']) > 0 else parts_meta['leg_L']
    cu_neg = CylUnwrapper(pm_neg['centre_z'], pm_neg['centre_x'], pm_neg['centre_y'], (0.0, -1.0))
    cu_pos = CylUnwrapper(pm_pos['centre_z'], pm_pos['centre_x'], pm_pos['centre_y'], (0.0, -1.0))

    p_t = t_co[lv_t]
    t_uv = np.zeros((nloops_t, 2), np.float32)
    h_all = p_t[:, 2]
    hmin_t, hmax_t = float(h_all.min()), float(h_all.max())

    for mask_face, cu, rkey, meta_key in (
        (is_neg, cu_neg, 'leg_R', 'leg_negX'),
        (np.logical_not(is_neg), cu_pos, 'leg_L', 'leg_posX'),
    ):
        lmask = mask_face[lface_t]
        p_sub = p_t[lmask]
        rad = p_sub[:, :2] - cu.centre(p_sub[:, 2])
        a = np.arctan2(rad @ cu.b2, rad @ cu.b1)
        full_a = np.zeros(nloops_t, np.float64)
        full_a[lmask] = a
        a0 = full_a[f_start[lface_t]]
        full_a = a0 + (full_a - a0 + math.pi) % (2 * math.pi) - math.pi
        a_sub = full_a[lmask]
        u0, v0, u1, v1 = ATLAS_RECTS[rkey]
        u = u0 + ((a_sub + math.pi) / (2 * math.pi)) * (u1 - u0)
        v = v0 + ((p_sub[:, 2] - hmin_t) / max(hmax_t - hmin_t, 1e-6)) * (v1 - v0)

        # Inward faces of trousers ONLY at top waistband (z > -0.058), NEVER on upper-thigh creases!
        frad = t_fc[:, :2] - cu.centre(t_fc[:, 2])
        frad /= np.maximum(np.linalg.norm(frad, axis=1, keepdims=True), 1e-9)
        rdot_t = t_fn[:, 0] * frad[:, 0] + t_fn[:, 1] * frad[:, 1]
        inward_t = (rdot_t < 0.2) & t_inner
        inward_t = (smooth_face_labels(t_shell, inward_t.astype(np.int64), 2, 3) == 1) & mask_face
        print(f'    trouser lining faces ({meta_key}): {int(inward_t.sum())} / {int(mask_face.sum())}')
        in_l = inward_t[lface_t]
        u[in_l[lmask]] = 0.32 + np.clip((a[in_l[lmask]] + math.pi) / (2 * math.pi), 0.0, 1.0) * 0.15
        v[in_l[lmask]] = 0.28 + np.clip((p_sub[in_l[lmask], 2] - hmin_t) / max(hmax_t - hmin_t, 1e-6), 0.0, 1.0) * 0.018

        t_uv[lmask, 0] = u
        t_uv[lmask, 1] = v
        atlas_meta[meta_key] = {'hmin': hmin_t, 'hmax': hmax_t, 'u0': u0, 'v0': v0, 'u1': u1, 'v1': v1}

    uv_t = t_me.uv_layers.get('PaintUV') or t_me.uv_layers.new(name='PaintUV')
    t_me.uv_layers.active = uv_t
    uv_t.active_render = True
    uv_t.data.foreach_set('uv', t_uv.ravel())

    # Join the 4 jacket shells into one Worker_fabric_primary shell (keeping their clean non-overlapping UVs)
    for sh in j_shells.values():
        mat = bpy.data.materials.new(f'{sh.name}_slot')
        sh.data.materials.append(mat)
    act(*j_shells.values())
    bpy.ops.object.join()
    j_clean = bpy.context.view_layer.objects.active
    j_clean.name = 'Worker_fabric_primary_v3'
    # weld the panel boundaries again (they were cut from one shell): normals
    # run on across the seams, the UVs stay per panel
    bm_w = bmesh.new(); bm_w.from_mesh(j_clean.data)
    n_before = len(bm_w.verts)
    bmesh.ops.remove_doubles(bm_w, verts=bm_w.verts, dist=1e-6)
    print(f'  WELDED panel seams: {n_before - len(bm_w.verts)} vertices')
    bm_w.to_mesh(j_clean.data); bm_w.free()
    j_clean.data.update()

    t_mat = bpy.data.materials.new('trousers_slot')
    t_shell.data.materials.append(t_mat)
    t_shell.name = 'Worker_trousers_v3'

    # 4. Bake scan-photo & scan-normal from original scan meshes onto clean shells!
    def setup_src_emit(obj):
        mat = obj.data.materials[0]
        nt = mat.node_tree
        N, L = nt.nodes, nt.links
        for n in [n for n in N if n.name.startswith('V3_')]:
            N.remove(n)
        out = next(n for n in N if n.type == 'OUTPUT_MATERIAL' and n.is_active_output)
        bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
        em = N.new('ShaderNodeEmission'); em.name = 'V3_EM'
        inp = bsdf.inputs['Base Color']
        if inp.is_linked:
            L.new(inp.links[0].from_socket, em.inputs['Color'])
        else:
            em.inputs['Color'].default_value = inp.default_value
        L.new(em.outputs[0], out.inputs['Surface'])

    def restore_src_bsdf(obj):
        mat = obj.data.materials[0]
        nt = mat.node_tree
        N, L = nt.nodes, nt.links
        out = next(n for n in N if n.type == 'OUTPUT_MATERIAL' and n.is_active_output)
        bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
        L.new(bsdf.outputs[0], out.inputs['Surface'])

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 1
    sc.cycles.device = 'CPU'
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.cage_extrusion = BAKE_RAY / 2
    sc.render.bake.max_ray_distance = BAKE_RAY
    sc.render.bake.margin = BAKE_MARGIN
    sc.render.bake.target = 'IMAGE_TEXTURES'

    # Bake onto BOTH jacket and trousers simultaneously into one shared 4096 sheet
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.hide_render = o not in (j_src, t_src, j_clean, t_shell)

    # 4a. Scan photo
    setup_src_emit(j_src)
    setup_src_emit(t_src)
    photo_img = bpy.data.images.new(f'{LOOK}-v3-scan-photo', TEX, TEX, alpha=False)
    for dst in (j_clean, t_shell):
        for m in dst.data.materials:
            m.use_nodes = True
            tn = m.node_tree.nodes.get('BAKE_TARGET') or m.node_tree.nodes.new('ShaderNodeTexImage')
            tn.name = 'BAKE_TARGET'; tn.image = photo_img; m.node_tree.nodes.active = tn
    for src, dst in ((j_src, j_clean), (t_src, t_shell)):
        sc.render.bake.use_clear = (dst is j_clean)
        act(src, dst)
        bpy.ops.object.bake(type='EMIT')
    photo_path = os.path.join(OUT_DIR, f'{LOOK}-v3-scan-photo.png')
    photo_img.filepath_raw = photo_path
    photo_img.file_format = 'PNG'
    photo_img.save()
    print('BAKED', photo_path)

    # 4b. Clean Ambient Occlusion baked directly on the clean smoothed shells
    # (no selected-to-active raycast onto triangle soup -> zero fold/hem/collar blotches!)
    ao_img = bpy.data.images.new(f'{LOOK}-v3-scan-ao', TEX, TEX, alpha=False)
    ao_img.colorspace_settings.name = 'Non-Color'
    sc.cycles.samples = 24
    sc.render.bake.use_selected_to_active = False
    sc.render.bake.margin = BAKE_MARGIN
    sc.world = sc.world or bpy.data.worlds.new('AO_World')
    sc.world.light_settings.distance = 0.05
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.hide_render = o not in (j_clean, t_shell)
    for dst in (j_clean, t_shell):
        for m in dst.data.materials:
            tn = m.node_tree.nodes['BAKE_TARGET']
            tn.image = ao_img
    for dst in (j_clean, t_shell):
        sc.render.bake.use_clear = (dst is j_clean)
        act(dst)
        bpy.ops.object.bake(type='AO')
    ao_path = os.path.join(OUT_DIR, f'{LOOK}-v3-scan-ao.png')
    ao_img.filepath_raw = ao_path
    ao_img.file_format = 'PNG'
    ao_img.save()
    print('BAKED', ao_path)

    # 4c. Clean Worker_boots stray outer lace spikes (keep all boot geometry intact!) & remove Worker_boots_edge
    boots = bpy.data.objects.get('Worker_boots')
    if boots:
        bm_b = bmesh.new(); bm_b.from_mesh(boots.data)
        mw_b = boots.matrix_world
        # Trim only tiny stray horizontal lace spikes sticking past outer boot width
        spike_verts = [v for v in bm_b.verts if abs((mw_b @ v.co).x) > CFG['boot_spike_abs_x']]
        if spike_verts:
            bmesh.ops.delete(bm_b, geom=spike_verts, context='VERTS')
            bm_b.to_mesh(boots.data)
        bm_b.free()
        # Clean any yellow-green trouser bounce pixels on the top boot collar (z > -0.875)
        if boots.data.materials and boots.data.materials[0].use_nodes:
            btex = next((n.image for n in boots.data.materials[0].node_tree.nodes if n.type == 'TEX_IMAGE' and n.image), None)
            if btex:
                W_b, H_b = btex.size
                px_b = np.empty(W_b * H_b * 4, np.float32)
                btex.pixels.foreach_get(px_b)
                px_b = px_b.reshape(H_b, W_b, 4)
                me_b = boots.data
                uv_b = me_b.uv_layers[0]
                co_b = world_co(boots)
                lv_b = np.empty(len(me_b.loops), np.int32); me_b.loops.foreach_get('vertex_index', lv_b)
                uv_arr_b = np.empty(len(me_b.loops) * 2, np.float32); uv_b.data.foreach_get('uv', uv_arr_b)
                uv_arr_b = uv_arr_b.reshape(-1, 2)
                top_v = co_b[lv_b, 2] > -0.875
                if top_v.any():
                    ux = np.clip((uv_arr_b[top_v, 0] * W_b).astype(int), 0, W_b - 1)
                    uy = np.clip((uv_arr_b[top_v, 1] * H_b).astype(int), 0, H_b - 1)
                    bm_mask = np.zeros((H_b, W_b), bool)
                    for dy in range(-8, 9, 2):
                        for dx in range(-8, 9, 2):
                            bm_mask[np.clip(uy + dy, 0, H_b - 1), np.clip(ux + dx, 0, W_b - 1)] = True
                    rb_, gb_, bb_ = px_b[..., 0], px_b[..., 1], px_b[..., 2]
                    spill_b = bm_mask & (gb_ > 0.08) & (gb_ > bb_ * 1.2)
                    if spill_b.any():
                        lum_b = 0.25 * rb_ + 0.55 * gb_ + 0.20 * bb_
                        px_b[spill_b, 0] = lum_b[spill_b] * 0.18
                        px_b[spill_b, 1] = lum_b[spill_b] * 0.18
                        px_b[spill_b, 2] = lum_b[spill_b] * 0.19
                        btex.pixels.foreach_set(px_b.ravel())
                        sc.render.image_settings.file_format = 'JPEG'
                        sc.render.image_settings.quality = 88
                        b_jpg = os.path.join(OUT_DIR, f'{LOOK}-v3-boots-clean.jpg')
                        btex.save_render(b_jpg, scene=sc)
                        btex_new = bpy.data.images.load(b_jpg, check_existing=False)
                        for nd in boots.data.materials[0].node_tree.nodes:
                            if nd.type == 'TEX_IMAGE' and nd.image == btex:
                                nd.image = btex_new
                        print(f'CLEANED {int(spill_b.sum())} boot collar yellow-spill texels')
    boots_edge = bpy.data.objects.get('Worker_boots_edge')
    if boots_edge:
        bm_e = bmesh.new(); bm_e.from_mesh(boots_edge.data)
        bmesh.ops.delete(bm_e, geom=bm_e.faces, context='FACES')
        bm_e.to_mesh(boots_edge.data); bm_e.free()

    # 4d. Remove hidden inner-body faces of Worker_neutral below collar (z < 0.54) so nothing pokes through crotch/hem,
    #     and desaturate yellow-green hi-vis bounce spill on hair nape & ears/temples (z > 0.65)
    neutral = bpy.data.objects.get('Worker_neutral')
    if neutral:
        bm_n = bmesh.new(); bm_n.from_mesh(neutral.data)
        mw_n = neutral.matrix_world
        hidden_v = [v for v in bm_n.verts if (mw_n @ v.co).z < CFG['neutral_hide_below_z']]
        if hidden_v:
            bmesh.ops.delete(bm_n, geom=hidden_v, context='VERTS')
            bm_n.to_mesh(neutral.data)
            print(f'CLEANED {len(hidden_v)} hidden Worker_neutral body verts below collar')
        bm_n.free()
    if neutral and neutral.data.materials:
        nmat = neutral.data.materials[0]
        if nmat.use_nodes:
            ntex = next((n.image for n in nmat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image), None)
            if ntex:
                W_n, H_n = ntex.size
                px_n = np.empty(W_n * H_n * 4, np.float32)
                ntex.pixels.foreach_get(px_n)
                px_n = px_n.reshape(H_n, W_n, 4)
                me_n = neutral.data
                uv_n = me_n.uv_layers[0]
                co_n = world_co(neutral)
                lv_n = np.empty(len(me_n.loops), np.int32); me_n.loops.foreach_get('vertex_index', lv_n)
                uv_arr_n = np.empty(len(me_n.loops) * 2, np.float32); uv_n.data.foreach_get('uv', uv_arr_n)
                uv_arr_n = uv_arr_n.reshape(-1, 2)
                r_, g_, b_ = px_n[..., 0], px_n[..., 1], px_n[..., 2]
                spill_all = np.zeros((H_n, W_n), bool)
                # sanitaer: hoodie body / hood / drawcords (z < 0.70) carry a
                # yellow-green cast from the hi-vis jacket (cords read lime).
                # Grey melange + dark grey cords on sobral.ch -> neutral grey of
                # the same luminance. r < 1.1 g keeps skin, beard and hair out.
                hood_v = co_n[lv_n, 2] < 0.70
                if hood_v.any():
                    ux = np.clip((uv_arr_n[hood_v, 0] * W_n).astype(int), 0, W_n - 1)
                    uy = np.clip((uv_arr_n[hood_v, 1] * H_n).astype(int), 0, H_n - 1)
                    hood_mask = np.zeros((H_n, W_n), bool)
                    for dy in range(-6, 7, 2):
                        for dx in range(-6, 7, 2):
                            hood_mask[np.clip(uy + dy, 0, H_n - 1), np.clip(ux + dx, 0, W_n - 1)] = True
                    hs = hood_mask & (g_ > 0.04) & (g_ > b_ * 1.10) & (r_ < g_ * 1.10)
                    if hs.any():
                        lum_h = 0.30 * r_ + 0.59 * g_ + 0.11 * b_
                        # soft weight: full grey when clearly tinted, blend near the threshold
                        wgt = np.clip((g_ / np.maximum(b_, 1e-3) - 1.10) / 0.10, 0.0, 1.0)
                        for ch, k in ((0, 0.98), (1, 1.0), (2, 1.03)):
                            px_n[hs, ch] = px_n[hs, ch] * (1.0 - wgt[hs]) + lum_h[hs] * k * wgt[hs]
                        spill_all |= hs
                        print(f'CLEANED {int(hs.sum())} hoodie/drawcord yellow-spill texels')
                nape_v = (co_n[lv_n, 2] > CFG['nape_spill_above_z']) & (co_n[lv_n, 1] > -0.02)
                if True:
                    ux = np.clip((uv_arr_n[nape_v, 0] * W_n).astype(int), 0, W_n - 1)
                    uy = np.clip((uv_arr_n[nape_v, 1] * H_n).astype(int), 0, H_n - 1)
                    nape_mask = np.zeros((H_n, W_n), bool)
                    for dy in range(-14, 15, 2):
                        for dx in range(-14, 15, 2):
                            nape_mask[np.clip(uy + dy, 0, H_n - 1), np.clip(ux + dx, 0, W_n - 1)] = True
                    spill = nape_mask & (g_ > 0.08) & (g_ > b_ * 1.18) & (r_ > b_ * 1.05)
                    if spill.any():
                        lum = 0.25 * r_ + 0.55 * g_ + 0.20 * b_
                        px_n[spill, 0] = lum[spill] * 0.45
                        px_n[spill, 1] = lum[spill] * 0.38
                        px_n[spill, 2] = lum[spill] * 0.34
                    spill_all |= spill
                    if spill_all.any():
                        ntex.pixels.foreach_set(px_n.ravel())
                        # Save as compact JPEG on disk so GLB stays small!
                        sc.render.image_settings.file_format = 'JPEG'
                        sc.render.image_settings.quality = 88
                        n_jpg = os.path.join(OUT_DIR, f'{LOOK}-v3-neutral-clean.jpg')
                        ntex.save_render(n_jpg, scene=sc)
                        ntex_new = bpy.data.images.load(n_jpg, check_existing=False)
                        for nd in nmat.node_tree.nodes:
                            if nd.type == 'TEX_IMAGE' and nd.image == ntex:
                                nd.image = ntex_new
                        print(f'CLEANED {int(spill.sum())} hair nape yellow-spill texels -> {n_jpg}')

    clean_hand_texture(bpy.data.objects.get('Worker_neutral_hands'), sc)

    # Untextured stand-in cuff tubes of the scan: replaced by hardware.py knit cuffs
    cuffs = bpy.data.objects.get('Worker_fabric_primary_cuffs')
    if cuffs:
        bpy.data.objects.remove(cuffs, do_unlink=True)
        print('REMOVED Worker_fabric_primary_cuffs (hardware.py builds the knit cuffs)')

    json.dump(atlas_meta, open(os.path.join(OUT_DIR, 'atlas_meta.json'), 'w'), indent=2)

    # Rename originals to *_scan (hidden) and new shells to target names
    j_src.name = 'Worker_fabric_primary_scan'; j_src.hide_render = True; j_src.hide_set(True)
    t_src.name = 'Worker_trousers_scan'; t_src.hide_render = True; t_src.hide_set(True)
    j_clean.name = 'Worker_fabric_primary'
    t_shell.name = 'Worker_trousers'
    for o in bpy.data.objects:
        if o.type == 'MESH' and not o.name.endswith('_scan'):
            o.hide_render = False
            o.hide_set(False)

    blend_path = os.path.join(OUT_DIR, f'{LOOK}-v3.blend')
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print('SAVED', blend_path)


if __name__ == '__main__':
    main()
