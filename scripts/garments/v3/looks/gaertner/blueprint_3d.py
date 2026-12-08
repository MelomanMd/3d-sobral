"""Gaertner v3 blueprint: paints the HH Oxford winter softshell (474 Spruce) and
the OXFORD 4X trousers (Spruce) in 3D scan coordinates from atlas_3d.npz.

Every panel edge is a signed distance in metres with the +-2.2 mm anti-aliased
band of the Strassenbau look, taken on a surface-smoothed position
(smooth_on_island), so the borders stay smooth over the scan folds. The edge
positions were measured on this scan's own photo (the scan wears the real
products): see the numbers next to each panel.

Channels (zones.png): R primary (light spruce), G "tape" = the black rib knit
(hem band, cuffs; tapeColor in products.js), B secondary (dark spruce yoke,
upper sleeves, hood, knee and lower-back trouser panels), A fixed detail.
detail.png carries the HH logos and the orange hood binding (un-tinted).
_base_seam.png is the fine seam / stitch / pocket-outline shading: a 3 mm
high-pass of the scan photo inside each photo colour class (so the dark/light
photo panels themselves leave no trace), clipped to darkening only.

Scan frame: metres, z up, front -y, wearer's right -x.
Usage: blender -b --python blueprint_3d.py -- gaertner
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from v3_common import ROOT, load_config  # noqa: E402

LOOK = 'gaertner'
CFG = load_config(LOOK)
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
LAYOUT = os.path.join(ROOT, 'assets-src', f'{LOOK}-layout.json')
TEX = 4096
AA = 0.0016                 # +-1.6 mm anti-aliased edge band (texel ~0.6 mm)
JACKET_HEM_Z = CFG['jacket_hem_z']

ATLAS_SWATCH = (0.06, 0.06, 0.10, 0.10)   # black rubber / metal of the zip pullers (hardware.py)
SWATCH_RGB = (0.085, 0.095, 0.090)
ATLAS_SWATCH_KNIT = (0.12, 0.06, 0.16, 0.10)   # rib knit of the inner wrist cuffs (tape channel = cuff colour)
ATLAS_RECTS = {
    'torso':    (0.03, 0.52, 0.47, 0.96),
    'sleeve_L': (0.53, 0.52, 0.73, 0.96),   # holds the +x sleeve (wearer's left)
    'sleeve_R': (0.77, 0.52, 0.97, 0.96),   # holds the -x sleeve (wearer's right)
    'hood':     (0.03, 0.28, 0.30, 0.47),
    'lining':   (0.32, 0.28, 0.47, 0.47),
    'leg_L':    (0.53, 0.03, 0.73, 0.47),   # +x leg (wearer's left)
    'leg_R':    (0.77, 0.03, 0.97, 0.47),   # -x leg (wearer's right)
}

# --- measured on the scan photo (fit on atlas_3d + scan-photo, see report) ---
TORSO_CY = 0.02            # torso axis y (angle 0 = front centre, + = wearer's left)
RIB_TOP_Z = 0.036          # black rib hem band top (0.034 front .. 0.038 sides)
TAB_W = 0.056              # green front tabs: rib stops this far from the zip edge
YOKE_Z0, YOKE_K, YOKE_X0 = 0.448, 0.33, 0.05   # front yoke: dark above z0 + k (|x| - x0)
BACK_Z0, BACK_K = 0.541, 0.72                  # back panel: light below z0 - k x^2
POCKET_ZIPS = ((-81.0, 0.118, 0.345), (75.0, 0.118, 0.345))  # (angle, z0, z1) hand-pocket zips
CUFF_Z0, CUFF_A, CUFF_PHI = 0.013, 0.018, -15.0  # cuff top = z0 + a cos(phi - phi0)
SLV_HI = 167.0              # dark upper-sleeve panel: back seam angle
SLV_LO_FLAT, SLV_SLOPE, SLV_KNEE = -8.0, 1193.0, 0.2915  # front edge: flat above the knee z, diagonal below
SLV_TOP_LIGHT = 0.312       # light front sleeve panel ends here (armpit level): dark all round above
SLV_IN_BACK = -125.0        # ... except the inner-back underarm strip (phi < this) next to the light back
ARM_VOX, ARM_K, ARM_KPOS = 0.003, 4, 2   # armhole merge: voxel size, box half-widths (seam / position)
LEG_KNEE_TOP = -0.319       # front knee panel top
LEG_POCKET_PHI = 38.0       # outer of this the side pockets overlap the knee panel
LEG_POCKET_TOP = {'leg_R': -0.362, 'leg_L': -0.336}
LEG_SEAM_IN, LEG_SEAM_OUT = -77.0, 92.0          # side seams of the front panels
LEG_HEM_TOP = -0.815        # dark hem binding at the front (sides lower)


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


def rect_mask(key, valid, pad=24):
    u0, v0, u1, v1 = ATLAS_RECTS[key]
    m = np.zeros((TEX, TEX), dtype=bool)
    m[max(0, int(round((1.0 - v1) * TEX)) - pad):min(TEX, int(round((1.0 - v0) * TEX)) + pad),
      max(0, int(round(u0 * TEX)) - pad):min(TEX, int(round(u1 * TEX)) + pad)] = True
    return m & valid


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def aa(d):
    return np.clip((d + AA) / (2.0 * AA), 0.0, 1.0)


def srelu(t, w):
    return 0.5 * (t + np.sqrt(t * t + w * w))


def smooth_on_island(arr, mask, k, passes=3):
    """Normalised box blur of arr over the texels of mask (inside its bbox)."""
    out = arr.copy()
    rows = np.flatnonzero(mask.any(1))
    cols = np.flatnonzero(mask.any(0))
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


def norm_blur(arr, mask, k, passes=3):
    """Normalised box blur of arr's mask texels, evaluated on every texel that has mask texels near."""
    num = np.where(mask, arr, 0.0).astype(np.float64)
    den = mask.astype(np.float64)

    def box(a, ax):
        c = np.cumsum(np.pad(a, [(k + 1, k) if i == ax else (0, 0) for i in range(2)]), axis=ax)
        return np.take(c, np.arange(2 * k + 1, c.shape[ax]), axis=ax) - np.take(c, np.arange(0, c.shape[ax] - 2 * k - 1), axis=ax)

    for _ in range(passes):
        for ax in (0, 1):
            num, den = box(num, ax), box(den, ax)
    return np.where(den > 1e-6, num / np.maximum(den, 1e-9), arr).astype(np.float32)


