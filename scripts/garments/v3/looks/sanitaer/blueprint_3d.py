"""Sanitaer v3 blueprint: zones / detail / seam / pbr base maps painted in 3D
scan coordinates from the baked position atlas (atlas_3d.npz).

Products (sobral.ch, scripts/garments/refs/sanitaer.json):
  Jacket   Blaklader 4890 Leichte Funktionsjacke, 8699 Marineblau/Schwarz
  Trousers Blaklader 1751 Handwerker Arbeitshose, 8600 Marineblau
  (the scan wears the 4890 in Dunkel Marineblau / High-Vis Gelb: its yellow
  marks exactly the parts that are the secondary colour on every variant)

Zones (R primary, G tape, B secondary, A fixed detail):
  jacket   side panels from the armpit to the hem (wedge measured on the
           scan's yellow), front zip tapes + coil along the open front edge
           (geodesic distance from the edge), chest pocket zip, reflective
           piping on the back sleeve seams (traced from the scan photo),
           Blaklader flag labels (back yoke, left cuff), dark lining
  trousers knee pads and the back thigh / knee panel (wrapping round the
           inner leg) as analytic leg-cylinder panels measured on the scan's
           black, reflective strips at the back of the knees, dark lining

Every edge is a signed distance (metres) or a smoothed field with a +-2.2 mm
anti-aliased band, evaluated on surface-smoothed positions, so borders stay
smooth across scan folds. Also writes _marks.json (UV anchors for finish.py).

    blender -b --python scripts/garments/v3/looks/sanitaer/blueprint_3d.py -- sanitaer
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np

V3_SHARED = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, V3_SHARED)
from v3_common import ROOT  # noqa: E402

LOOK = (sys.argv[sys.argv.index('--') + 1:] or ['sanitaer'])[0] if '--' in sys.argv else 'sanitaer'
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
TEX = 4096
AA = 0.0022

ATLAS_RECTS = {
    'torso':    (0.03, 0.52, 0.47, 0.96),
    'sleeve_L': (0.53, 0.52, 0.73, 0.96),   # +X arm (wearer's left)
    'sleeve_R': (0.77, 0.52, 0.97, 0.96),   # -X arm (wearer's right)
    'hood':     (0.03, 0.28, 0.30, 0.47),
    'lining':   (0.32, 0.28, 0.47, 0.47),
    'leg_L':    (0.53, 0.03, 0.73, 0.47),   # +X leg
    'leg_R':    (0.77, 0.03, 0.97, 0.47),   # -X leg
}

# Colours of fixed (un-tinted) details
COL_LINING = (20, 22, 27)
COL_STITCH = (126, 130, 137)        # contrast topstitching (sobral.ch 4890 / 1751 close-ups)
# Trouser pocket trims: windows (atlas px at 4096) around the scan's black
# pocket openings (front hand pockets, back zip pockets)
POCKET_WINDOWS = {
    'leg_L': [(2170, 2170, 2395, 2245), (2405, 2305, 2675, 2450)],
    'leg_R': [(3730, 2175, 3985, 2250), (3495, 2305, 3760, 2470)],
}
COL_COIL = (150, 153, 158)
COL_ZIP = (176, 179, 184)          # front zip coil, silver grey (sobral.ch 4890)
COL_FLAG_Y = (244, 196, 0)
COL_FLAG_R = (214, 40, 30)
COL_FLAG_K = (25, 25, 25)

# Reflective piping on the back sleeve seams, traced on the scan photo
# (atlas px -> atlas_3d position), scan coordinates.
PIPING = {
    'sleeve_L': [(0.2065, 0.1366, 0.4678), (0.2362, 0.1222, 0.4292), (0.2700, 0.0972, 0.3740),
                 (0.2910, 0.0654, 0.3303), (0.3018, 0.0364, 0.2808), (0.3040, 0.0051, 0.2419),
                 (0.2976, -0.0094, 0.2201)],
    'sleeve_R': [(-0.2109, 0.1299, 0.4585), (-0.2362, 0.1167, 0.4253), (-0.2737, 0.0914, 0.3809),
                 (-0.2922, 0.0602, 0.3315), (-0.3040, 0.0337, 0.2871), (-0.2991, -0.0044, 0.2429),
                 (-0.2950, -0.0150, 0.2250)],
}
CHEST_ZIP = ((-0.1180, 0.350), (-0.1210, 0.483))     # (x, z) bottom, top; front, wearer's right chest
FLAG_BACK = (-0.145, 0.529)                          # (x, z) on the back yoke, wearer's right
YOKE_Z = 0.496                                       # back + front yoke seam height


def upsample_2x(arr):
    h, w, c = arr.shape
    h_out = np.empty((h, w * 2, c), dtype=np.float32)
    h_out[:, 0::2] = arr
    h_out[:, 1:-1:2] = 0.5 * (arr[:, :-1] + arr[:, 1:])
    h_out[:, -1] = arr[:, -1]
    out = np.empty((h * 2, w * 2, c), dtype=np.float32)
    out[0::2] = h_out
    out[1:-1:2] = 0.5 * (h_out[:-1] + h_out[1:])
    out[-1] = h_out[-1]
    return out


def rect_mask(key, valid, res=TEX):
    u0, v0, u1, v1 = ATLAS_RECTS[key]
    m = np.zeros((res, res), dtype=bool)
    pad = 24 * res // TEX
    x0 = max(0, int(round(u0 * res)) - pad); x1 = min(res, int(round(u1 * res)) + pad)
    y0 = max(0, int(round((1.0 - v1) * res)) - pad); y1 = min(res, int(round((1.0 - v0) * res)) + pad)
    m[y0:y1, x0:x1] = True
    return m & valid


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smooth_on_island(arr, mask, k, passes=3):
    """Normalised box blur (passes x (2k+1) texels ~ gaussian) of arr over
    the texels of mask only, inside the mask's bounding box."""
    out = arr.copy()
    rows = np.flatnonzero(mask.any(1)); cols = np.flatnonzero(mask.any(0))
    if not len(rows):
        return out
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    w = mask[r0:r1, c0:c1].astype(np.float64)
    num = np.where(w > 0, arr[r0:r1, c0:c1], 0.0).astype(np.float64)
    den = w

    def box(a, ax):
        c = np.cumsum(np.pad(a, [(k + 1, k) if i == ax else (0, 0) for i in range(2)]), axis=ax)
        return np.take(c, np.arange(2 * k + 1, c.shape[ax]), axis=ax) - np.take(c, np.arange(0, c.shape[ax] - 2 * k - 1), axis=ax)

    for _ in range(passes):
        for ax in (0, 1):
            num, den = box(num, ax), box(den, ax)
    sub = out[r0:r1, c0:c1]
    sub[w > 0] = (num / np.maximum(den, 1e-9))[w > 0].astype(arr.dtype)
    return out


