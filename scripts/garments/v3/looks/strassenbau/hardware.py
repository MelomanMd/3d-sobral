"""Garment pipeline v3, step 2b: generate crisp 3D hardware, cuffs, belt loops,
pockets, D-rings, cyan Q zipper pullers, snap button, and hood cord locks
conformed directly onto the Strassenbau jacket and trousers shells.

All pieces use 'PaintUV' mapped to dedicated swatch tiles inside ATLAS_RECTS['extra'],
so primary/secondary-colored add-ons automatically recolour in sync with palettes
while fixed-color hardware (black D-rings/snaps/cords, cyan Q pullers) stays invariant.

Usage:
    blender -b assets-src/strassenbau-v3/strassenbau-v3.blend \
        --python scripts/garments/v3/add_hardware_strassenbau.py -- strassenbau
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
    'cyan_q':   (0.39, 0.06, 0.44, 0.10),
    'synq_lbl': (0.06, 0.16, 0.14, 0.20),
    'q_tag':    (0.18, 0.16, 0.22, 0.20),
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


def make_trapezoid_patch(name, target_obj, loc, rot, width, h_left, h_right, thickness, top_taper=0.0, bot_taper=0.0, nx=10, ny=6, offset=0.001, swatch='secondary'):
    """Build a conformed trapezoid panel whose top & bottom edges can have different heights (e.g. slanted pockets or back flaps)."""
    bm = bmesh.new()
    verts_top, verts_bot = [], []
    n_vec = Vector((rot[0][2], rot[1][2], rot[2][2]))
    r_vec = Vector((rot[0][0], rot[1][0], rot[2][0]))
    u_vec = Vector((rot[0][1], rot[1][1], rot[2][1]))
    h_max = max(h_left, h_right)
    for iy in range(ny):
        ty = iy / (ny - 1)  # 0=bottom, 1=top
        taper = bot_taper * (1.0 - ty) + top_taper * ty
        w_cur = max(0.01, width - 2.0 * taper)
        row_t, row_b = [], []
        for ix in range(nx):
            tx = ix / (nx - 1)  # 0=left(-r_vec), 1=right(+r_vec)
            fx = (tx - 0.5) * w_cur
            h_cur = h_left * (1.0 - tx) + h_right * tx
            y_bot = 0.5 * h_max - h_cur
            y_top = 0.5 * h_max
            fy = y_bot * (1.0 - ty) + y_top * ty
            expected = loc + r_vec * fx + u_vec * fy
            ok, hit, hn, _ = target_obj.ray_cast(expected + n_vec * 0.09, -n_vec)
            if (not ok) or (hit - expected).length > 0.055 or hn.dot(n_vec) < 0.20:
                hit = expected
                hn = n_vec
            hn = hn.normalized()
            row_b.append(bm.verts.new(hit + hn * (offset - 0.001)))
            row_t.append(bm.verts.new(hit + hn * (offset + thickness)))
        verts_bot.append(row_b)
        verts_top.append(row_t)

    for iy in range(ny - 1):
        for ix in range(nx - 1):
            bm.faces.new((verts_top[iy][ix], verts_top[iy][ix + 1], verts_top[iy + 1][ix + 1], verts_top[iy + 1][ix]))
            bm.faces.new((verts_bot[iy][ix], verts_bot[iy + 1][ix], verts_bot[iy + 1][ix + 1], verts_bot[iy][ix + 1]))
    for ix in range(nx - 1):
        bm.faces.new((verts_bot[0][ix], verts_bot[0][ix + 1], verts_top[0][ix + 1], verts_top[0][ix]))
        bm.faces.new((verts_top[-1][ix], verts_top[-1][ix + 1], verts_bot[-1][ix + 1], verts_bot[-1][ix]))
    for iy in range(ny - 1):
        bm.faces.new((verts_top[iy][0], verts_top[iy + 1][0], verts_bot[iy + 1][0], verts_bot[iy][0]))
        bm.faces.new((verts_bot[iy][-1], verts_bot[iy + 1][-1], verts_top[iy + 1][-1], verts_top[iy][-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    set_uv_box(obj, swatch)
    act(obj); bpy.ops.object.shade_smooth()
    return obj


def make_d_ring(name, loc, rot, scale=1.0):
    """Webbing tab (secondary) + black D-ring loop (black_hw)."""
    objs = []
    # Tab
    tab = make_box_mesh(name + '_tab', 0.011 * scale, 0.014 * scale, 0.004 * scale, bevel=0.0008, swatch='secondary')
    tab.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation((0, 0, 0.002))
    act(tab); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    objs.append(tab)

    # D-ring torus/loop hanging down (-Y in local frame)
    bm = bmesh.new()
    segs = 18
    r_major = 0.0085 * scale
    r_minor = 0.0016 * scale
    ring_pts = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        # Flat top D shape
        x = math.cos(a) * r_major
        y = min(math.sin(a) * r_major, 0.002 * scale) - 0.008 * scale
        ring_pts.append(Vector((x, y, 0)))
    rings = []
    for i in range(segs):
        p = ring_pts[i]
        t = (ring_pts[(i + 1) % segs] - ring_pts[(i - 1) % segs]).normalized()
        n = Vector((0, 0, 1))
        b = t.cross(n).normalized()
        loop = []
        for j in range(8):
            phi = 2 * math.pi * j / 8
            v = p + (b * math.cos(phi) + n * math.sin(phi)) * r_minor
            loop.append(bm.verts.new(v))
        rings.append(loop)
    for i in range(segs):
        r0, r1 = rings[i], rings[(i + 1) % segs]
        for j in range(8):
            bm.faces.new((r0[j], r0[(j + 1) % 8], r1[(j + 1) % 8], r1[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + '_ring')
    bm.to_mesh(me); bm.free()
    ring = bpy.data.objects.new(name + '_ring', me)
    bpy.context.scene.collection.objects.link(ring)
    set_uv_box(ring, 'black_hw')
    ring.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation((0, -0.004 * scale, 0.004 * scale)) @ Euler((math.radians(12), 0, 0)).to_matrix().to_4x4()
    act(ring); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    objs.append(ring)
    return objs


def make_q_puller(name, loc, rot, tilt_z=0.0):
    """Cyan Q zipper puller + tiny black slider head."""
    slider = make_box_mesh(name + '_slider', 0.006, 0.008, 0.004, bevel=0.0007, swatch='black_hw')
    slider.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation((0, 0, 0.002))
    act(slider); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    pull = make_box_mesh(name + '_tab', 0.009, 0.017, 0.003, bevel=0.0008, swatch='cyan_q')
    # Map UV with keep_aspect so the white Q sits cleanly on the front face
    set_uv_box(pull, 'cyan_q', keep_aspect=True)
    pull.matrix_world = (
        Matrix.Translation(loc) @ rot
        @ Euler((math.radians(15), 0, math.radians(tilt_z))).to_matrix().to_4x4()
        @ Matrix.Translation((0, -0.011, 0.004))
    )
    act(pull); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return [slider, pull]


def make_storm_cuffs(hands_obj, jacket_obj):
    """Build protruding navy ribbed storm cuffs snugly around the wrists."""
    hco = np.array([v.co for v in hands_obj.data.vertices])
    jco = np.array([v.co for v in jacket_obj.data.vertices])
    cuffs = []
    for sgn, lbl in ((-1, 'R'), (1, 'L')):
        hm = sgn * hco[:, 0] > 0.18
        jm = (sgn * jco[:, 0] > 0.19) & (jco[:, 2] < 0.03)
        z_jmin = float(jco[jm, 2].min())
        # Protrude cleanly below sleeve rim (-0.015) and overlap 2.8cm inside outer sleeve wall
        # without shrinking inside the wrist skin or clipping outside the yellow sleeve.
        z0 = z_jmin - 0.014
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
                    r = r_hand + 0.0014 + 0.0004 * math.cos(18 * ang)
                elif z <= z_jmin + 0.006:
                    # Smoothly bridge wrist out to inner sleeve rim so ZERO gap between wrist and yellow cuff!
                    r = max(r_hand + 0.0020, min(r_slv - 0.0022, r_hand + 0.0055)) + 0.0004 * math.cos(18 * ang)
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
        me = bpy.data.meshes.new(f'HW_cuff_{lbl}')
        bm.to_mesh(me); bm.free()
        cuff = bpy.data.objects.new(f'HW_cuff_{lbl}', me)
        bpy.context.scene.collection.objects.link(cuff)
        set_uv_box(cuff, 'secondary')
        act(cuff); bpy.ops.object.shade_smooth()
        cuffs.append(cuff)
    return cuffs


def transfer_nearest_uv(src_obj, dst_obj, uv_name='PaintUV'):
    """Copy PaintUV from nearest vertex of src_obj so seam-backing geometry carries exact tape/pattern colors."""
    s_me = src_obj.data
    s_uvl = s_me.uv_layers.get(uv_name)
    if not s_uvl:
        return
    vert_uv = {}
    for p in s_me.polygons:
        for li, vi in zip(p.loop_indices, p.vertices):
            if vi not in vert_uv:
                vert_uv[vi] = s_uvl.data[li].uv.copy()
    kd = KDTree(len(s_me.vertices))
    for i, v in enumerate(s_me.vertices):
        kd.insert(v.co, i)
    kd.balance()

    d_me = dst_obj.data
    d_uvl = d_me.uv_layers.get(uv_name) or d_me.uv_layers.new(name=uv_name)
    d_me.uv_layers.active = d_uvl
    d_uvl.active_render = True
    for p in d_me.polygons:
        for li, vi in zip(p.loop_indices, p.vertices):
            _, idx, _ = kd.find(d_me.vertices[vi].co)
            d_uvl.data[li].uv = vert_uv.get(idx, (0.09, 0.09))


def make_armhole_plugs(jacket_obj):
    """Build 4mm-recessed armhole sleeve-to-torso gusset tubes (z=0.33..0.50) with UV transfer
    so armhole/bicep seam gaps (like the inner-armpit gap) never expose the black sweater or sky."""
    objs = []
    for sgn, lbl in ((-1, 'R'), (1, 'L')):
        bm = bmesh.new()
        nx, na = 10, 28
        xs = np.linspace(sgn * 0.145, sgn * 0.222, nx)
        cy0, cz0 = 0.025, 0.420
        rings = []
        for ix, x_val in enumerate(xs):
            t_x = ix / (nx - 1)
            ry = 0.056 - 0.008 * abs(t_x - 0.5)
            rz = 0.088 - 0.012 * abs(t_x - 0.5)
            ring = []
            for ia in range(na):
                ang = 2 * math.pi * ia / na
                dy = math.cos(ang) * ry
                dz = math.sin(ang) * rz
                target_pt = Vector((x_val, cy0 + dy, cz0 + dz))
                # Ray from outside toward armhole axis (x_val, cy0, cz0) to clamp 4.5mm inside outer shell
                rad = Vector((0.0, dy, dz))
                if rad.length > 1e-4:
                    rdir = rad.normalized()
                    probe = Vector((x_val, cy0, cz0)) + rdir * 0.25
                    ok, hit, hn, _ = jacket_obj.ray_cast(probe, -rdir)
                    if ok and abs(hit.x - x_val) < 0.035 and (hit - Vector((x_val, cy0, cz0))).length < 0.14:
                        pt = hit - rdir * 0.0055
                        # Cap strictly inside target ellipse if outer sleeve dips wider
                        if (pt - Vector((x_val, cy0, cz0))).length > rad.length:
                            pt = target_pt
                    else:
                        pt = target_pt
                else:
                    pt = target_pt
                ring.append(bm.verts.new(pt))
            rings.append(ring)
        for ix in range(nx - 1):
            for ia in range(na):
                bm.faces.new((rings[ix][ia], rings[ix][(ia + 1) % na], rings[ix + 1][(ia + 1) % na], rings[ix + 1][ia]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(f'HW_armhole_plug_{lbl}')
        bm.to_mesh(me); bm.free()
        obj = bpy.data.objects.new(f'HW_armhole_plug_{lbl}', me)
        bpy.context.scene.collection.objects.link(obj)
        transfer_nearest_uv(jacket_obj, obj)
        act(obj); bpy.ops.object.shade_smooth()
        objs.append(obj)
    return objs


def make_jacket_seam_liner(jacket_obj):
    """Build a 4.5mm-recessed primary-fabric backing shell behind the hood hinge, upper back,
    and armhole creases so tiny air gaps between separated jacket islands never expose the black inner shirt or background."""
    jco = np.array([v.co for v in jacket_obj.data.vertices])
    # Grid strictly behind upper back + rear armhole crease + hood hinge (z >= 0.39 avoids waist/arm air gap!)
    zs = np.linspace(0.39, 0.566, 16)
    angs = np.linspace(-math.radians(82), math.radians(82), 24)
    bm = bmesh.new()
    grid = []
    for z in zs:
        band = jco[(np.abs(jco[:, 2] - z) < 0.020) & (jco[:, 1] > -0.06)]
        row = []
        for a in angs:
            # Ray outward from spine axis (0, 0.02, z) toward back (+Y) & sides (+-X)
            dx = math.sin(a)
            dy = math.cos(a)
            orig = Vector((0.0, 0.02, z))
            # Cast ray against Worker_fabric_primary from far outside inward to get exact outer jacket surface
            probe = orig + Vector((dx, dy, 0.0)) * 0.45
            ok, hit, hn, _ = jacket_obj.ray_cast(probe, Vector((-dx, -dy, 0.0)))
            # From the spine outward the first hit is the shell's INNER wall:
            # recessed from the outer hit alone, the liner poked through where
            # the scan dents inward (primary blobs over the navy back insert)
            ok_in, hit_in, _, _ = jacket_obj.ray_cast(orig, Vector((dx, dy, 0.0)))
            # 10mm behind the inner wall: the grid is coarse (24 x 16) and its
            # flat quads cut the chord through concave dents of the scan; the
            # welded jacket has no seam gaps left that need it any closer
            if ok and abs(hit.z - z) < 0.03:
                pt = hit - Vector((dx, dy, 0.0)) * 0.0125
                if ok_in and abs(hit_in.z - z) < 0.03 and (hit_in - orig).length < (pt - orig).length + 0.010:
                    pt = hit_in - Vector((dx, dy, 0.0)) * 0.010
            elif len(band):
                dots = band[:, 0] * dx + (band[:, 1] - 0.02) * dy
                r_est = max(0.08, float(np.percentile(dots, 70)) - 0.005) if len(dots) else 0.14
                pt = Vector((dx * r_est, 0.02 + dy * r_est, z))
            else:
                pt = Vector((dx * 0.14, 0.02 + dy * 0.14, z))
            row.append(bm.verts.new(pt))
        grid.append(row)
    for iz in range(len(zs) - 1):
        for ia in range(len(angs) - 1):
            bm.faces.new((grid[iz][ia], grid[iz][ia + 1], grid[iz + 1][ia + 1], grid[iz + 1][ia]))
    # Top shoulder cap ridge strips (left & right from z=0.555 -> 0.578 over shoulder top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('HW_jacket_seam_liner')
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new('HW_jacket_seam_liner', me)
    bpy.context.scene.collection.objects.link(obj)
    set_uv_box(obj, 'primary')
    act(obj); bpy.ops.object.shade_smooth()
    return obj


def make_waist_and_boot_seals(trousers, boots_obj, upper_obj):
    """Build watertight dark interior seals for waist/midlayer overlap and boot ankle/sole cores."""
    objs = []
    # 1. Tight inner midlayer waist seal: strictly z=[-0.075, +0.060] (stays well ABOVE groin & buttock cleft!)
    tco = np.array([v.co for v in trousers.data.vertices])
    band_w = tco[(tco[:, 2] >= -0.085) & (tco[:, 2] <= -0.035)]
    cx_w = float(band_w[:, 0].mean()) if len(band_w) else 0.0
    cy_w = float(band_w[:, 1].mean()) if len(band_w) else 0.0
    na = 40
    zs = [-0.075, -0.045, -0.015, 0.020, 0.055]
    shrinks = [0.72, 0.78, 0.83, 0.84, 0.82]
    bm = bmesh.new()
    rings = []
    for z, shrink in zip(zs, shrinks):
        sub = tco[np.abs(tco[:, 2] - z) < 0.020] if z < -0.02 else band_w
        if len(sub) < 20:
            sub = band_w
        ring = []
        for ia in range(na):
            ang = 2 * math.pi * ia / na
            dx, dy = math.cos(ang), math.sin(ang)
            dots = (sub[:, 0] - cx_w) * dx + (sub[:, 1] - cy_w) * dy
            perp = np.abs(-(sub[:, 0] - cx_w) * dy + (sub[:, 1] - cy_w) * dx)
            near = (dots > 0) & (perp < 0.025)
            r = float(np.percentile(dots[near], 80)) * shrink if near.any() else 0.11
            ring.append(bm.verts.new((cx_w + dx * r, cy_w + dy * r, z)))
        rings.append(ring)
    for iz in range(len(rings) - 1):
        for ia in range(na):
            bm.faces.new((rings[iz][ia], rings[iz][(ia + 1) % na], rings[iz + 1][(ia + 1) % na], rings[iz + 1][ia]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('HW_waist_seal')
    bm.to_mesh(me); bm.free()
    wobj = bpy.data.objects.new('HW_waist_seal', me)
    bpy.context.scene.collection.objects.link(wobj)
    # secondary, not fixed black: from behind it shows between the jacket hem
    # and the trousers as the BEAQON elastic waistband (navy in beaqon-back)
    set_uv_box(wobj, 'secondary')
    act(wobj); bpy.ops.object.shade_smooth()
    objs.append(wobj)

    # 2. Boot interior cores: strictly inset 6mm inside median boot wall (ZERO clipping through laces or trouser hems!)
    if boots_obj:
        bco = np.array([v.co for v in boots_obj.data.vertices])
        for sgn, lbl in ((-1, 'R'), (1, 'L')):
            bm_b = bmesh.new()
            sub_foot = bco[sgn * bco[:, 0] > 0.03]
            z_slices = [-0.946, -0.928, -0.905, -0.882, -0.858, -0.842, -0.834, -0.818]
            b_rings = []
            na_b = 32
            for iz, z in enumerate(z_slices):
                if z > -0.836:
                    # Center narrow ankle core on TROUSER leg cuff (not forward boot centroid!) so ZERO hem clipping!
                    tband = tco[(sgn * tco[:, 0] > 0.03) & (np.abs(tco[:, 2] - (-0.835)) < 0.015)]
                    cx = float(tband[:, 0].mean())
                    cy = float(tband[:, 1].mean()) + 0.008  # shift backward clear of front hem crease
                    ring = [
                        bm_b.verts.new((cx + math.cos(2 * math.pi * ia / na_b) * 0.027, cy + math.sin(2 * math.pi * ia / na_b) * 0.027, z))
                        for ia in range(na_b)
                    ]
                    b_rings.append(ring)
                    continue
                band = sub_foot[np.abs(sub_foot[:, 2] - z) < 0.012]
                if len(band) < 12:
                    band = sub_foot[sub_foot[:, 2] > -0.88]
                cx = float(band[:, 0].mean())
                cy = float(band[:, 1].mean())
                ring = []
                for ia in range(na_b):
                    ang = 2 * math.pi * ia / na_b
                    dx, dy = math.cos(ang), math.sin(ang)
                    dots = (band[:, 0] - cx) * dx + (band[:, 1] - cy) * dy
                    perp = np.abs(-(band[:, 0] - cx) * dy + (band[:, 1] - cy) * dx)
                    near = (dots > 0) & (perp < 0.015)
                    # Keep outer/back boot ankle lined cleanly up to z=-0.842 while staying well behind front laces
                    pct = 62 if (z > -0.895 and abs(dx) > 0.4 and dy > -0.2) else 52
                    r = max(0.018, float(np.percentile(dots[near], pct)) - 0.0045) if near.any() else 0.035
                    if z > -0.895 and dy < -0.1:
                        r = min(r, 0.034)  # stay safely behind front boot laces & trouser crease
                    ring.append(bm_b.verts.new((cx + dx * r, cy + dy * r, z)))
                b_rings.append(ring)
            for iz in range(len(b_rings) - 1):
                for ia in range(na_b):
                    bm_b.faces.new((b_rings[iz][ia], b_rings[iz][(ia + 1) % na_b], b_rings[iz + 1][(ia + 1) % na_b], b_rings[iz + 1][ia]))
            bot_c = bm_b.verts.new((sum(v.co.x for v in b_rings[0]) / na_b, sum(v.co.y for v in b_rings[0]) / na_b, z_slices[0]))
            top_c = bm_b.verts.new((sum(v.co.x for v in b_rings[-1]) / na_b, sum(v.co.y for v in b_rings[-1]) / na_b, z_slices[-1]))
            for ia in range(na_b):
                bm_b.faces.new((b_rings[0][(ia + 1) % na_b], b_rings[0][ia], bot_c))
                bm_b.faces.new((b_rings[-1][ia], b_rings[-1][(ia + 1) % na_b], top_c))
            bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
            me_b = bpy.data.meshes.new(f'HW_boot_core_{lbl}')
            bm_b.to_mesh(me_b); bm_b.free()
            bo = bpy.data.objects.new(f'HW_boot_core_{lbl}', me_b)
            bpy.context.scene.collection.objects.link(bo)
            set_uv_box(bo, 'black_hw')
            act(bo); bpy.ops.object.shade_smooth()
            objs.append(bo)
    return objs


def main():
    # Clean previous HW_ objects
    for o in list(bpy.data.objects):
        if o.name.startswith('HW_'):
            bpy.data.objects.remove(o, do_unlink=True)

    jacket = bpy.data.objects['Worker_fabric_primary']
    trousers = bpy.data.objects['Worker_trousers']
    hands = bpy.data.objects['Worker_neutral_hands']

    # Tuck fake ~4cm rear-waist scan shelf (z > -0.120, y > 0.108) AND tuck top trousers waist (z > -0.088)
    # slightly inward so trousers sit cleanly inside jacket hem with zero back waistband z-fighting
    for v in trousers.data.vertices:
        if v.co.z > -0.120 and v.co.y > 0.108:
            t_z = min(1.0, max(0.0, (v.co.z - (-0.120)) / 0.045))
            cap_y = 0.112 - 0.008 * t_z
            if v.co.y > cap_y:
                v.co.y = cap_y
        if v.co.z > -0.088:
            t_in = min(1.0, (v.co.z - (-0.088)) / 0.045)
            s = 1.0 - 0.065 * t_in
            v.co.x *= s
            v.co.y *= s
    trousers.data.update()

    hw_j = []
    hw_t = []
    hw_t.extend(make_waist_and_boot_seals(trousers, bpy.data.objects.get('Worker_boots'), bpy.data.objects.get('Worker_neutral_upper')))

    # --- JACKET HARDWARE -----------------------------------------------------
    # 0. Recessed seam liners behind hood hinge, upper back, and BOTH armpits/armholes (with UV transfer!)
    hw_j.append(make_jacket_seam_liner(jacket))
    hw_j.extend(make_armhole_plugs(jacket))
    # 1. Protruding navy ribbed storm cuffs + outer Velcro cuff tabs
    hw_j.extend(make_storm_cuffs(hands, jacket))
    for sgn, x_probe, lbl in ((-1, -0.35, 'R'), (1, 0.35, 'L')):
        loc, rot = ray_frame(jacket, (x_probe, -0.032, -0.042), (-sgn, 0, 0))
        if loc:
            hw_j.append(make_conformed_patch(f'HW_velcro_{lbl}', jacket, loc, rot, 0.048, 0.018, 0.0020, offset=0.0004, swatch='primary'))

    # 2. QRUX Chest pocket D-ring (at bottom corner right on upper chest band edge) + cyan Q puller (on inner pocket seam u=0.907)
    loc, rot = ray_frame(jacket, (-0.115, -0.5, 0.312), (0, 1, 0))
    if loc:
        hw_j.extend(make_d_ring('HW_jacket_dring', loc, rot, scale=1.0))
    loc, rot = ray_frame(jacket, (-0.095, -0.5, 0.425), (0, 1, 0))
    if loc:
        hw_j.extend(make_q_puller('HW_jacket_chest_zip', loc, rot, tilt_z=6))

    # 3. QRUX Lower-left slash pocket cyan Q puller
    loc, rot = ray_frame(jacket, (0.145, -0.5, 0.085), (0, 1, 0))
    if loc:
        hw_j.extend(make_q_puller('HW_jacket_lower_zip', loc, rot, tilt_z=-8))

    # 4. QRUX Collar black snap button (visible folded right storm-collar edge)
    loc, rot = ray_frame(jacket, (-0.088, -0.5, 0.520), (0, 1, 0))
    if loc:
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.0055, radius2=0.005, depth=0.0025)
        me = bpy.data.meshes.new('HW_collar_snap')
        bm.to_mesh(me); bm.free()
        snap = bpy.data.objects.new('HW_collar_snap', me)
        bpy.context.scene.collection.objects.link(snap)
        set_uv_box(snap, 'black_hw')
        snap.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation((0, 0, 0.0015))
        act(snap); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        hw_j.append(snap)

    # 5. Hood bungee cord locks (left & right outer collar/hood rim)
    for sgn, x_p, lbl in ((-1, -0.108, 'R'), (1, 0.105, 'L')):
        loc, rot = ray_frame(jacket, (x_p, -0.5, 0.562), (0, 1, 0))
        if loc:
            lock = make_box_mesh(f'HW_cordlock_{lbl}', 0.008, 0.011, 0.006, bevel=0.0012, swatch='black_hw')
            lock.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation((0, 0, 0.003))
            act(lock); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            hw_j.append(lock)

    # --- TROUSERS HARDWARE ---------------------------------------------------
    # 1. Belt loops (2 front at hips, 2 side, 4 back neatly below jacket hem)
    loop_specs = [
        ('front_R', (-0.112, -0.5, -0.044), (0, 1, 0)),
        ('front_L', (0.112, -0.5, -0.044), (0, 1, 0)),
        ('side_R', (-0.5, -0.02, -0.088), (1, 0, 0)),
        ('side_L', (0.5, -0.02, -0.088), (-1, 0, 0)),
        ('back_cR', (-0.040, 0.5, -0.078), (0, -1, 0)),
        ('back_cL', (0.040, 0.5, -0.078), (0, -1, 0)),
        ('back_oR', (-0.125, 0.5, -0.078), (0, -1, 0)),
        ('back_oL', (0.125, 0.5, -0.078), (0, -1, 0)),
    ]
    for lname, orig, d in loop_specs:
        loc, rot = ray_frame(trousers, orig, d)
        if loc:
            hw_t.append(make_conformed_patch(f'HW_beltloop_{lname}', trousers, loc, rot, 0.013, 0.036, 0.0025, nx=3, ny=5, offset=0.0006, swatch='secondary'))

    # 2. Trousers front-right D-ring cleanly below front-right belt loop
    loc, rot = ray_frame(trousers, (-0.112, -0.5, -0.062), (0, 1, 0))
    if loc:
        hw_t.extend(make_d_ring('HW_trousers_dring', loc, rot, scale=0.95))

    # 3. Back pocket flaps are rendered crisp & solid in 3D blueprint (zero buttock-intersection or waist spikes!)

    # 4. Left thigh (+X) cargo pocket + 15-deg slanted flap + flush diagonal navy trim + zip bar-tack + cyan Q puller + crisp SYNQ/Q badges
    loc, rot = ray_frame(trousers, (0.5, -0.005, -0.258), (-1, 0, 0))
    if loc:
        hw_t.append(make_conformed_patch('HW_cargo_body', trousers, loc, rot, 0.114, 0.114, 0.0026, nx=10, ny=10, offset=0.0010, swatch='primary'))
        loc_f, rot_f = ray_frame(trousers, (0.5, -0.005, -0.194), (-1, 0, 0))
        if loc_f:
            # tilt_deg = +15 slopes front(-Y, fx<0) downward and back(+Y, fx>0) upward
            hw_t.append(make_conformed_patch('HW_cargo_flap', trousers, loc_f, rot_f, 0.118, 0.036, 0.0022, nx=10, ny=5, offset=0.0040, swatch='primary', tilt_deg=15.0))
            rad = math.radians(15.0)
            r_f = Vector((rot_f[0][0], rot_f[1][0], rot_f[2][0]))
            u_f = Vector((rot_f[0][1], rot_f[1][1], rot_f[2][1]))
            # Place narrow 1.3cm navy trim flush along the bottom slanted edge of HW_cargo_flap
            trim_center = loc_f - r_f * (-0.012 * math.sin(rad)) + u_f * (-0.012 * math.cos(rad))
            loc_t, rot_t = ray_frame(trousers, trim_center + Vector((0.4, 0, 0)), (-1, 0, 0))
            if loc_t:
                hw_t.append(make_conformed_patch('HW_cargo_flap_trim', trousers, loc_t, rot_t, 0.118, 0.014, 0.0026, nx=10, ny=3, offset=0.0046, swatch='secondary', tilt_deg=15.0))
        loc_zb, rot_zb = ray_frame(trousers, (0.5, -0.046, -0.220), (-1, 0, 0))
        if loc_zb:
            hw_t.append(make_conformed_patch('HW_cargo_zip_bartack', trousers, loc_zb, rot_zb, 0.014, 0.009, 0.0024, nx=3, ny=2, offset=0.0042, swatch='secondary'))
        loc_z, rot_z = ray_frame(trousers, (0.5, -0.046, -0.236), (-1, 0, 0))
        if loc_z:
            n_z = Vector((rot_z[0][2], rot_z[1][2], rot_z[2][2]))
            hw_t.extend(make_q_puller('HW_cargo_zip', loc_z + n_z * 0.0042, rot_z, tilt_z=0))
        # Crisp SYNQ woven patch on lower-front corner of cargo pocket & cyan Q tag above rear flap
        loc_s, rot_s = ray_frame(trousers, (0.5, -0.036, -0.295), (-1, 0, 0))
        if loc_s:
            lbl_m = make_box_mesh('HW_cargo_synq', 0.028, 0.012, 0.0018, bevel=0.0003, swatch='synq_lbl')
            set_uv_box(lbl_m, 'synq_lbl', keep_aspect=True)
            n_s = Vector((rot_s[0][2], rot_s[1][2], rot_s[2][2]))
            lbl_m.matrix_world = Matrix.Translation(loc_s + n_s * 0.0048) @ rot_s
            act(lbl_m); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            hw_t.append(lbl_m)
        loc_q, rot_q = ray_frame(trousers, (0.5, 0.032, -0.162), (-1, 0, 0))
        if loc_q:
            q_m = make_box_mesh('HW_cargo_qtag', 0.012, 0.012, 0.0018, bevel=0.0003, swatch='q_tag')
            set_uv_box(q_m, 'q_tag', keep_aspect=True)
            n_q = Vector((rot_q[0][2], rot_q[1][2], rot_q[2][2]))
            q_m.matrix_world = Matrix.Translation(loc_q + n_q * 0.0024) @ rot_q
            act(q_m); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            hw_t.append(q_m)

    # 5. Right thigh (-X) diagonal-top ruler pocket + bottom navy band sitting FLUSH on knee panel (z=-0.355) + tool loop
    loc_r, rot_r = ray_frame(trousers, (-0.5, 0.004, -0.292), (1, 0, 0))
    if loc_r:
        # Slanted top: front (-Y -> r_vec < 0 for +X normal!) is shorter (0.092), back (+Y -> r_vec > 0) is taller (0.128)
        hw_t.append(make_trapezoid_patch('HW_ruler_body', trousers, loc_r, rot_r, 0.098, 0.092, 0.128, 0.0024, nx=8, ny=8, offset=0.0008, swatch='primary'))
        # Flush bottom navy reinforcement band reaching down cleanly to KNEE_TOP_Z = -0.355 (center -0.336, h=0.042 -> [-0.357, -0.315])
        loc_rb, rot_rb = ray_frame(trousers, (-0.5, 0.004, -0.336), (1, 0, 0))
        if loc_rb:
            hw_t.append(make_conformed_patch('HW_ruler_navy_band', trousers, loc_rb, rot_rb, 0.100, 0.042, 0.0028, nx=8, ny=4, offset=0.0036, swatch='secondary'))
        # Horizontal navy bar-tacked tool loop just above diagonal ruler opening
        loc_rf, rot_rf = ray_frame(trousers, (-0.5, 0.004, -0.205), (1, 0, 0))
        if loc_rf:
            hw_t.append(make_conformed_patch('HW_ruler_loop', trousers, loc_rf, rot_rf, 0.064, 0.015, 0.0022, nx=7, ny=3, offset=0.0016, swatch='secondary'))
        # Vertical SYNQ woven tab cleanly protruding on rear upper edge of ruler pocket
        loc_rs, rot_rs = ray_frame(trousers, (-0.5, 0.051, -0.242), (1, 0, 0))
        if loc_rs:
            rs_m = make_box_mesh('HW_ruler_synq', 0.026, 0.011, 0.0018, bevel=0.0003, swatch='synq_lbl')
            set_uv_box(rs_m, 'synq_lbl', keep_aspect=True)
            n_rs = Vector((rot_rs[0][2], rot_rs[1][2], rot_rs[2][2]))
            rs_m.matrix_world = Matrix.Translation(loc_rs + n_rs * 0.0034) @ rot_rs @ Euler((0, 0, math.radians(90))).to_matrix().to_4x4()
            act(rs_m); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            hw_t.append(rs_m)

    # Join HW_jacket and HW_trousers into clean single helper objects
    if hw_j:
        act(*hw_j)
        bpy.ops.object.join()
        bpy.context.view_layer.objects.active.name = 'HW_jacket'
    if hw_t:
        act(*hw_t)
        bpy.ops.object.join()
        bpy.context.view_layer.objects.active.name = 'HW_trousers'

    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
    print(f'ADDED hardware: HW_jacket ({len(bpy.data.objects["HW_jacket"].data.polygons)} polys), HW_trousers ({len(bpy.data.objects["HW_trousers"].data.polygons)} polys)')


if __name__ == '__main__':
    main()
