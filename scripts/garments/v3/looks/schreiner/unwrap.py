"""Schreiner unwrap step (look override of scripts/garments/v3/unwrap_panel_shells.py).

Why an override: the shared step expects a hooded jacket with two sleeves
(torso / sleeve / hood split from the labels) plus a KASK look. Here the
garment is a sleeveless softshell vest (FHB JUSTUS) whose folded hood lies on
the back yoke, worn over a hoodie that is a separate neutral mesh. The shared
step would also delete the hands (it hides Worker_neutral below z 0.54) and
trim the wide boots (|x| > 0.214). This version:

  1. vest: one solid shell (solidify, voxel remesh, decimate, smooth); the hem
     is cut along the measured curved hem line (level front, dropped back)
     with a boolean cutter, so the hem edge is clean and the cut rim gets
     radial UVs (no white specks);
  2. every vest face is outer fabric or lining: inward faces AND faces covered
     by another layer of the vest (the yoke under the folded hood, the back
     under the hood's lower edge) go to the lining chart, so the cylindrical
     torso chart only holds the outermost surface and never overlaps itself;
  3. trousers: one solid shell, cuffs cut along the measured cuff line (front
     rests on the boot, back lower), two leg charts around the measured leg
     centre lines, waist / cuff interiors to the lining chart;
  4. writes the vest edge points (outer/lining border) for the blueprint
     (armhole binding is painted from them);
  5. bakes the scan photo and a clean AO onto PaintUV, as the shared step.

    blender -b --python scripts/garments/v3/looks/schreiner/unwrap.py -- schreiner
"""
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

argv = sys.argv[sys.argv.index('--') + 1:]
LOOK = argv[0] if argv else 'schreiner'
HERE = os.path.dirname(os.path.abspath(__file__))
V3 = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, V3)
sys.path.insert(0, HERE)
# helpers of the shared step (import only: its main() runs under __main__)
from unwrap_panel_shells import (act, world_co, face_centers_and_normals,  # noqa: E402
                                 clean_shell, smooth_region, smooth_face_labels)
from v3_common import ROOT  # noqa: E402
from schreiner_common import ATLAS_RECTS, CFG, vest_hem_z, cuff_z  # noqa: E402
from armhole_collar import (cut_armholes, push_vest_under_hood, push_hoodie_under_vest,  # noqa: E402
                            clean_hoodie_near_armholes, smooth_hood_rims)

SRC_GLB = os.path.join(ROOT, 'public', 'models', f'sobral-scan-{LOOK}.glb')
LAYOUT_JSON = os.path.join(ROOT, 'assets-src', f'{LOOK}-layout.json')
OUT_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
os.makedirs(OUT_DIR, exist_ok=True)

TEX = 4096
BAKE_RAY = 0.008
BAKE_MARGIN = 16


def loops_of(me):
    nf = len(me.polygons)
    fs = np.empty(nf, np.int32); me.polygons.foreach_get('loop_start', fs)
    ft = np.empty(nf, np.int32); me.polygons.foreach_get('loop_total', ft)
    lface = np.repeat(np.arange(nf), ft)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    return fs, ft, lface, lv