def shift(a, dy, dx, fill):
    out = np.full_like(a, fill)
    H, W = a.shape[:2]
    ys, yd = (slice(0, H - dy), slice(dy, H)) if dy >= 0 else (slice(-dy, H), slice(0, H + dy))
    xs, xd = (slice(0, W - dx), slice(dx, W)) if dx >= 0 else (slice(-dx, W), slice(0, W + dx))
    out[yd, xd] = a[ys, xs]
    return out


def geodesic(seed, region, pos, iters):
    """Chamfer relaxation of surface distance (metres, 3D steps between
    neighbouring texels) from seed texels over region, inside its bbox."""
    rows = np.flatnonzero(region.any(1)); cols = np.flatnonzero(region.any(0))
    d_full = np.full(region.shape, np.inf, np.float32)
    if not len(rows):
        return d_full
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    reg = region[r0:r1, c0:c1]
    p = pos[r0:r1, c0:c1]
    d = np.where(seed[r0:r1, c0:c1] & reg, 0.0, np.inf).astype(np.float32)
    nbrs = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]
    steps = {}
    for dy, dx in nbrs:
        pn = np.stack([shift(p[..., i], dy, dx, np.nan) for i in range(3)], -1)
        st = np.linalg.norm(p - pn, axis=-1)
        rn = shift(reg, dy, dx, False)
        st = np.where(reg & rn & (st < 0.004), st, np.inf).astype(np.float32)
        steps[(dy, dx)] = st
    for _ in range(iters):
        best = d
        for (dy, dx), st in steps.items():
            best = np.minimum(best, shift(d, dy, dx, np.inf) + st)
        d = np.where(reg, best, np.inf)
    d_full[r0:r1, c0:c1] = d
    return d_full


def aa_weight(dist):
    """Signed distance (m, >0 inside) -> anti-aliased coverage."""
    return np.clip((dist + AA) / (2.0 * AA), 0.0, 1.0)


def field_weight(f, px_aa=4.0):
    """Smoothed 0..1 field -> anti-aliased coverage of its 0.5 contour,
    px_aa texels wide whatever the field's slope."""
    gy, gx = np.gradient(f)
    g = np.maximum(np.hypot(gx, gy), 1e-4)
    return np.clip(0.5 + (f - 0.5) / (g * px_aa), 0.0, 1.0)


def load_image(path):
    im = bpy.data.images.load(path, check_existing=False)
    W, H = im.size
    a = np.empty(W * H * 4, np.float32); im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(H, W, 4)[::-1]


