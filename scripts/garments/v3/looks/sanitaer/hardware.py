"""Sanitaer v3 hardware: 3D details conformed onto the jacket (Blaklader 4890).

  * black knit cuffs (rib) below the flat-cut sleeve hems; they replace the
    scan's untextured stand-in cuff tubes (removed in looks/sanitaer/unwrap.py)
  * black Velcro cuff tabs on the outer side of both sleeve ends
  * black rubber pullers on the chest pocket zip and the front zip slider
  * silver front zip coil along both open front edges (on the visible edge)
  * cap: SobralUV islands + baked scan photo, so the zone mask can tint the
    cap with the helmet palette while its Carhartt patch stays (finish.py)

Pieces use PaintUV mapped onto swatch tiles in ATLAS_RECTS['extra'] (painted
by finish.py): 'knit' and 'black_hw' are fixed colours on every palette.

    blender -b assets-src/sanitaer-v3/sanitaer-v3.blend --python scripts/garments/v3/looks/sanitaer/hardware.py -- sanitaer
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.kdtree import KDTree

SWATCH_UV = {
    'primary':  (0.06, 0.06, 0.12, 0.12),
    'secondary': (0.18, 0.06, 0.24, 0.12),
    'black_hw': (0.30, 0.06, 0.34, 0.10),
    'knit':     (0.39, 0.06, 0.44, 0.10),
    'silver':   (0.06, 0.16, 0.10, 0.20),
}


def act(*objs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[-1]


def set_uv_box(obj, swatch_key, keep_aspect=False):
    me = obj.data
    uvl = me.uv_layers.get('PaintUV') or me.uv_layers.new(name='PaintUV')
    me.uv_layers.active = uvl
    uvl.active_render = True
    u0, v0, u1, v1 = SWATCH_UV[swatch_key]
    uc, vc = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    if not keep_aspect:
        for l in uvl.data:
            l.uv = (uc, vc)
        return
    # Map local X, Y of mesh onto [u0..u1, v0..v1] (local Z is box thickness; XY is front graphic face)
    co = np.array([v.co for v in me.vertices])
    xmin, xmax = co[:, 0].min(), co[:, 0].max()
    ymin, ymax = co[:, 1].min(), co[:, 1].max()
    for p in me.polygons:
        for li, vi in zip(p.loop_indices, p.vertices):
            tx = (co[vi, 0] - xmin) / max(xmax - xmin, 1e-6)
            ty = (co[vi, 1] - ymin) / max(ymax - ymin, 1e-6)
            uvl.data[li].uv = (u0 + tx * (u1 - u0), v0 + ty * (v1 - v0))


def ray_frame(obj, origin, direction):
    ok, loc, nrm, _ = obj.ray_cast(Vector(origin), Vector(direction))
    if not ok:
        return None, None
    n = nrm.normalized()
    up = Vector((0, 0, 1))
    if abs(n.dot(up)) > 0.92:
        up = Vector((0, 1, 0))
    right = up.cross(n).normalized()
    up = n.cross(right).normalized()
    # Rotation matrix with local +Z = surface normal, +Y = up, +X = right
    rot = Matrix((right, up, n)).transposed().to_4x4()
    return loc, rot


def make_box_mesh(name, sx, sy, sz, bevel=0.001, swatch='primary'):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, sx * 0.3, sy * 0.3, sz * 0.3), segments=2, affect='EDGES')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    set_uv_box(obj, swatch)
    return obj


def make_conformed_patch(name, target_obj, loc, rot, width, height, thickness, nx=6, ny=6, offset=0.001, swatch='secondary', tilt_deg=0.0):
    """Build a beveled 3D flap/strap conformed directly to target_obj's surface."""
    bm = bmesh.new()
    verts_top = []
    verts_bot = []
    rad_tilt = math.radians(tilt_deg)
    c_t, s_t = math.cos(rad_tilt), math.sin(rad_tilt)
    n_vec = Vector((rot[0][2], rot[1][2], rot[2][2]))
    r_vec = Vector((rot[0][0], rot[1][0], rot[2][0]))
    u_vec = Vector((rot[0][1], rot[1][1], rot[2][1]))

    for iy in range(ny):
        fy = (iy / (ny - 1) - 0.5) * height
        row_t, row_b = [], []
        for ix in range(nx):
            fx = (ix / (nx - 1) - 0.5) * width
            rx = fx * c_t - fy * s_t
            ry = fx * s_t + fy * c_t
            expected = loc + r_vec * rx + u_vec * ry
            p_probe = expected + n_vec * 0.08
            ok, hit, hn, _ = target_obj.ray_cast(p_probe, -n_vec)
            if (not ok) or (hit - expected).length > 0.055 or hn.dot(n_vec) < 0.20:
                hit = expected
                hn = n_vec
            hn = hn.normalized()
            vb = bm.verts.new(hit + hn * (offset - 0.001))
            vt = bm.verts.new(hit + hn * (offset + thickness))
            row_b.append(vb)
            row_t.append(vt)
        verts_bot.append(row_b)
        verts_top.append(row_t)

    for iy in range(ny - 1):
        for ix in range(nx - 1):
            bm.faces.new((verts_top[iy][ix], verts_top[iy][ix + 1], verts_top[iy + 1][ix + 1], verts_top[iy + 1][ix]))
            bm.faces.new((verts_bot[iy][ix], verts_bot[iy + 1][ix], verts_bot[iy + 1][ix + 1], verts_bot[iy][ix + 1]))
    # Side walls
    for ix in range(nx - 1):
        bm.faces.new((verts_bot[0][ix], verts_bot[0][ix + 1], verts_top[0][ix + 1], verts_top[0][ix]))
        bm.faces.new((verts_top[-1][ix], verts_top[-1][ix + 1], verts_bot[-1][ix + 1], verts_bot[-1][ix]))
    for iy in range(ny - 1):
        bm.faces.new((verts_top[iy][0], verts_top[iy + 1][0], verts_bot[iy + 1][0], verts_bot[iy][0]))
        bm.faces.new((verts_bot[iy][-1], verts_bot[iy + 1][-1], verts_top[iy + 1][-1], verts_top[iy][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    set_uv_box(obj, swatch)
    act(obj)
    bpy.ops.object.shade_smooth()
    return obj


def make_knit_cuffs(hands_obj, jacket_obj):
    """Black rib-knit cuffs around the wrists, 2 cm below the sleeve hem and
    1.2 cm up inside it (adapted from looks/strassenbau/hardware.py)."""
    hco = np.array([v.co for v in hands_obj.data.vertices])
    jco = np.array([v.co for v in jacket_obj.data.vertices])
    cuffs = []
    for sgn, lbl in ((-1, 'R'), (1, 'L')):
        hm = sgn * hco[:, 0] > 0.18
        jm = (sgn * jco[:, 0] > 0.19) & (jco[:, 2] < 0.03)
        z_jmin = float(jco[jm, 2].min())
        # Protrude cleanly below sleeve rim (-0.015) and overlap 2.8cm inside outer sleeve wall
        # without shrinking inside the wrist skin or clipping outside the yellow sleeve.
        z0 = z_jmin - 0.020
        # 1.2cm overlap inside the sleeve (was 2.8): higher up, its top showed
        # through the sleeve / torso gap as navy spikes above the hem
        z1 = z_jmin + 0.012
        nz, na = 14, 36
        zs = np.linspace(z0, z1, nz)
        bm = bmesh.new()
        rings = []
        # Compute sleeve rim center & inner radius around cuff opening
        rim_pts = jco[jm & (jco[:, 2] <= z_jmin + 0.028)]
        cx_rim, cy_rim = float(rim_pts[:, 0].mean()), float(rim_pts[:, 1].mean())
        for iz, z in enumerate(zs):
            t_in = max(0.0, min(1.0, (z - z_jmin) / 0.012))
            hband = hco[hm & (np.abs(hco[:, 2] - min(z, z_jmin + 0.005)) < 0.016)]
            if len(hband) < 10:
                hband = hco[hm & (np.abs(hco[:, 2] - z_jmin) < 0.030)]
            cx_h, cy_h = float(hband[:, 0].mean()), float(hband[:, 1].mean())
            sband = jco[jm & (np.abs(jco[:, 2] - max(z, z_jmin + 0.005)) < 0.015)]
            if len(sband) < 12:
                sband = rim_pts
            cx_s, cy_s = float(sband[:, 0].mean()), float(sband[:, 1].mean())
            cx = cx_h * (1.0 - t_in) + cx_s * t_in
            cy = cy_h * (1.0 - t_in) + cy_s * t_in
            ring = []
            for ia in range(na):
                ang = 2 * math.pi * ia / na
                dx, dy = math.cos(ang), math.sin(ang)
                # Wrist radius
                hdots = (hband[:, 0] - cx) * dx + (hband[:, 1] - cy) * dy
                hperp = np.abs(-(hband[:, 0] - cx) * dy + (hband[:, 1] - cy) * dx)
                hnear = (hdots > 0) & (hperp < 0.015)
                r_hand = float(np.percentile(hdots[hnear], 90)) if hnear.any() else 0.035
                # Sleeve radius
                sdots = (sband[:, 0] - cx) * dx + (sband[:, 1] - cy) * dy
                sperp = np.abs(-(sband[:, 0] - cx) * dy + (sband[:, 1] - cy) * dx)
                snear = (sdots > 0) & (sperp < 0.016)
                r_slv = float(np.percentile(sdots[snear], 55)) if snear.any() else 0.044

                if iz == 0:
                    r = r_hand + 0.0014 + 0.00045 * math.cos(30 * ang)
                elif z <= z_jmin + 0.006:
                    # Smoothly bridge wrist out to inner sleeve rim so ZERO gap between wrist and yellow cuff!
                    r = max(r_hand + 0.0020, min(r_slv - 0.0022, r_hand + 0.0055)) + 0.00045 * math.cos(30 * ang)
                else:
                    # Inside sleeve: softly taper 3.5mm inside sleeve perimeter while staying clear of outer wrist
                    r = max(r_hand + 0.0002, min(r_slv - 0.0035, r_hand + 0.0030))
                # Per direction, stay 2mm inside the sleeve's own inner wall:
                # the ring percentiles above let the cuff poke through where
                # the scanned sleeve dents in (navy scallops along the hem)
                if z > z_jmin - 0.002:
                    ok_w, hit_w, _, _ = jacket_obj.ray_cast(Vector((cx, cy, z)), Vector((dx, dy, 0.0)))
                    if ok_w:
                        d_w = math.hypot(hit_w.x - cx, hit_w.y - cy)
                        if d_w < r + 0.012:
                            r = max(min(r, d_w - 0.0020), r_hand + 0.0002)
                ring.append(bm.verts.new((cx + dx * r, cy + dy * r, z)))
            rings.append(ring)
        # Solid inward diaphragm sealing cuff around wrist skin (zero white background peek-through!)
        inner_plug = []
        cx0 = sum(u.co.x for u in rings[0]) / na
        cy0 = sum(u.co.y for u in rings[0]) / na
        for v in rings[0]:
            inner_plug.append(bm.verts.new((cx0 + (v.co.x - cx0) * 0.55, cy0 + (v.co.y - cy0) * 0.55, v.co.z + 0.009)))
        top_center = bm.verts.new((
            sum(u.co.x for u in rings[-1]) / na,
            sum(u.co.y for u in rings[-1]) / na,
            z1 - 0.002,
        ))
        for iz in range(nz - 1):
            for ia in range(na):
                bm.faces.new((rings[iz][ia], rings[iz][(ia + 1) % na], rings[iz + 1][(ia + 1) % na], rings[iz + 1][ia]))
        for ia in range(na):
            bm.faces.new((inner_plug[ia], inner_plug[(ia + 1) % na], rings[0][(ia + 1) % na], rings[0][ia]))
            bm.faces.new((inner_plug[ia], top_center, inner_plug[(ia + 1) % na]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(f'HW_knitcuff_{lbl}')
        bm.to_mesh(me); bm.free()
        cuff = bpy.data.objects.new(f'HW_knitcuff_{lbl}', me)
        bpy.context.scene.collection.objects.link(cuff)
        set_uv_box(cuff, 'knit')
        act(cuff); bpy.ops.object.shade_smooth()
        cuffs.append(cuff)
    return cuffs



def make_puller(name, loc, rot, length=0.020, tilt_deg=0.0):
    """Black slider + hanging rubber puller tab (fixed black)."""
    slider = make_box_mesh(name + '_slider', 0.0055, 0.0075, 0.0032, bevel=0.0006, swatch='black_hw')
    slider.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation((0, 0, 0.0016))
    act(slider); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    tab = make_box_mesh(name + '_tab', 0.0062, length, 0.0024, bevel=0.0009, swatch='black_hw')
    tab.matrix_world = (Matrix.Translation(loc) @ rot
                        @ Euler((math.radians(8), 0, math.radians(tilt_deg))).to_matrix().to_4x4()
                        @ Matrix.Translation((0, -0.0035 - 0.5 * length, 0.0030)))
    act(tab); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return [slider, tab]


TORSO_RECT = (0.03, 0.52, 0.47, 0.96)


def make_front_zip(jacket):
    """Silver coil along both open front edges. The jacket shell is closed
    (outer wall + inner wall in the lining island) and its open edge rolls
    inward, so neither the rim between the torso and lining charts (hidden
    behind the fold) nor paint (the fold is squeezed into a few texels of the
    cylindrical torso chart) can carry the coil. It is geometry on the visible
    edge: per height, the outer-chart vertex closest to the centre line, the
    edge seen from the front; a toothed tube half sunk into that edge."""
    me = jacket.data
    uvl = me.uv_layers.get('PaintUV')
    if uvl is None:
        print('front zip: no PaintUV on jacket'); return []
    mw = jacket.matrix_world
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float32); me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    co = (np.array(mw)[:3, :3] @ co.T).T + np.array(mw)[:3, 3]
    # vertices used by outer torso-chart faces
    nl = len(me.loops)
    luv = np.empty(nl * 2, np.float32); uvl.data.foreach_get('uv', luv); luv = luv.reshape(-1, 2)
    lv = np.empty(nl, np.int32); me.loops.foreach_get('vertex_index', lv)
    u0, v0, u1, v1 = TORSO_RECT
    in_t = (luv[:, 0] >= u0) & (luv[:, 0] <= u1) & (luv[:, 1] >= v0) & (luv[:, 1] <= v1)
    outer = np.zeros(nv, bool); outer[lv[in_t]] = True
    phi = np.degrees(np.arctan2(co[:, 0], -co[:, 1]))
    vn = np.empty(nv * 3, np.float32); me.vertices.foreach_get('normal', vn)
    vn = (np.array(mw.to_3x3().inverted().transposed()) @ vn.reshape(-1, 3).T).T
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
    # front-facing outer cloth only: the edge as seen from the front
    cand = outer & (np.abs(phi) < 40) & (co[:, 1] < -0.04) & (vn[:, 1] < -0.25)
    from mathutils.bvhtree import BVHTree
    polys = [tuple(p_.vertices) for p_ in me.polygons]
    bvh = BVHTree.FromPolygons([Vector(c) for c in co], polys)
    objs = []
    def med(v, h):
        vp = np.pad(v, h, mode='edge')
        return np.array([np.median(vp[i:i + 2 * h + 1]) for i in range(len(v))])

    def box(v, h):
        return np.convolve(np.pad(v, h, mode='edge'), np.ones(2 * h + 1) / (2 * h + 1), 'valid')

    for side in (-1, 1):
        cs = cand & (np.sign(co[:, 0]) == side)
        # full length: front hem (z ~0.0) to the top of the collar stand
        zq = np.arange(0.004, 0.5605, 0.0015)
        ex, ey = [], []
        for zc in zq:
            s_ = cs & (np.abs(co[:, 2] - zc) < 0.004)
            # below z 0.026 the bin also holds the rolled hem running across
            # the front: no edge there, it is extrapolated from above
            if s_.sum() < 5 or zc < 0.026:
                ex.append(np.nan); ey.append(np.nan); continue
            q = co[s_]; ax = np.abs(q[:, 0])
            xe = np.percentile(ax, 4)
            near = ax < xe + 0.005
            ex.append(side * xe); ey.append(np.percentile(q[near, 1], 15))   # front face at the edge
        ex, ey = np.array(ex), np.array(ey)
        ok = np.isfinite(ex)
        if ok.sum() < 20:
            print(f'front zip side {side}: edge not found'); continue
        ex = np.interp(zq, zq[ok], ex[ok]); ey = np.interp(zq, zq[ok], ey[ok])
        ex, ey = med(ex, 8), med(ey, 8)
        ex, ey = box(ex, 12), box(ey, 8)
        ex = ex + side * 0.0012
        C = np.stack([ex, ey, zq], 1)
        T = np.gradient(C, axis=0); T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-6)
        # outward: forward, a little toward the centre line
        N = np.tile(np.array([-side * 0.35, -1.0, 0.0]), (len(C), 1))
        N -= T * np.sum(N * T, axis=1, keepdims=True)
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-6)
        B = np.cross(T, N)
        R0, SEG = 0.0017, 8
        sl = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
        # taper both ends over 7 mm (into the hem / the collar top), closed
        d_end = np.minimum(sl, sl[-1] - sl)
        taper = 0.30 + 0.70 * np.clip(d_end / 0.007, 0.0, 1.0) ** 0.5
        verts, faces = [], []
        for i in range(len(C)):
            tooth = 0.5 + 0.5 * math.cos(2 * math.pi * sl[i] / 0.0026)
            r = R0 * (0.82 + 0.28 * tooth) * taper[i]
            centre = C[i] + N[i] * (R0 * 0.15)
            for k2 in range(SEG):
                a_ = 2 * math.pi * k2 / SEG
                verts.append(tuple(centre + r * math.cos(a_) * N[i] + r * 0.9 * math.sin(a_) * B[i]))
        for i in range(len(C) - 1):
            for k2 in range(SEG):
                a0, a1 = i * SEG + k2, i * SEG + (k2 + 1) % SEG
                faces.append((a0, a1, a1 + SEG, a0 + SEG))
        for i_end, sgn in ((0, -1), (len(C) - 1, 1)):
            verts.append(tuple(C[i_end] + N[i_end] * (R0 * 0.15) + T[i_end] * sgn * R0 * 0.25))
            pole = len(verts) - 1
            for k2 in range(SEG):
                a0, a1 = i_end * SEG + k2, i_end * SEG + (k2 + 1) % SEG
                faces.append((a1, a0, pole) if sgn < 0 else (a0, a1, pole))
        mz = bpy.data.meshes.new(f'HW_zipcoil_{side}')
        mz.from_pydata(verts, [], faces)
        ob = bpy.data.objects.new(mz.name, mz)
        bpy.context.scene.collection.objects.link(ob)
        set_uv_box(ob, 'silver')
        act(ob); bpy.ops.object.shade_smooth()
        objs.append(ob)
        print(f'front zip side {side}: z {zq[0]:.3f}..{zq[-1]:.3f}, edge x {ex.min():.3f}..{ex.max():.3f}, {len(C)} rings')
    return objs


# Cap (helmet role) PaintUV islands in the free part of ATLAS_RECTS['extra'];
# finish.py fills them from the baked cap photo (keep in sync with finish.py)
CAP_CROWN = (0.135, 0.138, 0.470, 0.214)
CAP_BRIM_TOP = (0.135, 0.220, 0.300, 0.270)
CAP_BRIM_BOT = (0.305, 0.220, 0.470, 0.270)
CAP_KEEP_UV = (0.466, 0.036)          # unpainted texel: zones 0 -> the cap's own photo


def make_cap_paint(cap, out_png):
    """Give the Carhartt cap a SobralUV layer (TEXCOORD_1) in the zone atlas so
    the viewer's zone shader can tint it with the helmet palette colour while
    the patch stays as fixed detail, and bake its scan photo into those
    islands (out_png, read by finish.py).
      crown        cylindrical (azimuth x polar angle from the dome top)
      brim         planar top / underside
      inner faces  (lining seen through the back opening) -> one unpainted
                   texel, so they keep the scan photo"""
    me = cap.data
    mw = cap.matrix_world
    nv = len(me.vertices)
    co = np.array([mw @ v.co for v in me.vertices])
    fc = np.array([mw @ p_.center for p_ in me.polygons])
    fn = np.array([(mw.to_3x3() @ p_.normal).normalized() for p_ in me.polygons])
    top = fc[:, 2] > 0.93
    cx, cy = fc[top, 0].mean(), fc[top, 1].mean()
    z0 = 0.83
    # classify faces
    brim = ((fc[:, 1] < -0.12) & (fc[:, 2] < 0.88)) | ((fc[:, 1] < -0.095) & (fc[:, 2] < 0.875) & (np.abs(fn[:, 2]) > 0.35))
    radial = np.stack([fc[:, 0] - cx, fc[:, 1] - cy, np.maximum(fc[:, 2] - z0, 0.0)], 1)
    radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-9)
    inner = ~brim & (np.sum(radial * fn, axis=1) < -0.15)
    brim_top = brim & (fn[:, 2] >= 0.0)
    # per-vertex crown coordinates
    az = (np.arctan2(co[:, 0] - cx, -(co[:, 1] - cy)) + math.pi) / (2 * math.pi)     # front 0.5, seam at the back
    rv = np.hypot(co[:, 0] - cx, co[:, 1] - cy)
    th = np.degrees(np.arctan2(rv, co[:, 2] - z0))                                   # 0 at the top
    pv = np.clip(1.0 - th / 118.0, 0.0, 1.0)

    def to_rect(r, uu, vv):
        return r[0] + uu * (r[2] - r[0]), r[1] + vv * (r[3] - r[1])

    uvl = me.uv_layers.get('SobralUV') or me.uv_layers.new(name='SobralUV')
    base = me.uv_layers[0]
    base.active_render = True
    data = uvl.data
    for f in me.polygons:
        vids = list(f.vertices)
        li = list(f.loop_indices)
        if inner[f.index]:
            for l in li:
                data[l].uv = CAP_KEEP_UV
            continue
        if brim[f.index]:
            r = CAP_BRIM_TOP if brim_top[f.index] else CAP_BRIM_BOT
            for l, vi in zip(li, vids):
                uu = (co[vi, 0] + 0.105) / 0.21
                if not brim_top[f.index]:
                    uu = 1.0 - uu
                vv = (co[vi, 1] + 0.205) / 0.13
                data[l].uv = to_rect(r, min(max(uu, 0.0), 1.0), min(max(vv, 0.0), 1.0))
            continue
        us = az[vids].copy()
        if us.max() - us.min() > 0.5:          # straddles the back seam
            us = np.where(us < 0.5, us + 1.0, us)
            if us.mean() > 1.0:
                us -= 1.0
        polar = th[vids] < 2.5                  # the pole: take the face's other azimuths
        if polar.any() and (~polar).any():
            us[polar] = us[~polar].mean()
        for l, vi, uu in zip(li, vids, us):
            data[l].uv = to_rect(CAP_CROWN, uu, pv[vi])
    print(f'cap SobralUV: {int(brim_top.sum())} brim-top, {int((brim & ~brim_top).sum())} brim-under, '
          f'{int(inner.sum())} inner, {int((~brim & ~inner).sum())} crown faces')

    # bake the scan photo (its own UVMap) into the SobralUV islands
    mat = me.materials[0]
    src_img = next(n.image for n in mat.node_tree.nodes
                   if n.type == 'TEX_IMAGE' and n.image and any(l.to_socket.name == 'Base Color' for l in n.outputs[0].links))
    bake_img = bpy.data.images.new('cap_bake', 4096, 4096, alpha=True)
    bake_img.generated_color = (0, 0, 0, 0)
    bm_ = bpy.data.materials.new('cap_bake_mat'); bm_.use_nodes = True
    nt = bm_.node_tree; nt.nodes.clear()
    uvn = nt.nodes.new('ShaderNodeUVMap'); uvn.uv_map = base.name
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = src_img
    em = nt.nodes.new('ShaderNodeEmission')
    outn = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(uvn.outputs['UV'], tex.inputs['Vector'])
    nt.links.new(tex.outputs['Color'], em.inputs['Color'])
    nt.links.new(em.outputs[0], outn.inputs['Surface'])
    tgt = nt.nodes.new('ShaderNodeTexImage'); tgt.image = bake_img
    nt.nodes.active = tgt
    me.materials[0] = bm_
    me.uv_layers.active = uvl
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 1
    sc.cycles.device = 'CPU'
    sc.render.bake.margin = 6
    sc.render.bake.use_clear = True
    hidden = []
    for o in bpy.context.view_layer.objects:
        if o is not cap and not o.hide_render:
            hidden.append(o); o.hide_render = True
    act(cap)
    bpy.ops.object.bake(type='EMIT')
    for o in hidden:
        o.hide_render = False
    me.materials[0] = mat
    bpy.data.materials.remove(bm_)
    me.uv_layers.active = base
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    bake_img.save_render(out_png, scene=sc)
    bpy.data.images.remove(bake_img)
    print('BAKED cap photo ->', out_png)


def main():
    for o in list(bpy.data.objects):
        if o.name.startswith('HW_'):
            bpy.data.objects.remove(o, do_unlink=True)
    jacket = bpy.data.objects['Worker_fabric_primary']
    hands = bpy.data.objects['Worker_neutral_hands']
    hw_j = []

    # 1. Knit cuffs
    hw_j.extend(make_knit_cuffs(hands, jacket))

    # 2. Velcro cuff tabs on the outer side of each sleeve end (4890: black tab)
    for sgn, lbl in ((-1, 'R'), (1, 'L')):
        loc, rot = ray_frame(jacket, (sgn * 0.45, 0.010, -0.018), (-sgn, 0, 0))
        if loc:
            hw_j.append(make_conformed_patch(f'HW_velcro_{lbl}', jacket, loc, rot, 0.044, 0.017, 0.0022,
                                             nx=8, ny=4, offset=0.0005, swatch='black_hw', tilt_deg=-sgn * 4.0))

    # 3. Chest pocket zip puller (top of the zip, wearer's right chest)
    loc, rot = ray_frame(jacket, (-0.1205, -0.5, 0.479), (0, 1, 0))
    if loc:
        hw_j.extend(make_puller('HW_chestzip', loc, rot, length=0.018, tilt_deg=3))

    # 4. Front zip coil (silver, both edges) and slider at the bottom of the
    #    wearer's left front edge
    hw_j.extend(make_front_zip(jacket))
    loc, rot = ray_frame(jacket, (0.050, -0.5, 0.014), (0, 1, 0))
    if loc:
        hw_j.extend(make_puller('HW_frontzip', loc, rot, length=0.016, tilt_deg=-4))

    # 5. Cap: SobralUV islands + baked photo (helmet role on the zone mask)
    cap = bpy.data.objects.get('Worker_helmet')
    if cap:
        out_dir = os.path.dirname(bpy.data.filepath)
        make_cap_paint(cap, os.path.join(out_dir, 'sanitaer-v3-cap-bake.png'))

    act(*hw_j)
    bpy.ops.object.join()
    bpy.context.view_layer.objects.active.name = 'HW_jacket'
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
    print(f'ADDED hardware: HW_jacket ({len(bpy.data.objects["HW_jacket"].data.polygons)} polys)')


if __name__ == '__main__':
    main()