def cut_below(obj, centre, zfun, name, region=None):
    """Cut away everything below the curved line z = zfun(phi) (phi = angle
    around the vertical axis through centre, 0 = front -y) and close the cut
    between the shell's outer and inner wall with a rim.

    The shell is first sheared vertically by -zfun(phi) so the curved line
    becomes the plane z = 0, cut there with bisect_plane, the two cut loops of
    each opening are bridged, and the shear is undone (x, y and so phi never
    change, so the inverse is exact). region(co) limits the cut to some
    vertices (one trouser leg)."""
    me = obj.data
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    sel = np.ones(len(co), bool) if region is None else region(co)
    phi = np.degrees(np.arctan2(co[:, 0] - centre[0], -(co[:, 1] - centre[1])))
    shift = np.where(sel, np.array([zfun(q) for q in phi]), 0.0)
    co[:, 2] -= shift
    me.vertices.foreach_set('co', co.ravel()); me.update()
    bm = bmesh.new(); bm.from_mesh(me)
    faces = [f for f in bm.faces if f.calc_center_median().z < 0.03 and all(sel[v.index] for v in f.verts)]
    geom = list({v for f in faces for v in f.verts}) + list({e for f in faces for e in f.edges}) + faces
    res = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-7, plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_inner=True)
    cut_edges = [e for e in res['geom_cut'] if isinstance(e, bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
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
    cent = [sum((v.co for e in L for v in e.verts), Vector()) / (2 * len(L)) for L in loops]
    used, n_rim = set(), 0
    for i, L in enumerate(loops):
        if i in used or len(L) < 8:
            continue
        j = min((k for k in range(len(loops)) if k != i and k not in used and len(loops[k]) >= 8),
                key=lambda k: (cent[k] - cent[i]).length, default=None)
        if j is None:
            continue
        used.update((i, j))
        try:
            n_rim += len(bmesh.ops.bridge_loops(bm, edges=list(L | loops[j]))['faces'])
        except Exception as ex:
            print('  CUT bridge skipped:', ex)
    # drop loose bits left under the cut
    bm.to_mesh(me); bm.free()
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    sel = np.ones(len(co), bool) if region is None else region(co)
    phi = np.degrees(np.arctan2(co[:, 0] - centre[0], -(co[:, 1] - centre[1])))
    co[:, 2] += np.where(sel, np.array([zfun(q) for q in phi]), 0.0)
    me.vertices.foreach_set('co', co.ravel()); me.update()
    print(f'  CUT {name}: {len(loops)} loops, {n_rim} rim faces')


def covered_faces(obj, fc, fn, outer, max_d):
    """Outer-candidate faces with another layer of the same shell right in
    front of them (ray along the normal hits a back-facing wall)."""
    bvh = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
    cov = np.zeros(len(fc), bool)
    for i in np.flatnonzero(outer):
        n = Vector(fn[i])
        hit, hn, _, dist = bvh.ray_cast(Vector(fc[i]) + n * 0.0012, n, max_d)
        if hit is not None and hn.dot(n) < -0.3:
            cov[i] = True
    return cov


def cyl_uv(p, centre, rect, hrange, seam_deg=0.0):
    """Angle / height chart; the chart seam at angle seam_deg (0 = front -y,
    +90 = +x)."""
    rad = p[:, :2] - centre
    phi = np.arctan2(rad[:, 0], -rad[:, 1])            # 0 front, +pi/2 = +x
    a = (phi - math.radians(seam_deg)) % (2 * math.pi)  # [0, 2pi): 0 at the seam
    u0, v0, u1, v1 = rect
    u = u0 + a / (2 * math.pi) * (u1 - u0)
    v = v0 + (p[:, 2] - hrange[0]) / (hrange[1] - hrange[0]) * (v1 - v0)
    return u, v, a


def keep_faces_continuous(u, lface, fs, span):
    """Faces straddling the chart seam: move their loops to one side."""
    u0 = u[fs[lface]]
    return u0 + (u - u0 + span / 2) % span - span / 2


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)
    layout = json.load(open(LAYOUT_JSON))
    yc = layout['torso_centre_y']

    # ------------------------------------------------------------------ vest
    v_src = bpy.data.objects['Worker_fabric_primary']
    v_copy = v_src.copy(); v_copy.data = v_src.data.copy(); v_copy.data.materials.clear()
    bpy.context.scene.collection.objects.link(v_copy)
    vest = clean_shell(v_copy, 'shell_vest', CFG['jacket_target_tris'])
    act(vest); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cut_below(vest, (0.0, yc), vest_hem_z, 'vest_hem')
    for sr in CFG.get('smooth_regions', []):
        print('  SMOOTHED', sr, smooth_region(vest, tuple(sr['centre']), sr['radius']))
    # clean armhole edges (smooth cut + rim) and no vest/hoodie z-fighting at
    # the collar and around the armholes (see armhole_collar.py)
    hoodie = bpy.data.objects['Worker_neutral_upper']
    arm = cut_armholes(vest, yc)
    np.savez_compressed(os.path.join(OUT_DIR, 'armhole_cut.npz'), edge_pts=np.array(arm['edge_pts'], np.float32),
                        R_pos=np.array(arm['R_pos']), R_neg=np.array(arm['R_neg']))
    clean_hoodie_near_armholes(hoodie, arm['edge_pts'])
    if CFG.get('collar_mode', 'hood_over') == 'hood_over':
        smooth_hood_rims(hoodie, yc)
        push_vest_under_hood(vest, hoodie, yc)
    else:
        push_hoodie_under_vest(hoodie, vest, yc, collar=True, max_out=0.008)
    push_hoodie_under_vest(hoodie, vest, yc)
    me = vest.data
    co, fc, fn = face_centers_and_normals(vest)
    fs, ft, lface, lv = loops_of(me)
    nf = len(fc)
    rad = fc[:, :2] - np.array([0.0, yc])
    r_f = np.linalg.norm(rad, axis=1)
    radn = rad / np.maximum(r_f, 1e-9)[:, None]
    outdot = (fn[:, :2] * radn).sum(1)
    phi_f = np.degrees(np.arctan2(rad[:, 0], -rad[:, 1]))
    hem_f = np.array([vest_hem_z(p) for p in phi_f])
    rim = (fn[:, 2] < -0.7) & (fc[:, 2] < hem_f + 0.006)          # boolean cut caps
    inward = (outdot < -0.35) & ~rim
    cov = covered_faces(vest, fc, fn, ~inward & ~rim, CFG['covered_dist'])
    lining = smooth_face_labels(vest, (inward | cov).astype(np.int64), 2, 3) == 1
    lining &= ~rim
    # armpits: the scan folds under the armhole, so radial "inward" there is
    # often the visible outside (black scallops on the side panel). There the
    # wall facing like the scan surface (nearest raw face normal) is outside.
    ar = CFG['armpit_region']
    reg = (fc[:, 2] < ar['z_max']) & (np.abs(phi_f) > ar['abs_phi'][0]) & (np.abs(phi_f) < ar['abs_phi'][1]) & ~rim
    if reg.any():
        _, r_fc, r_fn = face_centers_and_normals(v_src)
        kd = KDTree(len(r_fc))
        for i_, c_ in enumerate(r_fc):
            kd.insert(c_.tolist(), i_)
        kd.balance()
        ri = np.array([kd.find(c_.tolist())[1] for c_ in fc[reg]])
        before = int(lining[reg].sum())
        lining[np.flatnonzero(reg)] = (fn[reg] * r_fn[ri]).sum(1) < 0.0
        print(f'  ARMPIT faces {int(reg.sum())}: lining {before} -> {int(lining[reg].sum())}')
    print(f'  VEST faces {nf}: lining {int(lining.sum())} (inward {int(inward.sum())}, covered {int(cov.sum())}), rim {int(rim.sum())}')

    p = co[lv]
    hmin, hmax = float(co[:, 2].min()), float(co[:, 2].max())
    u, v, a = cyl_uv(p, np.array([0.0, yc]), ATLAS_RECTS['torso'], (hmin, hmax))
    tu0, tv0, tu1, tv1 = ATLAS_RECTS['torso']
    u = keep_faces_continuous(u, lface, fs, tu1 - tu0)
    # hem rim: spread radially over the bottom 3.6 mm (inner -> outer wall)
    l_rim = rim[lface]
    if l_rim.any():
        r_loop = np.linalg.norm(p[:, :2] - np.array([0.0, yc]), axis=1)
        r_lo = np.full(nf, np.inf); r_hi = np.full(nf, -np.inf)
        np.minimum.at(r_lo, lface, r_loop); np.maximum.at(r_hi, lface, r_loop)
        t_r = (r_loop - r_lo[lface]) / np.maximum(r_hi[lface] - r_lo[lface], 1e-6)
        phi_l = np.degrees(np.arctan2(p[:, 0], -(p[:, 1] - yc)))
        hz = np.array([vest_hem_z(q) for q in phi_l[l_rim]])
        v[l_rim] = tv0 + (hz + 0.0008 + 0.0028 * t_r[l_rim] - hmin) / (hmax - hmin) * (tv1 - tv0)
    l_lin = lining[lface]
    lu0, lv0, lu1, lv1 = ATLAS_RECTS['lining']
    lv_top = lv0 + 0.62 * (lv1 - lv0)                  # vest lining: upper part of the chart
    u[l_lin] = lu0 + (a[l_lin] / (2 * math.pi)) * (lu1 - lu0)
    v[l_lin] = lv_top + np.clip((p[l_lin, 2] - hmin) / (hmax - hmin), 0, 1) * (lv1 - lv_top)
    # faces across the lining chart seam would otherwise stretch over the whole
    # chart width and overwrite the atlas rows they cross
    u[l_lin] = keep_faces_continuous(u, lface, fs, lu1 - lu0)[l_lin]
    uvl = me.uv_layers.new(name='PaintUV'); me.uv_layers.active = uvl; uvl.active_render = True
    uvl.data.foreach_set('uv', np.stack([u, v], 1).astype(np.float32).ravel())

    # vest edge points (outer / lining border): armholes, collar, hood edge, front
    edge_v = set()
    lab_e = {}
    for poly, is_l in zip(me.polygons, lining | rim):
        for ek in poly.edge_keys:
            lab_e.setdefault(ek, set()).add(bool(is_l))
    for ek, s in lab_e.items():
        if len(s) == 2:
            edge_v.update(ek)
    ev = np.array(sorted(edge_v), np.int64)
    # long border chains only (armholes, collar, front, hood): the short loops
    # around small poke-through / lining islands are not garment edges
    par = {i_: i_ for i_ in edge_v}

    def root(i_):
        while par[i_] != i_:
            par[i_] = par[par[i_]]
            i_ = par[i_]
        return i_
    for ek, s in lab_e.items():
        if len(s) == 2:
            ra, rb = root(ek[0]), root(ek[1])
            if ra != rb:
                par[ra] = rb
    comp = np.array([root(i_) for i_ in ev], np.int64)
    _, inv, cnt = np.unique(comp, return_inverse=True, return_counts=True)
    ev_long = ev[cnt[inv] >= 120]
    np.savez_compressed(os.path.join(OUT_DIR, 'vest_edges.npz'), pts=co[ev].astype(np.float32),
                        pts_long=co[ev_long].astype(np.float32))
    print(f'  VEST edge points: {len(ev)} ({len(ev_long)} on long border chains)')
    vest.data.materials.clear()
    vest.data.materials.append(bpy.data.materials.new('vest_slot'))

    # -------------------------------------------------------------- trousers
    t_src = bpy.data.objects['Worker_trousers']
    t_copy = t_src.copy(); t_copy.data = t_src.data.copy(); t_copy.data.materials.clear()
    bpy.context.scene.collection.objects.link(t_copy)
    trousers = clean_shell(t_copy, 'shell_trousers', 100000)
    act(trousers); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    legs = {}
    for name in ('leg_negX', 'leg_posX'):
        L = layout[name]
        zs, cx, cy = np.array(L['centre_z']), np.array(L['centre_x']), np.array(L['centre_y'])
        legs[name] = (zs, cx, cy)
        low = zs < -0.75
        c_low = (float(cx[low].mean()), float(cy[low].mean()))
        sgn = -1 if name == 'leg_negX' else 1
        # this leg only: phi measured around its own lower centre line
        cut_below(trousers, c_low, cuff_z, f'cuff_{name}', region=lambda c, s=sgn: s * c[:, 0] > 0)
    me = trousers.data
    co, fc, fn = face_centers_and_normals(trousers)
    fs, ft, lface, lv = loops_of(me)
    nf = len(fc)
    is_neg = fc[:, 0] < 0
    p = co[lv]
    hmin_t, hmax_t = float(co[:, 2].min()), float(co[:, 2].max())
    uv = np.zeros((len(lv), 2), np.float32)
    lining_t = np.zeros(nf, bool)
    rim_t = np.zeros(nf, bool)
    for name, fmask in (('leg_negX', is_neg), ('leg_posX', ~is_neg)):
        zs, cx, cy = legs[name]
        cen_f = np.stack([np.interp(fc[:, 2], zs, cx), np.interp(fc[:, 2], zs, cy)], 1)
        rf = fc[:, :2] - cen_f
        rfn = rf / np.maximum(np.linalg.norm(rf, axis=1, keepdims=True), 1e-9)
        od = (fn[:, :2] * rfn).sum(1)
        phi = np.degrees(np.arctan2(rf[:, 0], -rf[:, 1]))
        cz = np.array([cuff_z(q) for q in phi])
        rim_m = fmask & (fn[:, 2] < -0.7) & (fc[:, 2] < cz + 0.006)
        lin_m = fmask & (od < -0.35) & ((fc[:, 2] > CFG['waist_lining_z']) | (fc[:, 2] < cz + 0.03)) & ~rim_m
        rim_t |= rim_m; lining_t |= lin_m
        lm = fmask[lface]
        cen = np.stack([np.interp(p[lm, 2], zs, cx), np.interp(p[lm, 2], zs, cy)], 1)
        # chart seam on the inner leg (toward the other leg)
        uu, vv, aa = cyl_uv(p[lm], cen, ATLAS_RECTS[name], (hmin_t, hmax_t), seam_deg=90.0 if name == 'leg_negX' else -90.0)
        r0, _, r1, _ = ATLAS_RECTS[name]
        full_u = np.zeros(len(lv)); full_u[lm] = uu
        full_u = keep_faces_continuous(full_u, lface, fs, r1 - r0)
        uv[lm, 0] = full_u[lm]; uv[lm, 1] = vv
        # cuff rim radial
        lr = rim_m[lface] & lm
        if lr.any():
            cl = np.stack([np.interp(p[lr, 2], zs, cx), np.interp(p[lr, 2], zs, cy)], 1)
            r_loop = np.linalg.norm(p[lr, :2] - cl, axis=1)
            fl = lface[lr]
            r_lo = np.full(nf, np.inf); r_hi = np.full(nf, -np.inf)
            np.minimum.at(r_lo, fl, r_loop); np.maximum.at(r_hi, fl, r_loop)
            t_r = (r_loop - r_lo[fl]) / np.maximum(r_hi[fl] - r_lo[fl], 1e-6)
            phl = np.degrees(np.arctan2(p[lr, 0] - cl[:, 0], -(p[lr, 1] - cl[:, 1])))
            hz = np.array([cuff_z(q) for q in phl])
            _, rv0, _, rv1 = ATLAS_RECTS[name]
            uv[lr, 1] = rv0 + (hz + 0.0008 + 0.0028 * t_r - hmin_t) / (hmax_t - hmin_t) * (rv1 - rv0)
        ll = lin_m[lface]
        lu0, lv0, lu1, lv1 = ATLAS_RECTS['lining']
        lv_mid = lv0 + 0.58 * (lv1 - lv0)
        sub = ll & lm
        aa_full = np.zeros(len(lv)); aa_full[lm] = aa
        uv[sub, 0] = lu0 + aa_full[sub] / (2 * math.pi) * (lu1 - lu0)
        uv[sub, 1] = lv0 + np.clip((p[sub, 2] - hmin_t) / (hmax_t - hmin_t), 0, 1) * (lv_mid - lv0)
        uv[sub, 0] = keep_faces_continuous(uv[:, 0].copy(), lface, fs, lu1 - lu0)[sub]
    print(f'  TROUSERS faces {nf}: lining {int(lining_t.sum())}, cuff rim {int(rim_t.sum())}')
    uvl = me.uv_layers.new(name='PaintUV'); me.uv_layers.active = uvl; uvl.active_render = True
    uvl.data.foreach_set('uv', uv.ravel())
    trousers.data.materials.clear()
    trousers.data.materials.append(bpy.data.materials.new('trousers_slot'))

    # ------------------------------------------------- bake photo + AO (shared)
    def setup_src_emit(obj):
        nt = obj.data.materials[0].node_tree
        N, Lk = nt.nodes, nt.links
        out = next(n for n in N if n.type == 'OUTPUT_MATERIAL' and n.is_active_output)
        bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
        em = N.new('ShaderNodeEmission')
        inp = bsdf.inputs['Base Color']
        if inp.is_linked:
            Lk.new(inp.links[0].from_socket, em.inputs['Color'])
        else:
            em.inputs['Color'].default_value = inp.default_value
        Lk.new(em.outputs[0], out.inputs['Surface'])
        return bsdf, out

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 1
    sc.cycles.device = 'CPU'
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.cage_extrusion = BAKE_RAY / 2
    sc.render.bake.max_ray_distance = BAKE_RAY
    sc.render.bake.margin = BAKE_MARGIN
    sc.render.bake.target = 'IMAGE_TEXTURES'
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.hide_render = o not in (v_src, t_src, vest, trousers)
    restore = [setup_src_emit(v_src), setup_src_emit(t_src)]
    photo = bpy.data.images.new(f'{LOOK}-v3-scan-photo', TEX, TEX, alpha=False)
    for dst in (vest, trousers):
        m = dst.data.materials[0]; m.use_nodes = True
        tn = m.node_tree.nodes.new('ShaderNodeTexImage'); tn.name = 'BAKE_TARGET'; tn.image = photo
        m.node_tree.nodes.active = tn
    for src, dst in ((v_src, vest), (t_src, trousers)):
        sc.render.bake.use_clear = dst is vest
        act(src, dst)
        bpy.ops.object.bake(type='EMIT')
    photo.filepath_raw = os.path.join(OUT_DIR, f'{LOOK}-v3-scan-photo.png'); photo.file_format = 'PNG'; photo.save()
    print('BAKED photo')
    for (bsdf, out), src in zip(restore, (v_src, t_src)):
        src.data.materials[0].node_tree.links.new(bsdf.outputs[0], out.inputs['Surface'])

    ao = bpy.data.images.new(f'{LOOK}-v3-scan-ao', TEX, TEX, alpha=False)
    ao.colorspace_settings.name = 'Non-Color'
    sc.cycles.samples = 24
    sc.render.bake.use_selected_to_active = False
    sc.world = sc.world or bpy.data.worlds.new('AO_World')
    sc.world.light_settings.distance = 0.05
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.hide_render = o not in (vest, trousers)
    for dst in (vest, trousers):
        dst.data.materials[0].node_tree.nodes['BAKE_TARGET'].image = ao
    for dst in (vest, trousers):
        sc.render.bake.use_clear = dst is vest
        act(dst)
        bpy.ops.object.bake(type='AO')
    ao.filepath_raw = os.path.join(OUT_DIR, f'{LOOK}-v3-scan-ao.png'); ao.file_format = 'PNG'; ao.save()
    print('BAKED AO')

    json.dump({k: list(v) for k, v in ATLAS_RECTS.items()}, open(os.path.join(OUT_DIR, 'atlas_meta.json'), 'w'), indent=1)
    v_src.name = 'Worker_fabric_primary_scan'; v_src.hide_render = True; v_src.hide_set(True)
    t_src.name = 'Worker_trousers_scan'; t_src.hide_render = True; t_src.hide_set(True)
    vest.name = 'Worker_fabric_primary'
    trousers.name = 'Worker_trousers'
    for o in bpy.data.objects:
        if o.type == 'MESH' and not o.name.endswith('_scan'):
            o.hide_render = False; o.hide_set(False)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, f'{LOOK}-v3.blend'))
    print('SAVED', os.path.join(OUT_DIR, f'{LOOK}-v3.blend'))


if __name__ == '__main__':
    main()