def save_png(path, arr_u8, is_rgb=False):
    h, w = arr_u8.shape[:2]
    buf = np.empty((h, w, 4), dtype=np.float32)
    if is_rgb:
        buf[..., :3] = arr_u8[::-1] / 255.0
        buf[..., 3] = 1.0
    else:
        buf[:] = arr_u8[::-1] / 255.0
    img = bpy.data.images.new('_tmp_out', width=w, height=h, alpha=not is_rgb)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(buf.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def load_photo():
    img = bpy.data.images.load(os.path.join(V3_DIR, f'{LOOK}-v3-scan-photo.png'), check_existing=False)
    img.colorspace_settings.name = 'Non-Color'   # the baked sRGB values as stored
    W, H = img.size
    px = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(H, W, 4)[::-1, :, :3].copy()


def cyl_angle(x, y, z, part):
    """Angle around a sleeve / leg centre line: 0 front, +90 outer, +-180 back."""
    zs, cx, cy = (np.asarray(part[k], np.float64) for k in ('centre_z', 'centre_x', 'centre_y'))
    o = np.argsort(zs)
    zs, cx, cy = zs[o], cx[o], cy[o]
    side = 1.0 if np.mean(cx) > 0 else -1.0
    dx = (x - np.interp(z, zs, cx)) * side
    dy = -(y - np.interp(z, zs, cy))
    return np.degrees(np.arctan2(dx, dy)), np.hypot(dx, dy)


def main():
    t0 = time.time()
    d = np.load(os.path.join(V3_DIR, 'atlas_3d.npz'))
    pos = upsample_2x(d['pos'].astype(np.float32))
    valid = pos[:, :, 2] > -1.1
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    photo = load_photo()
    lum = photo @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    layout = {p['name']: p for p in json.load(open(LAYOUT))['parts']}

    def part_by_side(prefix, side):
        return next(p for n, p in layout.items() if n.startswith(prefix) and np.sign(np.mean(p['centre_x'])) == side)

    m = {k: rect_mask(k, valid) for k in ATLAS_RECTS}
    ws = np.zeros((TEX, TEX), np.float32)   # secondary share
    wb = np.zeros((TEX, TEX), np.float32)   # black rib share
    fix = np.zeros((TEX, TEX), np.float32)
    det = np.zeros((TEX, TEX, 3), np.float32)
    seam = np.ones((TEX, TEX), np.float32)
    rough = np.full((TEX, TEX), 217, np.uint8)

    def put(mask, field, vals, mode='max'):
        cur = field[mask]
        field[mask] = np.maximum(cur, vals) if mode == 'max' else vals

    # =====================================================================
    # JACKET TORSO (+ the inward faces in the lining strip)
    # =====================================================================
    mt = m['torso']
    xs = smooth_on_island(x, mt, 10)
    ys = smooth_on_island(y, mt, 10)
    zs = smooth_on_island(z, mt, 10)

    def torso_fields(sel, X, Y, Z):
        ang = np.degrees(np.arctan2(X, -(Y - TORSO_CY)))
        r = np.hypot(X, Y - TORSO_CY)
        return ang, r

    # front zip edges per height (the jacket is worn open): right edge = largest
    # angle on the wearer's right panel, left edge = smallest on the left one
    ang_t, r_t = torso_fields(mt, xs[mt], ys[mt], zs[mt])
    zt = zs[mt]
    zb = np.arange(-0.03, 0.62, 0.004)
    e_r, e_l = [], []
    for z0 in zb:
        q = ang_t[(zt >= z0 - 0.004) & (zt < z0 + 0.004) & (np.abs(ang_t) < 70)]
        qr, ql = q[q < 5.0], q[q >= 5.0]
        e_r.append(np.percentile(qr, 99.7) if len(qr) > 20 else np.nan)
        e_l.append(np.percentile(ql, 0.3) if len(ql) > 20 else np.nan)
    e_r, e_l = np.array(e_r), np.array(e_l)
    for e in (e_r, e_l):
        ok = ~np.isnan(e)
        e[~ok] = np.interp(zb[~ok], zb[ok], e[ok])
        e[:] = np.convolve(np.pad(e, 4, mode='edge'), np.ones(9) / 9, mode='valid')

    def edge_dist(ang, r, Z):
        """Arc distance (m) from the nearest front zip edge, + inside the panel."""
        er = np.interp(Z, zb, e_r)
        el = np.interp(Z, zb, e_l)
        return np.where(ang < 5.0, np.radians(er - ang), np.radians(ang - el)) * r

    def torso_paint(sel, X, Y, Z, rim_ok=True):
        ang, r = torso_fields(sel, X, Y, Z)
        ax = np.abs(X)
        # yoke / back panel (dark above the line)
        d_front = (Z - (YOKE_Z0 + YOKE_K * (ax - YOKE_X0)))/math.sqrt(1 + YOKE_K ** 2)
        d_back = Z - (BACK_Z0 - BACK_K * X * X)
        wbk = smoothstep(85.0, 115.0, np.abs(ang))
        d_sec = (1.0 - wbk) * d_front + wbk * d_back
        # rib band, stopped by the green front tabs next to the zip
        de = edge_dist(ang, r, Z)
        d_rib = np.minimum(RIB_TOP_Z - Z, de - TAB_W)
        return aa(d_sec), aa(d_rib), de, ang, r

    s_t, b_t, de_t, ang_t, r_t = torso_paint(mt, xs[mt], ys[mt], zs[mt])
    put(mt, ws, s_t, 'set')
    put(mt, wb, b_t, 'set')
    rough[mt] = np.where(b_t > 0.5, 236, 217)

    # =====================================================================
    # SLEEVES (island paint), then the ARMHOLE MERGE: the torso / sleeve
    # island split follows mesh faces and zigzags, but the armhole is a
    # colour seam (light torso / dark sleeve), so near it both panels are
    # painted from one 3D field: a voxel-smoothed "sleeve share" decides
    # the side, on voxel-smoothed positions that ignore the island split.
    # =====================================================================
    XS, YS, ZS = xs.copy(), ys.copy(), zs.copy()     # island-smoothed positions (torso filled)

    def sleeve_dsec(X, Y, Z, part):
        phi, r = cyl_angle(X, Y, Z, part)
        r = np.clip(r, 0.03, 0.09)
        t = SLV_KNEE - Z
        phi_lo = SLV_LO_FLAT + SLV_SLOPE * srelu(t, 0.004)
        slope = SLV_SLOPE * 0.5 * (1.0 + t / np.sqrt(t * t + 0.004 ** 2))  # deg / m
        d_lo = np.radians(phi - phi_lo) * r / np.sqrt(1.0 + (np.radians(slope) * r) ** 2)
        d_top = np.minimum(Z - SLV_TOP_LIGHT, np.radians(phi - SLV_IN_BACK) * r)
        d_hi = np.radians(SLV_HI - phi) * r
        return np.minimum(np.maximum(d_lo, d_top), d_hi), phi

    for rk, side in (('sleeve_R', -1.0), ('sleeve_L', 1.0)):
        ms = m[rk]
        part = part_by_side('sleeve', side)
        for A, src in ((XS, x), (YS, y), (ZS, z)):
            A[ms] = smooth_on_island(src, ms, 10)[ms]
        X, Y, Z = XS[ms], YS[ms], ZS[ms]
        d_sl, phi = sleeve_dsec(X, Y, Z, part)
        s_sl = aa(d_sl)
        # rib cuff
        z_cuff = CUFF_Z0 + CUFF_A * np.cos(np.radians(phi - CUFF_PHI))
        b_sl = aa(z_cuff - Z)
        put(ms, ws, s_sl, 'set')
        put(ms, wb, b_sl, 'set')
        rough[ms] = np.where(b_sl > 0.5, 236, 217)

    # --- armhole merge ---
    msl = m['sleeve_L'] | m['sleeve_R']
    zone = (mt | msl) & (z > 0.15) & (np.abs(x) > 0.08)
    P = pos[zone].astype(np.float64)
    is_sl = msl[zone].astype(np.float64)
    lo = P.min(0) - 0.03
    dims = (np.ceil((P.max(0) + 0.03 - lo) / ARM_VOX)).astype(int) + 1
    g = (P - lo) / ARM_VOX
    gi = np.floor(g).astype(int)
    flat = np.ravel_multi_index(gi.T, dims)

    def splat(vals):
        return np.bincount(flat, weights=vals, minlength=int(np.prod(dims))).reshape(dims)

    def box3(a, k, passes=3):
        for _ in range(passes):
            for ax in range(3):
                c = np.cumsum(np.pad(a, [(k + 1, k) if i == ax else (0, 0) for i in range(3)]), axis=ax)
                a = np.take(c, np.arange(2 * k + 1, c.shape[ax]), axis=ax) - np.take(c, np.arange(0, c.shape[ax] - 2 * k - 1), axis=ax)
        return a

    def trilinear(a, gg):
        # sample voxel-centred grid a at continuous grid coords gg (texel at gi + frac, voxel centre at +0.5)
        q = gg - 0.5
        i0 = np.clip(np.floor(q).astype(int), 0, np.array(dims) - 2)
        f = np.clip(q - i0, 0.0, 1.0)
        out = np.zeros(len(gg))
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    wgt = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                    out += wgt * a[i0[:, 0] + dx, i0[:, 1] + dy, i0[:, 2] + dz]
        return out

    cnt = splat(np.ones(len(P)))
    w_arm = trilinear(box3(splat(is_sl), ARM_K), g) / np.maximum(trilinear(box3(cnt, ARM_K), g), 1e-9)
    # the scan photo's own dark / light split (the real armhole seam), voxel-smoothed
    f_dark = trilinear(box3(splat((lum[zone] < 0.30).astype(np.float64)), ARM_KPOS), g) \
        / np.maximum(trilinear(box3(cnt, ARM_KPOS), g), 1e-9)
    cnt_p = box3(cnt, ARM_KPOS)
    den_p = np.maximum(trilinear(cnt_p, g), 1e-9)
    Pv = np.stack([trilinear(box3(splat(P[:, i]), ARM_KPOS), g) / den_p for i in range(3)], 1)
    del cnt, cnt_p
    # blend island-smoothed -> voxel-smoothed positions into the zone
    wz = (smoothstep(0.08, 0.12, np.abs(P[:, 0])) * smoothstep(0.15, 0.19, P[:, 2]))[:, None]
    Pi = np.stack([XS[zone], YS[zone], ZS[zone]], 1)
    Pb = (1 - wz) * Pi + wz * Pv
    Xb, Yb, Zb = Pb[:, 0], Pb[:, 1], Pb[:, 2]
    angb = np.degrees(np.arctan2(Xb, -(Yb - TORSO_CY)))
    ax_ = np.abs(Xb)
    d_t = (1.0 - smoothstep(85.0, 115.0, np.abs(angb))) * ((Zb - (YOKE_Z0 + YOKE_K * (ax_ - YOKE_X0))) / math.sqrt(1 + YOKE_K ** 2)) \
        + smoothstep(85.0, 115.0, np.abs(angb)) * (Zb - (BACK_Z0 - BACK_K * Xb * Xb))
    d_s = np.zeros(len(P))
    for side in (-1.0, 1.0):
        q = np.sign(Xb) == side
        d_s[q] = sleeve_dsec(Xb[q], Yb[q], Zb[q], part_by_side('sleeve', side))[0]
    sig_p = ARM_VOX * math.sqrt(3 * ((2 * ARM_KPOS + 1) ** 2 - 1) / 12.0)
    d_photo = 1.6 * (f_dark - 0.5) * sig_p * math.sqrt(2 * math.pi)   # x1.6: the photo edge itself is soft
    # The armhole seam d_seam (+ on the sleeve side): the smoothed island
    # split, except near it AND clearly below the torso's yoke / back line,
    # where the torso is light and the sleeve dark: there the photo's own
    # dark / light edge is the seam. Above the yoke line both panels are dark,
    # so the yoke line itself stays the crisp torso rule (the photo's soft
    # yoke edge no longer leaks in as bumps).
    sig = ARM_VOX * math.sqrt(3 * ((2 * ARM_K + 1) ** 2 - 1) / 12.0)
    d_arm = (w_arm - 0.5) * sig * math.sqrt(2 * math.pi)
    near = (1.0 - smoothstep(0.15, 0.04, w_arm) - smoothstep(0.85, 0.96, w_arm)) * smoothstep(-0.004, -0.014, d_t)
    d_seam = near * d_photo + (1.0 - near) * d_arm
    d_z = np.maximum(np.minimum(d_t, -d_seam), np.minimum(d_s, d_seam))
    # the armhole shell is folded in places (two layers a few mm apart share
    # a UV patch): settle the edge in UV too, on the clipped distance
    D = np.zeros((TEX, TEX), np.float32)
    D[zone] = np.clip(d_z, -0.006, 0.006)
    for key in ('torso', 'sleeve_L', 'sleeve_R'):
        mk = m[key] & zone
        Dk = smooth_on_island(D, mk, 5)
        D[mk] = Dk[mk]
    ws[zone] = aa(D[zone])
    sig = ARM_VOX * math.sqrt(3 * ((2 * ARM_K + 1) ** 2 - 1) / 12.0)
    print(f'  armhole merge: {len(P)} texels, grid {tuple(dims)}, sigma {sig * 1000:.1f} mm')

    # zip along each open front edge: 4 mm teeth (secondary tone), tape, stitch
    zt = zs[mt]
    on_zip = (de_t > -0.001) & (de_t < 0.0042) & (zt < 0.585)
    idx = np.flatnonzero(mt)
    tooth = ((zt * 1000.0) % 1.7) < 0.75
    ws.ravel()[idx[on_zip]] = 1.0
    wb.ravel()[idx[on_zip]] = 0.0
    seam.ravel()[idx[on_zip & tooth]] = 0.80
    seam.ravel()[idx[on_zip & ~tooth]] = 0.93
    rough.ravel()[idx[on_zip]] = 120
    st = (np.abs(de_t - 0.0105) < 0.0005) & (((zt * 1000.0) % 4.0) < 2.6) & (zt > RIB_TOP_Z + 0.004) & (zt < 0.585)
    seam.ravel()[idx[st]] = np.minimum(seam.ravel()[idx[st]], 0.86)

    # hand-pocket zips (vertical, at the side front)
    for phi_z, z0, z1 in POCKET_ZIPS:
        dz = np.minimum(zt - z0, z1 - zt)
        da = np.abs(np.radians(ang_t - phi_z)) * r_t
        teeth = (da < 0.0022) & (dz > 0)
        idx_t = idx[teeth]
        ws.ravel()[idx_t] = 1.0
        rough.ravel()[idx_t] = 120
        tt = ((zt[teeth] * 1000.0) % 1.7) < 0.75
        seam.ravel()[idx_t[tt]] = 0.80
        seam.ravel()[idx_t[~tt]] = 0.92
        welt = (np.abs(da - 0.0036) < 0.0007) & (dz > -0.003)
        seam.ravel()[idx[welt]] = np.minimum(seam.ravel()[idx[welt]], 0.78)

    # HH workwear print on the wearer's right lower front (traced from the photo)
    box = (ang_t > -80) & (ang_t < -34) & (zt > RIB_TOP_Z + 0.002) & (zt < 0.105)
    ib = idx[box]
    L = lum.ravel()[ib]
    rgb = photo.reshape(-1, 3)[ib]
    w_logo = smoothstep(0.31, 0.21, L)
    w_or = smoothstep(1.25, 1.6, rgb[:, 0] / np.maximum(rgb[:, 1], 1e-3)) * smoothstep(0.18, 0.28, rgb[:, 0])
    w_all = np.maximum(w_logo, w_or)
    col = np.where(w_or[:, None] > 0.5, np.array([0.91, 0.43, 0.16]), np.array([0.16, 0.17, 0.165]))
    fix.ravel()[ib] = np.maximum(fix.ravel()[ib], w_all)
    det.reshape(-1, 3)[ib] = col
    rough.ravel()[ib[w_all > 0.5]] = 160

    # =====================================================================
    # HOOD: dark shell, orange binding on the opening (from the photo)
    # =====================================================================
    mh = m['hood']
    ws[mh] = 1.0
    wb[mh] = 0.0

    # =====================================================================
    # LINING strip (inward faces): torso rules for the open front facings,
    # black inside the rib hem and cuffs, dark collar / hood inside
    # =====================================================================
    ml = m['lining']
    X, Y, Z = x[ml], y[ml], z[ml]
    s_l, b_l, de_l, ang_l, _ = torso_paint(ml, X, Y, Z)
    sleeve_side = np.abs(X) > CFG['sleeve_min_abs_x']
    b_l = np.where(sleeve_side, (Z < 0.03).astype(np.float32), b_l)
    s_l = np.where(sleeve_side | (Z > 0.50), 1.0, s_l)
    trousers_in = Z < -0.03 + 0.0
    s_l = np.where(trousers_in, 1.0, s_l)
    ws[ml] = s_l
    wb[ml] = np.where(s_l > 0.99, 0.0, b_l) * (1.0 - trousers_in.astype(np.float32))

    for mm in (mh, ml):
        rgb = photo[mm]
        w_or = smoothstep(1.35, 1.7, rgb[:, 0] / np.maximum(rgb[:, 1], 1e-3)) * smoothstep(0.25, 0.38, rgb[:, 0]) * (z[mm] > 0.60)
        tmp = np.zeros((TEX, TEX), np.float32)
        tmp[mm] = w_or
        tmp = smooth_on_island(tmp, mm, 2, passes=2)
        w_or = smoothstep(0.30, 0.60, tmp[mm])
        fix[mm] = np.maximum(fix[mm], w_or)
        sel = np.flatnonzero(mm)[w_or > 0.01]
        det.reshape(-1, 3)[sel] = (0.93, 0.47, 0.18)

    # =====================================================================
    # TROUSERS
    # =====================================================================
    for lk, side in (('leg_R', -1.0), ('leg_L', 1.0)):
        ml_ = m[lk]
        part = part_by_side('leg', side)
        X = smooth_on_island(x, ml_, 8)[ml_]
        Y = smooth_on_island(y, ml_, 8)[ml_]
        Z = smooth_on_island(z, ml_, 8)[ml_]
        phi, r = cyl_angle(X, Y, Z, part)
        r = np.clip(r, 0.04, 0.12)

        def arc(deg):
            return np.radians(deg) * r

        top = np.where(phi < LEG_POCKET_PHI, LEG_KNEE_TOP, LEG_POCKET_TOP[lk])
        zbot = -0.584 + 0.010 * ((phi - 20.0) / 80.0) ** 2
        back_top = -0.405 - 0.013 * smoothstep(150.0, 125.0, np.abs(phi))
        hem_top = LEG_HEM_TOP - 0.012 * np.clip(phi / 60.0, -1.6, 1.6) ** 2
        d_front_sector = np.minimum(arc(phi - LEG_SEAM_IN), arc(LEG_SEAM_OUT - phi))
        d_knee = np.minimum.reduce([d_front_sector, top - Z, Z - zbot])
        d_back = np.minimum(-d_front_sector, back_top - Z)
        d_hem = hem_top - Z
        s_leg = aa(np.maximum.reduce([d_knee, d_back, d_hem]))
        idx_l = np.flatnonzero(ml_)

        if lk == 'leg_L':
            # cargo pocket flap: dark on the product (light on the scan), on the measured flap
            d_flap = np.minimum.reduce([arc(phi - 34.3), arc(131.9 - phi), Z + 0.1885, -0.1305 - Z])
            s_leg = np.maximum(s_leg, aa(d_flap))
            # pocket body overlaps the knee panel top: primary
            d_body = np.minimum.reduce([arc(phi - 31.0), arc(145.0 - phi), Z + 0.338, -0.1885 - Z])
            s_leg = np.minimum(s_leg, 1.0 - aa(d_body))
            # HH workwear print (light grey, orange slash) traced from the photo
            box = (phi > 40) & (phi < 110) & (Z > -0.328) & (Z < -0.243)
            ib = idx_l[box]
            Lb = lum.ravel()[ib]
            rgb = photo.reshape(-1, 3)[ib]
            w_logo = smoothstep(0.46, 0.56, Lb)
            w_or = smoothstep(1.25, 1.6, rgb[:, 0] / np.maximum(rgb[:, 1], 1e-3)) * smoothstep(0.25, 0.35, rgb[:, 0])
            w_all = np.maximum(w_logo, w_or)
            fix.ravel()[ib] = np.maximum(fix.ravel()[ib], w_all)
            det.reshape(-1, 3)[ib] = np.where(w_or[:, None] > 0.5, np.array([0.91, 0.43, 0.16]), np.array([0.80, 0.82, 0.80]))
            rough.ravel()[ib[w_all > 0.5]] = 150
        else:
            # ruler / holster pocket: its dark slanted panel, button and hammer loop
            # are solid dark on the scan photo: take them from there (smoothed)
            # z < -0.035: above, the waistband's shadow reads as dark too
            box = (phi > 30) & (phi < 165) & (Z > -0.30) & (Z < -0.035)
            dk = np.zeros((TEX, TEX), np.float32)
            dk.ravel()[idx_l[box]] = (lum.ravel()[idx_l[box]] < 0.25).astype(np.float32)
            boxm = np.zeros((TEX, TEX), bool)
            boxm.ravel()[idx_l[box]] = True
            dk = smooth_on_island(dk, boxm, 3)
            w_dk = smoothstep(0.35, 0.65, dk.ravel()[idx_l[box]])
            s_box = s_leg[box]
            # keep the knee panel's own paint below the pocket bottom
            # (below -0.30 the photo's dark is the pocket's shadow: knee rule only)
            s_leg[box] = w_dk
        ws.ravel()[idx_l] = s_leg
        wb.ravel()[idx_l] = 0.0

    # =====================================================================
    # Fine seams / stitching from the scan photo (high-pass inside each
    # photo colour class), torso, sleeves and trousers only
    # =====================================================================
    island = valid & (photo.max(-1) > 0.003)   # true island cover (the atlas positions carry a bake margin)
    interior = smoothstep(0.85, 0.99, norm_blur(island.astype(np.float32), np.ones((TEX, TEX), bool), 3))
    for key, dark_t in (('torso', 0.30), ('sleeve_L', 0.30), ('sleeve_R', 0.30), ('leg_L', 0.25), ('leg_R', 0.25)):
        mk = m[key]
        cls = np.where(lum < 0.135, 0, np.where(lum < dark_t, 1, 2))
        mean = np.zeros((TEX, TEX), np.float32)
        purity = np.ones((TEX, TEX), np.float32)
        for c in (0, 1, 2):
            mc = mk & (cls == c)
            if mc.sum() < 100:
                continue
            sm = smooth_on_island(lum, mc, 6)
            mean[mc] = sm[mc]
            pu = smooth_on_island(mc.astype(np.float32), mk, 6)
            purity[mc] = pu[mc]
        ratio = lum[mk] / np.maximum(mean[mk], 1e-3)
        # no high-pass where photo classes mix (the photo's own panel edges,
        # streaky there): the painted edge replaces them
        hp = 1.0 - 0.75 * (1.0 - np.clip(ratio, 0.74, 1.0)) * smoothstep(0.80, 0.97, purity[mk]) * interior[mk]
        seam[mk] = np.minimum(seam[mk], hp)

    # ---------------------------------------------------------------------
    # shell AO, blurred inside the islands only (a plain blur pulls the grey
    # gutter into every island edge and hole: dark rims along the seams)
    ao_img = bpy.data.images.load(os.path.join(V3_DIR, f'{LOOK}-v3-scan-ao.png'), check_existing=False)
    ao_img.colorspace_settings.name = 'Non-Color'
    aw, ah = ao_img.size
    aop = np.empty(aw * ah * 4, np.float32)
    ao_img.pixels.foreach_get(aop)
    bpy.data.images.remove(ao_img)
    ao = aop.reshape(ah, aw, 4)[::-1, :, 0].copy()
    if ao.shape[0] != TEX:
        ao = np.repeat(np.repeat(ao, TEX // ao.shape[0], 0), TEX // ao.shape[1], 1)
    ao = norm_blur(ao, island & (ao > 0.2), 7)       # the raw shell AO has black triangle specks
    ao = (222.0 + np.clip(ao, 0, 1) * 33.0) / 255.0

    def dilate(arr, mask, iters=24):
        """Push island values into the gutter (mip / bilinear bleed)."""
        a = arr.astype(np.float32).copy()
        if a.ndim == 2:
            a = a[..., None]
        known = mask.copy()
        for _ in range(iters):
            acc = np.zeros_like(a)
            n = np.zeros(known.shape, np.float32)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                k = np.roll(known, (dy, dx), (0, 1))
                acc += np.roll(a, (dy, dx), (0, 1)) * k[..., None]
                n += k
            new = (~known) & (n > 0)
            a[new] = acc[new] / n[new][:, None]
            known |= new
        return a[..., 0] if arr.ndim == 2 else a

    garment = m['torso'] | m['sleeve_L'] | m['sleeve_R'] | m['hood'] | m['lining'] | m['leg_L'] | m['leg_R']
    wb = np.clip(wb, 0, 1)
    ws = np.clip(ws, 0, 1) * (1.0 - wb)
    wp = np.clip(1.0 - wb - ws, 0, 1)
    pri = np.where(garment, wp, 1.0)
    tape = np.where(garment, wb, 0.0)
    sec = np.where(garment, ws, 0.0)
    gv = garment & island
    zmap = dilate(np.stack([pri, tape, sec, np.clip(fix, 0, 1)], 2), gv)
    in_rect = np.zeros((TEX, TEX), bool)
    for key in ATLAS_RECTS:
        in_rect |= rect_mask(key, np.ones((TEX, TEX), bool))
    out = ~in_rect | (valid & ~garment)            # other islands: untouched scan
    zmap[out] = (1.0, 0.0, 0.0, 0.0)
    # fixed swatch for the 3D hardware (hardware.py maps its parts here)
    su0, sv0, su1, sv1 = ATLAS_SWATCH
    sw = (slice(int((1 - sv1) * TEX), int((1 - sv0) * TEX)), slice(int(su0 * TEX), int(su1 * TEX)))
    zmap[sw] = (0.0, 0.0, 0.0, 1.0)
    det[sw] = SWATCH_RGB
    fix[sw] = 1.0
    rough[sw] = 120
    su0, sv0, su1, sv1 = ATLAS_SWATCH_KNIT
    sw = (slice(int((1 - sv1) * TEX), int((1 - sv0) * TEX)), slice(int(su0 * TEX), int(su1 * TEX)))
    zmap[sw] = (0.0, 1.0, 0.0, 0.0)
    rough[sw] = 236
    zu = (np.clip(zmap, 0, 1) * 255).round().astype(np.uint8)
    detd = dilate(np.concatenate([det, np.clip(fix, 0, 1)[..., None]], 2), gv)
    detu = (np.clip(detd, 0, 1) * 255).round().astype(np.uint8)
    detu[..., 3] = zu[..., 3]
    save_png(os.path.join(V3_DIR, '_base_zones.png'), zu)
    save_png(os.path.join(V3_DIR, '_base_detail.png'), detu)
    shade = np.where(island, np.clip(seam, 0, 1) * ao, 1.0)
    su = (np.clip(dilate(shade, island), 0, 1) * 255).round().astype(np.uint8)
    save_png(os.path.join(V3_DIR, '_base_seam.png'), np.stack([su, su, su], 2), is_rgb=True)
    rough = dilate(rough.astype(np.float32), gv).round().astype(np.uint8)
    pbr = np.stack([rough, np.zeros_like(rough), np.full_like(rough, 255)], 2)
    save_png(os.path.join(V3_DIR, '_base_pbr.png'), pbr, is_rgb=True)
    print(f'GAERTNER BLUEPRINT in {time.time() - t0:.1f}s -> _base_*.png')


if __name__ == '__main__':
    main()