def save_png(path, arr, is_rgb=False):
    h, w = arr.shape[:2]
    buf = np.empty((h, w, 4), dtype=np.float32)
    if is_rgb:
        buf[..., :3] = arr[::-1] / 255.0
        buf[..., 3] = 1.0
    else:
        buf[:] = arr[::-1] / 255.0
    img = bpy.data.images.new('_tmp_out', width=w, height=h, alpha=not is_rgb)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(buf.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    bpy.context.scene.render.image_settings.color_mode = 'RGB' if is_rgb else 'RGBA'
    bpy.context.scene.render.image_settings.color_depth = '8'
    img.save()
    bpy.data.images.remove(img)


def seg_dist(px, pz, a, b):
    """Distance in the (x, z) plane from points to segment a-b."""
    ax, az = a; bx, bz = b
    vx, vz = bx - ax, bz - az
    t = np.clip(((px - ax) * vx + (pz - az) * vz) / (vx * vx + vz * vz), 0.0, 1.0)
    return np.hypot(px - (ax + t * vx), pz - (az + t * vz)), t


def polyline_dist(p, pts):
    """3D distance from points p (N,3) to a polyline; also arc length (m)."""
    pts = np.asarray(pts, np.float32)
    best = np.full(len(p), np.inf, np.float32)
    s_best = np.zeros(len(p), np.float32)
    s0 = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        v = b - a; L2 = float(v @ v)
        t = np.clip(((p - a) @ v) / L2, 0.0, 1.0)
        d = np.linalg.norm(p - (a + t[:, None] * v), axis=1)
        better = d < best
        best[better] = d[better]
        s_best[better] = s0 + t[better] * math.sqrt(L2)
        s0 += math.sqrt(L2)
    return best, s_best


def main():
    t0 = time.time()
    d = np.load(os.path.join(V3_DIR, 'atlas_3d.npz'))
    pos2 = d['pos'].astype(np.float32)
    valid2 = d['valid'] > 0
    pos = upsample_2x(pos2)
    nrm = upsample_2x(d['nrm'].astype(np.float32))
    nrm /= np.maximum(np.linalg.norm(nrm, axis=2, keepdims=True), 1e-6)
    valid = pos[..., 2] > -1.1
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]

    m_torso = rect_mask('torso', valid)
    m_sl = rect_mask('sleeve_L', valid)
    m_sr = rect_mask('sleeve_R', valid)
    m_hood = rect_mask('hood', valid)
    m_lin = rect_mask('lining', valid)
    m_legl = rect_mask('leg_L', valid)
    m_legr = rect_mask('leg_R', valid)

    pri = np.full((TEX, TEX), 255.0, np.float32)
    tape = np.zeros((TEX, TEX), np.float32)
    sec = np.zeros((TEX, TEX), np.float32)
    fix = np.zeros((TEX, TEX), np.float32)
    det = np.zeros((TEX, TEX, 3), np.float32)
    det_a = np.zeros((TEX, TEX), np.float32)
    seam = np.full((TEX, TEX), 255.0, np.float32)
    marks = {}

    def paint_sec(mask, w):
        """Coverage w (0..1) of secondary over the texels of mask."""
        w = np.where(mask, w, 0.0)
        hit = w > 0
        s = np.maximum(sec[hit], 255.0 * w[hit])
        sec[hit] = s
        pri[hit] = np.minimum(pri[hit], 255.0 - s)
        tape[hit] = np.minimum(tape[hit], 255.0 - s)

    def paint_pri(mask, w):
        w = np.where(mask, w, 0.0)
        hit = w > 0
        p = np.maximum(pri[hit], 255.0 * w[hit])
        pri[hit] = p
        sec[hit] = np.minimum(sec[hit], 255.0 - p)
        tape[hit] = np.minimum(tape[hit], 255.0 - p)

    def paint_tape(mask, w):
        w = np.where(mask, w, 0.0)
        hit = w > 0
        t = np.maximum(tape[hit], 255.0 * w[hit])
        tape[hit] = t
        pri[hit] = np.minimum(pri[hit], 255.0 - t)
        sec[hit] = np.minimum(sec[hit], 255.0 - t)

    def paint_fix(mask, w, col, alpha=1.0):
        w = np.where(mask, w, 0.0) * alpha
        hit = w > 0
        a_old = fix[hit] / 255.0
        a_new = w[hit]
        # premultiplied over: new colour over the existing detail
        out_a = a_new + a_old * (1.0 - a_new)
        col_arr = np.asarray(col, np.float32)[None, :]
        det[hit] = (col_arr * a_new[:, None] + det[hit] * (a_old * (1.0 - a_new))[:, None]) / np.maximum(out_a, 1e-6)[:, None]
        fix[hit] = 255.0 * out_a

    def seam_line(mask, dist, width=0.0008, depth=70.0):
        """Darken the shade along dist == 0 (a sewn seam)."""
        g = np.where(mask, np.exp(-(dist / width) ** 2), 0.0)
        hit = g > 0.02
        seam[hit] = np.minimum(seam[hit], 255.0 - depth * g[hit])

    def stitch(mask, dist, s_along, width=0.0007, dash=(3.2, 1.3), alpha=0.72, col=COL_STITCH):
        """Dashed contrast topstitch along dist == 0 (m); s_along (m) runs
        along the line for the dashes, which get soft ends."""
        per = (dash[0] + dash[1]) / 1000.0
        ph = np.mod(s_along, per) / per * (dash[0] + dash[1])          # mm into the period
        d_end = np.minimum(ph, dash[0] - ph)                           # >0 inside a dash
        w_dash = np.clip(d_end / 0.45 + 0.5, 0.0, 1.0)
        w = np.clip((0.5 * width - np.abs(dist)) / 0.0005 + 0.5, 0.0, 1.0) * w_dash
        w = np.where(mask, w, 0.0)
        paint_fix(mask & (w > 0.0), w, col, alpha=alpha)
        seam_line(mask, dist, width=0.0005, depth=22)

    # ---------------------------------------------------------------------
    # 1. JACKET TORSO (4890)
    # ---------------------------------------------------------------------
    xs = smooth_on_island(x, m_torso, 10)
    ys = smooth_on_island(y, m_torso, 10)
    zs = smooth_on_island(z, m_torso, 10)
    phi = np.degrees(np.arctan2(xs, -ys))          # 0 front, +90 wearer's left side
    aphi = np.abs(phi)
    r_t = np.hypot(xs, ys)

    # 1a. Side panels (secondary), armpit -> hem, wider at the hem.
    f_edge = np.interp(zs, [-0.08, 0.06, 0.16, 0.34], [80.0, 77.0, 72.0, 72.0])
    b_edge = np.interp(zs, [-0.08, 0.10, 0.20, 0.27, 0.33], [113.0, 117.0, 112.0, 100.0, 84.0])
    d_side = np.minimum.reduce([
        np.radians(aphi - f_edge) * r_t,
        np.radians(b_edge - aphi) * r_t,
        0.326 - zs,
    ])
    paint_sec(m_torso, aa_weight(d_side))
    side_border = np.minimum(np.abs(np.radians(aphi - f_edge) * r_t), np.abs(np.radians(b_edge - aphi) * r_t))
    seam_line(m_torso & (zs < 0.33) & (d_side > -0.004), side_border, width=0.0007, depth=60)
    d_front_st = np.radians(aphi - f_edge) * r_t + 0.0030
    stitch(m_torso & (zs < 0.32) & (zs > -0.05) & (np.abs(d_front_st) < 0.002), d_front_st, zs)

    # 1b. Front zip: tape (secondary) 10 mm + coil (grey, over the tape) 3.5 mm
    #     from the open front edge, by surface distance from the edge.
    front = m_torso & (aphi < 45.0) & (ys < 0.0)
    inval_n = np.zeros_like(valid)
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
        inval_n |= ~shift(m_torso, dy, dx, False)
    # seed only on the chart's outer u edges (the open front): the holes the
    # inner-wall faces leave inside the chart must not seed the zip
    ucol = np.broadcast_to(np.arange(TEX)[None, :] / TEX, (TEX, TEX))
    edge_u = (ucol < 0.085) | (ucol > 0.415)
    seed = front & inval_n & edge_u & (aphi < 35.0) & (zs > -0.005) & (zs < 0.56)
    d_edge = geodesic(seed, front, pos, 40)
    d_edge = np.where(np.isfinite(d_edge), d_edge, 1.0)
    d_edge = smooth_on_island(d_edge, front & (d_edge < 0.03), 3)
    zip_zone = front & (zs < 0.565)
    # 4890: tonal navy tape (primary). The silver coil is 3D (hardware.py
    # make_front_zip): the rim of the open edge is squeezed into a few texels
    # of this chart, too few for a painted coil. Stitch line where the
    # distance field is resolved.
    seam_line(zip_zone & (d_edge < 0.03), d_edge - 0.0110, width=0.0006, depth=50)

    # 1c. Chest pocket zip (wearer's right chest): coil + tape, rounded ends.
    chest = m_torso & (ys < -0.04) & (xs < -0.07) & (xs > -0.17) & (zs > 0.32) & (zs < 0.51)
    dz, tz = seg_dist(xs, zs, *CHEST_ZIP)
    paint_sec(chest, aa_weight(0.0062 - dz))
    paint_fix(chest, aa_weight(0.0022 - dz), COL_COIL, alpha=0.62)
    seam_line(chest, dz - 0.0062, width=0.0006, depth=55)
    cz_mid = 0.5 * (CHEST_ZIP[0][1] + CHEST_ZIP[1][1])

    # 1d. Side pocket zips on the front edge of the side panels (short dark coils)
    for sgn in (-1.0, 1.0):
        sp = m_torso & (sgn * xs > 0.15) & (zs > 0.17) & (zs < 0.24) & (ys < 0.0)
        d_sp = np.abs(np.radians(aphi - (f_edge + 1.2)) * r_t)
        paint_fix(sp, aa_weight(0.0016 - d_sp) * aa_weight(np.minimum(zs - 0.178, 0.236 - zs)), COL_LINING, alpha=0.85)

    # 1e. Yoke seams (back across, front shoulder -> zip) and the flag label
    yoke = m_torso & ((aphi > 105.0) | ((aphi > 22.0) & (aphi < 70.0) & (ys < 0.0)))
    seam_line(yoke, zs - YOKE_Z, width=0.0007, depth=65)
    stitch(yoke & (np.abs(zs - (YOKE_Z - 0.0035)) < 0.002), zs - (YOKE_Z - 0.0035), np.radians(phi) * r_t)
    fx, fz = FLAG_BACK
    flag = m_torso & (ys > 0.08) & (np.abs(xs - fx) < 0.022) & (np.abs(zs - fz) < 0.010)
    d_flag = np.minimum(0.0175 - np.abs(xs - fx), 0.0055 - np.abs(zs - fz))
    w_flag = np.clip((d_flag + 0.0004) / 0.0008, 0.0, 1.0)
    tz_f = (zs - (fz - 0.0055)) / 0.011                # 0 bottom .. 1 top
    paint_fix(flag, w_flag * (tz_f >= 0.30), COL_FLAG_Y)
    paint_fix(flag, w_flag * (tz_f < 0.30), COL_FLAG_R)
    bar = flag & (np.abs(tz_f - 0.66) < 0.11) & (np.abs(xs - fx) < 0.0125)
    paint_fix(bar, np.ones_like(xs), COL_FLAG_K, alpha=0.9)

    # UV anchors for finish.py (chest print next to the pocket zip)
    def uv_anchor(sel):
        yy, xx = np.nonzero(sel)
        if not len(yy):
            return None
        return [float(xx.mean()), float(yy.mean())]

    txt_sel = chest & (np.abs(xs - (CHEST_ZIP[0][0] - 0.0135)) < 0.0012) & (np.abs(zs - (cz_mid + 0.02)) < 0.0012)
    a = uv_anchor(txt_sel)
    up = uv_anchor(chest & (np.abs(xs - (CHEST_ZIP[0][0] - 0.0135)) < 0.0012) & (np.abs(zs - (cz_mid + 0.05)) < 0.0012))
    side = uv_anchor(chest & (np.abs(xs - (CHEST_ZIP[0][0] - 0.0235)) < 0.0012) & (np.abs(zs - (cz_mid + 0.02)) < 0.0012))
    if a and up and side:
        marks['chest_text'] = {'centre': a, 'up_px_per_m': [(up[0] - a[0]) / 0.03, (up[1] - a[1]) / 0.03],
                               'side_px_per_m': [(side[0] - a[0]) / -0.010, (side[1] - a[1]) / -0.010]}

    # ---------------------------------------------------------------------
    # 2. SLEEVES: reflective piping on the back seam, cuff flag label
    # ---------------------------------------------------------------------
    for key, mask in (('sleeve_L', m_sl), ('sleeve_R', m_sr)):
        if not mask.any():
            continue
        idx = np.flatnonzero(mask)
        p = np.stack([x.ravel()[idx], y.ravel()[idx], z.ravel()[idx]], 1)
        dpl, spl = polyline_dist(p, PIPING[key])
        # 3.5 mm reflective piping, dashed 5 mm on / 1.2 mm off (Blaklader 4890)
        dash = ((spl * 1000.0) % 6.2) < 5.0
        w = np.clip((0.00175 - dpl + 0.0004) / 0.0008, 0.0, 1.0) * dash
        full = np.zeros(TEX * TEX, np.float32); full[idx] = w
        paint_tape(mask, full.reshape(TEX, TEX))
        sl = np.zeros(TEX * TEX, np.float32); sl[idx] = dpl - 0.0021
        seam_line(mask & (full.reshape(TEX, TEX) >= 0), np.abs(sl.reshape(TEX, TEX)), width=0.0005, depth=50)

    # Front sleeve seam with double contrast topstitching (sobral.ch 4890
    # front: from the front armhole over the front-outer upper arm down to
    # the cuff), in sleeve-cylinder coordinates
    for key, mask, sgn in (('sleeve_L', m_sl, 1.0), ('sleeve_R', m_sr, -1.0)):
        if not mask.any():
            continue
        xl = smooth_on_island(x, mask, 8); yl = smooth_on_island(y, mask, 8); zl = smooth_on_island(z, mask, 8)
        zq = np.arange(-0.04, 0.50, 0.01)
        zv, xv, yv = zl[mask], xl[mask], yl[mask]
        cxs, cys = [], []
        for zc in zq:
            s_ = np.abs(zv - zc) < 0.006
            if s_.sum() < 50:
                cxs.append(np.nan); cys.append(np.nan); continue
            cxs.append(0.5 * (np.percentile(xv[s_], 2) + np.percentile(xv[s_], 98)))
            cys.append(0.5 * (np.percentile(yv[s_], 2) + np.percentile(yv[s_], 98)))
        cxs, cys = np.array(cxs), np.array(cys)
        ok = np.isfinite(cxs)
        cxs = np.interp(zq, zq[ok], cxs[ok]); cys = np.interp(zq, zq[ok], cys[ok])
        kern = np.ones(5) / 5.0
        cxs = np.convolve(np.pad(cxs, 2, mode='edge'), kern, 'valid'); cys = np.convolve(np.pad(cys, 2, mode='edge'), kern, 'valid')
        cx_f = np.interp(zl, zq, cxs); cy_f = np.interp(zl, zq, cys)
        a_s = np.degrees(np.arctan2(sgn * (xl - cx_f), -(yl - cy_f)))      # 0 front, +90 outer
        r_s = np.maximum(np.hypot(xl - cx_f, yl - cy_f), 0.02)
        a_t = np.interp(zl, [-0.03, 0.10, 0.22, 0.34, 0.42], [70.0, 68.0, 64.0, 50.0, 34.0])
        d_seam = np.radians(a_s - a_t) * r_s
        band = mask & (zl > -0.028) & (zl < 0.425) & (np.abs(d_seam) < 0.004)
        seam_line(band, d_seam, width=0.0007, depth=55)
        for off in (-0.0024, 0.0024):
            stitch(band, d_seam - off, zl)

    # Flag label on the wearer's left cuff (outer front of the sleeve end)
    zc = z[m_sl]
    sel = (zc > 0.0) & (zc < 0.06)
    if sel.any():
        cx_c = float(x[m_sl][sel].mean()); cy_c = float(y[m_sl][sel].mean())
        ang = np.degrees(np.arctan2(x - cx_c, -(y - cy_c)))        # 0 front, +90 outer (+x)
        rr = np.hypot(x - cx_c, y - cy_c)
        a_c = 55.0
        d_l = np.minimum(0.0045 - np.abs(np.radians(ang - a_c) * rr), 0.0130 - np.abs(z - 0.026))
        lab = m_sl & (np.abs(ang - a_c) < 25) & (np.abs(z - 0.026) < 0.016)
        w_l = np.clip((d_l + 0.0004) / 0.0008, 0.0, 1.0)
        t_l = (np.radians(ang - a_c) * rr + 0.0045) / 0.009      # 0..1 across
        paint_fix(lab, w_l * (t_l < 0.62), COL_FLAG_Y)
        paint_fix(lab, w_l * (t_l >= 0.62), COL_FLAG_R)

    # ---------------------------------------------------------------------
    # 3. HOOD (stowed at the back of the collar): tonal Blaklader B badge
    #    lifted from the scan photo (high-pass luminance), into the shade.
    # ---------------------------------------------------------------------
    photo = load_image(os.path.join(V3_DIR, f'{LOOK}-v3-scan-photo.png'))[..., :3]
    lum = 0.3 * photo[..., 0] + 0.59 * photo[..., 1] + 0.11 * photo[..., 2]
    hb = np.zeros_like(m_hood)
    hb[2330:2640, 560:780] = True          # around the scan's badge (atlas px)
    hb &= m_hood
    if hb.any():
        # badge position / size measured on the photo's high-pass, then a
        # clean tonal hexagon + B drawn by finish.py in its local UV frame
        lum_s = smooth_on_island(lum, hb, 2)
        lum_b = smooth_on_island(lum, hb, 14)
        hp = np.where(hb, np.clip((lum_s - lum_b) * 40.0, 0.0, 1.0), 0.0)
        strong = hb & (hp > 0.35)
        if strong.sum() > 30:
            pb = pos[strong]
            c3 = np.median(pb, axis=0)
            hz = float(np.percentile(pb[:, 2], 97) - np.percentile(pb[:, 2], 3))
            hx = float(np.percentile(pb[:, 0], 97) - np.percentile(pb[:, 0], 3))
            yy_, xx_ = np.nonzero(hb)
            P = pos[yy_, xx_]
            i0 = int(np.argmin(np.linalg.norm(P - c3, axis=1)))
            cpx = [float(xx_[i0]), float(yy_[i0])]
            # local linear map atlas px -> 3D (least squares over a 3 cm disc),
            # then px per metre along the surface tangents (up = z projected)
            near = np.linalg.norm(P - P[i0], axis=1) < 0.015
            A = np.stack([xx_[near] - cpx[0], yy_[near] - cpx[1], np.ones(int(near.sum()))], 1).astype(np.float64)
            J = np.linalg.lstsq(A, (P[near] - P[i0]).astype(np.float64), rcond=None)[0][:2].T     # 3x2
            n_ = np.cross(J[:, 0], J[:, 1]); n_ /= np.linalg.norm(n_)
            up_t = np.array([0.0, 0.0, 1.0]) - n_ * n_[2]; up_t /= np.linalg.norm(up_t)
            side_t = np.array([1.0, 0.0, 0.0]) - n_ * n_[0] - up_t * up_t[0]; side_t /= np.linalg.norm(side_t)
            Jp = np.linalg.pinv(J)                                   # 2x3: metres -> px
            u_px, s_px = Jp @ up_t, Jp @ side_t
            upx = [cpx[0] + u_px[0] * 0.012, cpx[1] + u_px[1] * 0.012]
            sdx = [cpx[0] + s_px[0] * 0.012, cpx[1] + s_px[1] * 0.012]
            marks['hood_badge'] = {'centre': cpx,
                                   'up_px_per_m': [(upx[0] - cpx[0]) / 0.012, (upx[1] - cpx[1]) / 0.012],
                                   'side_px_per_m': [(sdx[0] - cpx[0]) / 0.012, (sdx[1] - cpx[1]) / 0.012],
                                   'h_m': float(np.linalg.norm(J[:, 1]) * (np.percentile(np.nonzero(strong)[0], 97) - np.percentile(np.nonzero(strong)[0], 3))),
                                   'w_m': hx, 'pos': [float(v) for v in c3]}

    # ---------------------------------------------------------------------
    # 4. LINING (inner walls of jacket and trousers): fixed dark
    # ---------------------------------------------------------------------
    paint_fix(m_lin, np.ones_like(x), COL_LINING)

    # ---------------------------------------------------------------------
    # 5. TROUSERS (1751): analytic black panels in leg-cylinder coordinates
    #    (angle a: 0 front, +90 outer, -90 inner, +-180 back; measured on the
    #    scan's black class per 15 deg x 2 cm cell, matches the sobral.ch
    #    1751 photos: front knee pads, back thigh/knee panel wrapping round
    #    the inner leg up to the crotch, navy outer strip under the cargo
    #    pocket, navy below the knee). Straight, clean borders instead of the
    #    photo's fold-shadow contour.
    # ---------------------------------------------------------------------
    leg_frames = {}
    for key, mask, sgn in (('leg_L', m_legl, 1.0), ('leg_R', m_legr, -1.0)):
        if not mask.any():
            continue
        xl = smooth_on_island(x, mask, 8); yl = smooth_on_island(y, mask, 8); zl = smooth_on_island(z, mask, 8)
        # leg axis per height: bbox centre per 1 cm slice, smoothed over z
        zq = np.arange(-0.84, -0.08, 0.01)
        zv, xv, yv = zl[mask], xl[mask], yl[mask]
        cxs, cys = [], []
        for zc in zq:
            s = np.abs(zv - zc) < 0.006
            if s.sum() < 50:
                cxs.append(np.nan); cys.append(np.nan); continue
            cxs.append(0.5 * (np.percentile(xv[s], 1) + np.percentile(xv[s], 99)))
            cys.append(0.5 * (np.percentile(yv[s], 1) + np.percentile(yv[s], 99)))
        cxs, cys = np.array(cxs), np.array(cys)
        ok = np.isfinite(cxs)
        cxs = np.interp(zq, zq[ok], cxs[ok]); cys = np.interp(zq, zq[ok], cys[ok])
        kern = np.ones(7) / 7.0
        cxs = np.convolve(np.pad(cxs, 3, mode='edge'), kern, 'valid')
        cys = np.convolve(np.pad(cys, 3, mode='edge'), kern, 'valid')
        cx_f = np.interp(zl, zq, cxs); cy_f = np.interp(zl, zq, cys)
        ang = np.degrees(np.arctan2(sgn * (xl - cx_f), -(yl - cy_f)))
        rr = np.maximum(np.hypot(xl - cx_f, yl - cy_f), 0.02)
        leg_frames[key] = (xl, yl, zl, ang, rr)

        def arc(da):                        # angle difference (deg) -> metres on the surface
            return np.radians(da) * rr

        # knee pad (front): a in [-64, +73], z in [-0.600, -0.437]
        d_knee = np.minimum.reduce([arc(ang + 64.0), arc(73.0 - ang), -0.437 - zl, zl + 0.600])
        # back panel: from a = -66 (inner front, merges with the knee pad)
        # round the back to a = +101 (outer back); top under the seat,
        # dropping under the cargo pocket on the outer side; bottom at the
        # back of the knee
        ab = np.where(ang < -66.0, ang + 360.0, ang)          # 101 .. 294 continuous over the back
        top = np.interp(ab, [101.0, 118.0, 140.0, 160.0, 200.0, 294.0], [-0.345, -0.338, -0.300, -0.282, -0.272, -0.250])
        bot = np.interp(ab, [101.0, 140.0, 220.0, 250.0, 294.0], [-0.588, -0.580, -0.578, -0.596, -0.600])
        d_back = np.minimum.reduce([arc(ab - 101.0), arc(294.0 - ab), top - zl, zl - bot])
        d_tr = np.maximum(d_knee, d_back)
        paint_sec(mask, aa_weight(d_tr))
        # sewn border along the panels (outside edge of the black)
        seam_line(mask & (zl < -0.2), np.abs(d_tr), width=0.0007, depth=55)
        # contrast topstitching 2.5 mm inside every panel border
        s_al = zl + np.radians(ang) * rr
        stitch(mask & (zl < -0.2) & (np.abs(d_tr - 0.0025) < 0.002), d_tr - 0.0025, s_al)
        # hem binding (1751: black, ~2 cm) with its topstitch
        hem_top = -0.825 + 0.022
        d_hem = hem_top - zl
        paint_sec(mask, aa_weight(d_hem))
        seam_line(mask & (zl < -0.79), d_hem, width=0.0007, depth=55)
        stitch(mask & (np.abs(d_hem - 0.003) < 0.002), d_hem - 0.003, np.radians(ang) * rr)
        # pocket trims: the scan's black pocket openings, fitted as clean
        # rounded bands (front hand pockets, back zip pockets)
        for (x0, y0, x1, y1) in POCKET_WINDOWS.get(key, []):
            win = np.zeros_like(mask); win[y0:y1, x0:x1] = True
            win &= mask
            ph = photo[y0:y1, x0:x1]
            lum_w = 0.3 * ph[..., 0] + 0.59 * ph[..., 1] + 0.11 * ph[..., 2]
            blk = np.zeros_like(mask)
            blk[y0:y1, x0:x1] = (lum_w < 0.055) & ((ph[..., 2] - 0.5 * (ph[..., 0] + ph[..., 1])) < 0.04)
            blk &= win
            if blk.sum() < 200:
                print('pocket trim: too few black texels in', (x0, y0, x1, y1)); continue
            q = np.stack([xl[blk], yl[blk], zl[blk]], 1)
            c3 = q.mean(0)
            U, S_, Vt = np.linalg.svd(q - c3, full_matrices=False)
            e1, e2, e3 = Vt[0], Vt[1], Vt[2]
            s1 = (q - c3) @ e1; s2 = (q - c3) @ e2
            a1, b1 = np.percentile(s1, 2), np.percentile(s1, 98)
            a2, b2 = np.percentile(s2, 8), np.percentile(s2, 92)
            c3 = c3 + e1 * 0.5 * (a1 + b1) + e2 * 0.5 * (a2 + b2)
            hl, hw = 0.5 * (b1 - a1), max(0.5 * (b2 - a2), 0.004)
            P3 = np.stack([xl, yl, zl], -1) - c3
            t1, t2, t3 = P3 @ e1, P3 @ e2, P3 @ e3
            near = mask & (np.abs(t3) < 0.012) & (np.abs(t1) < hl + 0.01) & (np.abs(t2) < hw + 0.01)
            rc = 0.0025                                       # rounded corners
            qx, qy = np.abs(t1) - (hl - rc), np.abs(t2) - (hw - rc)
            d_pk = rc - (np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) + np.minimum(np.maximum(qx, qy), 0.0))
            paint_sec(near, aa_weight(d_pk))
            seam_line(near, d_pk, width=0.0006, depth=50)
            if hw > 0.015:                                    # narrow front trims: seam only
                stitch(near & (np.abs(d_pk - 0.0022) < 0.002), d_pk - 0.0022, t1 + t2)
            print(f'pocket trim {key}: {2 * hl * 1000:.0f} x {2 * hw * 1000:.0f} mm at z {c3[2]:.3f}')

    # Reflective strips at the back of the knees (1751), outer back, 3 mm x 5 cm
    for key, mask, sgn in (('leg_L', m_legl, 1.0), ('leg_R', m_legr, -1.0)):
        if key not in leg_frames:
            continue
        xl, yl, zl, ang, rr = leg_frames[key]
        band = mask & (np.abs(zl + 0.486) < 0.012)
        d_k = np.minimum.reduce([0.0016 - np.abs(zl + 0.486),
                                 np.radians(ang - 118.0) * rr, np.radians(165.0 - ang) * rr])
        paint_tape(band, np.clip((d_k + 0.0004) / 0.0008, 0.0, 1.0))

    # ---------------------------------------------------------------------
    # Save base maps
    # ---------------------------------------------------------------------
    zones = np.stack([pri, tape, sec, fix], 2)
    save_png(os.path.join(V3_DIR, '_base_zones.png'), np.clip(np.round(zones), 0, 255).astype(np.uint8))
    det_rgba = np.concatenate([det, np.where(fix > 0, 255.0, 0.0)[..., None]], 2)
    save_png(os.path.join(V3_DIR, '_base_detail.png'), np.clip(np.round(det_rgba), 0, 255).astype(np.uint8))
    s8 = np.clip(np.round(seam), 0, 255).astype(np.uint8)
    save_png(os.path.join(V3_DIR, '_base_seam.png'), np.stack([s8, s8, s8], 2), is_rgb=True)
    rough = np.full((TEX, TEX), 217, np.uint8)
    metal = np.zeros((TEX, TEX), np.uint8)
    rough[tape > 128] = 72
    metal[tape > 128] = 56
    rough[(fix > 128) & ~m_lin] = 120
    rough[m_lin] = 232
    save_png(os.path.join(V3_DIR, '_base_pbr.png'), np.stack([rough, metal, np.full_like(rough, 255)], 2), is_rgb=True)
    json.dump(marks, open(os.path.join(V3_DIR, '_marks.json'), 'w'), indent=1)
    print('marks', marks)
    print(f'3D BLUEPRINT ({LOOK}) generated in {time.time() - t0:.1f}s -> _base_*.png')


if __name__ == '__main__':
    main()
