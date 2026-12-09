"""Schreiner v3 geometry fixes at the armholes and the collar (used by unwrap.py).

cut_armholes(vest, yc)
    The scan armhole edge is torn: vest scraps jut over the hoodie sleeve and
    the edge wanders off the measured outline. Each armhole is cut along one
    smooth closed curve and the outer and inner wall are bridged with a rim,
    the same way the hem is cut. The curve lives in the unrolled side
    coordinates (a = rad(|phi|) * ARM_R, z) around the armhole centre: polar
    (theta, rho) there, and the cut is w = rho - R(theta) = 0. R(theta) is
    the measured outline (ARMHOLE) widened to the outer envelope of the scan
    edge + 2 mm and smoothed, so the cut runs through vest material all round.
    For bisect_plane the region's vertices get z = w for a moment; their real
    positions ride along in a shape-key layer, which bmesh interpolates at the
    new cut vertices, and are put back afterwards.

push_vest_under_hood(vest, hoodie, yc)
    Collar: the hoodie's hood rims lie on the vest collar, 0-3 mm apart or
    crossing it, and the two z-fought into jagged black slivers. Vest vertices
    there that are less than 8 mm outside the hoodie go 2.5 mm inside it
    (smooth blend from 3 to 8 mm), so the hoodie wins cleanly.

push_hoodie_under_vest(hoodie, vest, yc)
    Armholes: the sleeve pokes through the vest near the (new) armhole edge.
    Hoodie vertices on the sides that are within 12 mm of the vest and less
    than 10 mm outside it go 3.5 mm behind it, so the clean vest edge shows
    over the sleeve. Both pushes are feathered over the next mesh rings.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from schreiner_common import smoothstep  # noqa: E402

# measured armhole outline (|phi| deg, z) on the +x side; mirrored for -x
ARMHOLE = [
    (93.0, 0.620), (86.0, 0.602), (79.5, 0.581), (75.0, 0.561), (72.0, 0.540), (69.5, 0.505),
    (70.5, 0.465), (73.5, 0.425), (76.5, 0.385), (81.0, 0.345), (86.5, 0.305), (91.0, 0.282),
    (95.5, 0.272), (99.5, 0.282), (103.0, 0.305), (111.0, 0.345), (117.0, 0.385), (120.0, 0.425),
    (121.5, 0.465), (122.0, 0.505), (118.5, 0.540), (113.5, 0.562), (108.0, 0.582), (100.5, 0.603),
]
ARM_R = 0.172
A_C, Z_C = math.radians(96.0) * ARM_R, 0.445      # armhole centre in (a, z)
NTH = 360


def chaikin(pts, n=3):
    for _ in range(n):
        out = []
        for i in range(len(pts)):
            p, q = pts[i], pts[(i + 1) % len(pts)]
            out += [(0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]),
                    (0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1])]
        pts = out
    return pts


def circ_smooth(v, k):
    """Circular box blur (k bins each side), 3 passes."""
    for _ in range(3):
        v = np.mean([np.roll(v, s) for s in range(-k, k + 1)], axis=0)
    return v


def side_polar(co, yc):
    """(a, z) unrolled side coordinates -> polar (theta deg 0..360, rho) around
    the armhole centre."""
    phi = np.degrees(np.arctan2(co[:, 0], -(co[:, 1] - yc)))
    a = np.radians(np.abs(phi)) * ARM_R
    th = np.degrees(np.arctan2(co[:, 2] - Z_C, a - A_C)) % 360.0
    rho = np.hypot(a - A_C, co[:, 2] - Z_C)
    return th, rho


def outline_radius():
    """R_p(theta) of the smoothed measured outline, 1 deg bins."""
    poly = np.array(chaikin([(math.radians(p) * ARM_R, z) for p, z in ARMHOLE], 4))
    th = np.degrees(np.arctan2(poly[:, 1] - Z_C, poly[:, 0] - A_C)) % 360.0
    rho = np.hypot(poly[:, 0] - A_C, poly[:, 1] - Z_C)
    o = np.argsort(th)
    th, rho = th[o], rho[o]
    grid = np.arange(NTH) + 0.5
    return np.interp(grid, np.r_[th - 360, th, th + 360], np.r_[rho, rho, rho])


def r_at(R, th):
    t = (th - 0.5) % 360.0
    i0 = np.floor(t).astype(int) % NTH
    f = t - np.floor(t)
    return R[i0] * (1 - f) + R[(i0 + 1) % NTH] * f


def loop_order(L):
    """Ordered vertex ring of a closed edge loop (set of BMEdges)."""
    adj = {}
    for e in L:
        a, b = e.verts
        adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    if any(len(n) != 2 for n in adj.values()):
        return None
    start = next(iter(adj)); ring = [start]; prev = None; cur = start
    while True:
        nxt = adj[cur][0] if adj[cur][0] is not prev else adj[cur][1]
        if nxt is start:
            break
        ring.append(nxt); prev, cur = cur, nxt
        if len(ring) > len(adj):
            return None
    return ring


def zip_loop(bm, L):
    """Close one cut loop of a thin shell: the loop runs along the outer wall
    to where the cut leaves the material and back along the inner wall. Split
    it at its two farthest-apart vertices and zip the two chains together
    with a triangle strip (the rim)."""
    ring = loop_order(L)
    if ring is None or len(ring) < 6:
        return 0
    P = np.array([v.co[:] for v in ring])
    n = len(ring)
    sub = np.arange(0, n, max(1, n // 120))
    d = np.linalg.norm(P[sub][:, None] - P[sub][None], axis=2)
    i0, j0 = np.unravel_index(np.argmax(d), d.shape)
    i0, j0 = sorted((int(sub[i0]), int(sub[j0])))
    A = ring[i0:j0 + 1]
    B = (ring[j0:] + ring[:i0 + 1])[::-1]

    def cum(ch):
        c = np.r_[0.0, np.cumsum([(ch[k + 1].co - ch[k].co).length for k in range(len(ch) - 1)])]
        return c / max(c[-1], 1e-9)
    tA, tB = cum(A), cum(B)
    i = j = 0; made = 0
    while i < len(A) - 1 or j < len(B) - 1:
        if j >= len(B) - 1 or (i < len(A) - 1 and tA[i + 1] <= tB[j + 1]):
            tri = (A[i], A[i + 1], B[j]); i += 1
        else:
            tri = (A[i], B[j + 1], B[j]); j += 1
        if len(set(tri)) == 3:
            try:
                bm.faces.new(tri); made += 1
            except ValueError:
                pass
    return made


def cut_armholes(vest, yc):
    me = vest.data
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    # scan edge envelope: edges between outward- and inward-facing faces
    bm = bmesh.new(); bm.from_mesh(me)
    bm.faces.ensure_lookup_table(); bm.verts.ensure_lookup_table()
    fnorm = np.array([f.normal[:] for f in bm.faces]); fcen = np.array([f.calc_center_median()[:] for f in bm.faces])
    rad = fcen[:, :2] - np.array([0.0, yc]); rad /= np.maximum(np.linalg.norm(rad, axis=1), 1e-9)[:, None]
    outd = (fnorm[:, :2] * rad).sum(1)
    Rp = outline_radius()
    out = {}
    edge_pts = []
    for s in (1, -1):
        side = (s * co[:, 0] > 0.09) & (co[:, 2] > 0.12) & (co[:, 2] < 0.76)
        th_v, rho_v = side_polar(co, yc)
        bpts = []
        for e in bm.edges:
            if len(e.link_faces) == 2:
                a_, b_ = e.link_faces
                if (outd[a_.index] > 0.0) != (outd[b_.index] > 0.0):
                    for v in e.verts:
                        if side[v.index]:
                            bpts.append(v.index)
        bpts = np.unique(np.array(bpts, np.int64))
        tb, rb = th_v[bpts], rho_v[bpts]
        rp_b = r_at(Rp, tb)
        keep = np.abs(rb - rp_b) < 0.035
        tb, rb = tb[keep], rb[keep]
        Rb = np.full(NTH, np.nan)
        for i in range(0, NTH, 4):
            m = ((tb - i) % 360.0) < 4.0
            if m.sum() >= 4:
                Rb[i:i + 4] = np.percentile(rb[m], 80)
        Rb = np.where(np.isnan(Rb), Rp, Rb)
        R = circ_smooth(np.maximum(Rp, Rb + 0.002), 6)
        out[s] = R
        # ---- cut
        w = rho_v - r_at(R, th_v)
        region = side & (w < 0.05)
        sh = bm.verts.layers.shape.new('orig_co')
        for v in bm.verts:
            v[sh] = v.co.copy()
            if region[v.index]:
                v.co.z = float(w[v.index])
        faces = [f for f in bm.faces if all(region[v.index] for v in f.verts) and f.calc_center_median().z < 0.03]
        geom = list({v for f in faces for v in f.verts}) + list({e for f in faces for e in f.edges}) + faces
        res = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-7, plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_inner=True)
        for v in bm.verts:
            v.co = v[sh]
        cut_v = [g for g in res['geom_cut'] if isinstance(g, bmesh.types.BMVert) and g.is_valid]
        edge_pts += [v.co[:] for v in cut_v]
        cut_edges = [g for g in res['geom_cut'] if isinstance(g, bmesh.types.BMEdge) and g.is_valid and g.is_boundary]
        # loose scraps that lost their link to the vest (inside the hole)
        loops, left = [], set(cut_edges)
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
        n_rim = 0
        for L in loops:
            if len(L) >= 6:
                n_rim += zip_loop(bm, L)
        bm.verts.layers.shape.remove(sh)
        bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        bm.to_mesh(me); me.update()
        co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
        bm.free(); bm = bmesh.new(); bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        fnorm = np.array([f.normal[:] for f in bm.faces]); fcen = np.array([f.calc_center_median()[:] for f in bm.faces])
        rad = fcen[:, :2] - np.array([0.0, yc]); rad /= np.maximum(np.linalg.norm(rad, axis=1), 1e-9)[:, None]
        outd = (fnorm[:, :2] * rad).sum(1)
        print(f'  ARMHOLE cut side {s:+d}: {len(loops)} loops ({[len(L) for L in loops[:5]]}), {n_rim} rim faces, '
              f'R {R.min():.3f}..{R.max():.3f} (outline {Rp.min():.3f}..{Rp.max():.3f})')
    # drop loose islands (scraps cut free inside the holes)
    bm.verts.ensure_lookup_table()
    seen, comps = set(), []
    for v0 in bm.verts:
        if v0 in seen:
            continue
        comp = [v0]; seen.add(v0); st = [v0]
        while st:
            v = st.pop()
            for e in v.link_edges:
                u = e.other_vert(v)
                if u not in seen:
                    seen.add(u); comp.append(u); st.append(u)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    small = [v for c in comps[1:] if len(c) < 0.02 * len(comps[0]) for v in c]
    if small:
        bmesh.ops.delete(bm, geom=small, context='VERTS')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free(); me.update()
    print(f'  ARMHOLE loose scraps removed: {len(small)} verts')
    return {'R_pos': out[1].tolist(), 'R_neg': out[-1].tolist(), 'edge_pts': edge_pts}


def _neighbours(me):
    ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get('vertices', ed)
    return ed.reshape(-1, 2)


def _feather(me, disp, fixed, rings=5):
    """Spread fixed displacements over the next rings (halving per ring)."""
    E = _neighbours(me)
    n = len(me.vertices)
    D = disp.copy()
    for _ in range(rings):
        acc = np.zeros((n, 3)); cnt = np.zeros(n)
        np.add.at(acc, E[:, 0], D[E[:, 1]]); np.add.at(cnt, E[:, 0], 1)
        np.add.at(acc, E[:, 1], D[E[:, 0]]); np.add.at(cnt, E[:, 1], 1)
        avg = acc / np.maximum(cnt, 1)[:, None]
        D = np.where(fixed[:, None], disp, 0.5 * avg + 0.5 * D * (np.linalg.norm(D, axis=1) > 0)[:, None])
    return D


def _apply(obj, D):
    me = obj.data
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3) + D
    me.vertices.foreach_set('co', co.ravel()); me.update()


def push_vest_under_hood(vest, hoodie, yc):
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(hoodie, dg)
    me = vest.data
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    phi = np.degrees(np.arctan2(co[:, 0], -(co[:, 1] - yc)))
    reg = np.flatnonzero((co[:, 2] > 0.50) & (np.abs(phi) < 75.0) & (co[:, 1] < 0.06))
    disp = np.zeros_like(co); fixed = np.zeros(len(co), bool)
    for i in reg:
        q = Vector(co[i])
        loc, n, _, d = bvh.find_nearest(q, 0.02)
        if loc is None:
            continue
        sd = (q - loc).dot(n)
        if -0.004 < sd < 0.012:
            t = smoothstep(0.005, 0.012, sd)
            target = -0.0025 + (sd + 0.0025) * t
            disp[i] = np.array(n) * (target - sd)
            fixed[i] = True
    D = _feather(me, disp, fixed)
    _apply(vest, D)
    print(f'  COLLAR vest vertices pushed under the hood rims: {int(fixed.sum())}')


def push_hoodie_under_vest(hoodie, vest, yc, collar=False, max_out=0.010):
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(vest, dg)
    me = hoodie.data
    mw = np.array(hoodie.matrix_world)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    cw = co @ mw[:3, :3].T + mw[:3, 3]
    if collar:
        phi = np.degrees(np.arctan2(cw[:, 0], -(cw[:, 1] - yc)))
        reg = np.flatnonzero((cw[:, 2] > 0.50) & (np.abs(phi) < 75.0) & (cw[:, 1] < 0.06))
    else:
        reg = np.flatnonzero((np.abs(cw[:, 0]) > 0.11) & (cw[:, 2] > 0.12) & (cw[:, 2] < 0.64))
    disp = np.zeros_like(co); fixed = np.zeros(len(co), bool)
    inv = np.linalg.inv(mw[:3, :3])
    for i in reg:
        q = Vector(cw[i])
        loc, n, _, d = bvh.find_nearest(q, 0.012)
        if loc is None:
            continue
        n = Vector(n)
        radial = Vector((loc.x, loc.y - yc, 0.0)).normalized()
        if abs(n.dot(radial)) < 0.5:
            continue                      # rim / edge faces: no clear front and back
        if n.dot(radial) < 0:
            n = -n                        # inner wall: measure against the outward side
        sd = (q - loc).dot(n)
        if -0.0035 < sd < max_out:
            dw = np.array(n) * (-0.0035 - sd)
            disp[i] = dw @ inv.T
            fixed[i] = True
    D = _feather(me, disp, fixed)
    _apply(hoodie, D)
    print(f'  {"COLLAR" if collar else "ARMHOLE"} hoodie vertices pushed behind the vest: {int(fixed.sum())}')


def clean_hoodie_near_armholes(hoodie, edge_pts, radius=0.025, iters=12):
    """The hoodie surface that was hidden under the old torn vest edge is scan
    noise: thin flaps and shards that now show as a torn white fringe beside
    the clean armhole. Small loose islands there are removed and the band
    within `radius` of the new cut edge is Laplacian-smoothed (weight fading
    with distance), which folds the flaps back into the sleeve surface."""
    from mathutils.kdtree import KDTree
    ep = np.asarray(edge_pts)
    kd = KDTree(len(ep))
    for k, q in enumerate(ep.tolist()):
        kd.insert(q, k)
    kd.balance()
    me = hoodie.data
    mw = np.array(hoodie.matrix_world)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    cw = co @ mw[:3, :3].T + mw[:3, 3]
    dist = np.array([kd.find(q)[2] for q in cw.tolist()])
    E = _neighbours(me)
    # loose islands close to the cut
    n = len(co)
    par = np.arange(n)

    def root(i):
        while par[i] != i:
            par[i] = par[par[i]]; i = par[i]
        return i
    for a, b in E:
        ra, rb = root(a), root(b)
        if ra != rb:
            par[ra] = rb
    roots = np.array([root(i) for i in range(n)])
    uniq, inv, cnt = np.unique(roots, return_inverse=True, return_counts=True)
    near_isl = np.zeros(len(uniq), bool)
    far = np.zeros(len(uniq), bool)
    np.logical_or.at(near_isl, inv, dist < 0.03)
    np.logical_or.at(far, inv, dist >= 0.03)
    kill_isl = (cnt[inv] < 400) & near_isl[inv] & ~far[inv]
    # smoothing weights
    w = np.clip(1.0 - dist / radius, 0.0, 1.0)
    w = w * w * (3 - 2 * w)
    w[kill_isl] = 0.0
    P = co.copy()
    for _ in range(iters):
        acc = np.zeros_like(P); c = np.zeros(n)
        np.add.at(acc, E[:, 0], P[E[:, 1]]); np.add.at(c, E[:, 0], 1)
        np.add.at(acc, E[:, 1], P[E[:, 0]]); np.add.at(c, E[:, 1], 1)
        avg = acc / np.maximum(c, 1)[:, None]
        P = P + (avg - P) * (0.6 * w)[:, None]
    me.vertices.foreach_set('co', P.ravel()); me.update()
    if kill_isl.any():
        bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.flatnonzero(kill_isl)], context='VERTS')
        bm.to_mesh(me); bm.free(); me.update()
    print(f'  ARMHOLE hoodie band smoothed: {int((w > 0).sum())} verts, {int(kill_isl.sum())} loose shard verts removed')


def _ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smooth_hood_rims(hoodie, yc, iters=8):
    """Front of the hood: the scan hood rims are thin torn flaps where they
    lie on the vest collar. A light Laplacian pass over the front-collar part
    of the hoodie (fading out over 3 cm) folds the shreds back into the rim."""
    me = hoodie.data
    mw = np.array(hoodie.matrix_world)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    cw = co @ mw[:3, :3].T + mw[:3, 3]
    phi = np.degrees(np.arctan2(cw[:, 0], -(cw[:, 1] - yc)))
    w = _ss(0.47, 0.50, cw[:, 2]) * (1 - _ss(60.0, 80.0, np.abs(phi))) * (1 - _ss(0.03, 0.07, cw[:, 1]))
    E = _neighbours(me); n = len(co)
    P = co.copy()
    for _ in range(iters):
        acc = np.zeros_like(P); c = np.zeros(n)
        np.add.at(acc, E[:, 0], P[E[:, 1]]); np.add.at(c, E[:, 0], 1)
        np.add.at(acc, E[:, 1], P[E[:, 0]]); np.add.at(c, E[:, 1], 1)
        P = P + (acc / np.maximum(c, 1)[:, None] - P) * (0.5 * w)[:, None]
    me.vertices.foreach_set('co', P.ravel()); me.update()
    print(f'  COLLAR hood rims smoothed: {int((w > 0).sum())} verts')
