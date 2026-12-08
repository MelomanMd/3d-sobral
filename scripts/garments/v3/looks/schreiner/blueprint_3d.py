"""Schreiner v3 blueprint: paints the zone / detail / seam / PBR base maps in
3D scan coordinates from the baked position atlas (atlas_3d.npz), the same way
as the Strassenbau look (anti-aliased signed-distance bands, smooth_on_island).

FHB JUSTUS softshell vest, colour names are accent / body (1320 beige-schwarz:
black body, beige panels), so on the vest
  R primary   = accent: side + back panel (one piece around the back, under
                the yoke, above the hem band), chest-zip garage trim
  B secondary = body: front panels, yoke, hood, hem band, armhole binding,
                lining
FHB MAXI Zunft trousers (black): all primary; brass double Zunft fly zips,
leather pull tabs, grey stretch inserts as fixed detail; knee pads, pockets,
flaps and yokes as seams (tonal black-on-black, like the product).

Writes assets-src/schreiner-v3/_base_{zones,detail,seam,pbr}.png and
_logos.json (UV frames for the woven labels drawn by finish.py).

Numbers measured on this scan (assets-src/schreiner-v3/_scratch/meas*.py on
the baked scan photo): side panel front edge phi ~ +-66 deg, back yoke edge
z 0.522 (centre back) .. 0.548 (phi +-140), hem band top z 0.088 (sides) ..
0.104 (back), armhole outline below, chest-zip trim x 0.0415, z 0.405..0.540,
brass zips |x| = 0.068 - 0.125 z, z 0.035..-0.095.
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from v3_common import ROOT  # noqa: E402
from schreiner_common import ATLAS_RECTS, TORSO_YC, vest_hem_z  # noqa: E402

LOOK = 'schreiner'
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
LAYOUT = json.load(open(os.path.join(ROOT, 'assets-src', f'{LOOK}-layout.json')))
TEX = 4096
AA = 0.0022          # +-2.2 mm anti-aliased edge (Strassenbau value)

# armhole outline (phi deg on the +x side, z), measured gaps of the outer
# surface per height, closed and smoothed; mirrored for the -x side
ARMHOLE = [
    (93.0, 0.620), (86.0, 0.602), (79.5, 0.581), (75.0, 0.561), (72.0, 0.540), (69.5, 0.505),
    (70.5, 0.465), (73.5, 0.425), (76.5, 0.385), (81.0, 0.345), (86.5, 0.305), (91.0, 0.282),
    (95.5, 0.272), (99.5, 0.282), (103.0, 0.305), (111.0, 0.345), (117.0, 0.385), (120.0, 0.425),
    (121.5, 0.465), (122.0, 0.505), (118.5, 0.540), (113.5, 0.562), (108.0, 0.582), (100.5, 0.603),
]
ARM_R = 0.172        # torso radius around the armholes (arc length = rad(phi) * R)

COL_ZIP = (30, 30, 32)
COL_ZIP_TOOTH = (58, 58, 62)
COL_SILVER = (150, 152, 156)
COL_BRASS = (186, 152, 74)
COL_BRASS_D = (120, 94, 40)
COL_LEATHER = (34, 28, 25)
COL_STITCH_L = (70, 60, 52)
COL_STRETCH = (66, 66, 69)


def upsample_2x(arr):
    h, w, c = arr.shape
    h_out = np.empty((h, w * 2, c), np.float32)
    h_out[:, 0::2] = arr
    h_out[:, 1:-1:2] = 0.5 * (arr[:, :-1] + arr[:, 1:])
    h_out[:, -1] = arr[:, -1]
    out = np.empty((h * 2, w * 2, c), np.float32)
    out[0::2] = h_out
    out[1:-1:2] = 0.5 * (h_out[:-1] + h_out[1:])
    out[-1] = h_out[-1]
    return out


def rect_mask(key, valid, pad=24):
    u0, v0, u1, v1 = ATLAS_RECTS[key]
    m = np.zeros((TEX, TEX), bool)
    m[max(0, int((1 - v1) * TEX) - pad):min(TEX, int((1 - v0) * TEX) + pad),
      max(0, int(u0 * TEX) - pad):min(TEX, int(u1 * TEX) + pad)] = True
    return m & valid


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smooth_on_island(arr, mask, k, passes=3):
    """Normalised box blur of arr over the texels of mask only (Strassenbau)."""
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


def aa(d, w=AA):
    return np.clip((d + w) / (2.0 * w), 0.0, 1.0)


def chaikin(pts, n=3):
    p = np.asarray(pts, np.float64)
    for _ in range(n):
        q = np.roll(p, -1, 0)
        p = np.stack([0.75 * p + 0.25 * q, 0.25 * p + 0.75 * q], 1).reshape(-1, 2)
    return p


def poly_sdf(px, py, poly):
    """Signed distance (positive inside) of points to a closed polygon."""
    d2 = np.full(px.shape, np.inf)
    inside = np.zeros(px.shape, bool)
    q = np.roll(poly, -1, 0)
    for (ax, ay), (bx, by) in zip(poly, q):
        ex, ey = bx - ax, by - ay
        t = np.clip(((px - ax) * ex + (py - ay) * ey) / (ex * ex + ey * ey + 1e-12), 0, 1)
        dx, dy = px - (ax + t * ex), py - (ay + t * ey)
        d2 = np.minimum(d2, dx * dx + dy * dy)
        cross = ((ay > py) != (by > py)) & (px < ax + (py - ay) * ex / (ey + 1e-12))
        inside ^= cross
    d = np.sqrt(d2)
    return np.where(inside, d, -d)


def save_png(path, arr, rgb=False):
    h, w = arr.shape[:2]
    if arr.ndim == 2:
        arr = np.stack([arr, arr, arr], 2); rgb = True
    buf = np.ones((h, w, 4), np.float32)
    buf[..., :arr.shape[2]] = arr[::-1].astype(np.float32) / 255.0
    img = bpy.data.images.new('_tmp_out', w, h, alpha=not rgb)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(buf.ravel())
    img.filepath_raw = path; img.file_format = 'PNG'
    bpy.context.scene.render.image_settings.color_mode = 'RGB' if rgb else 'RGBA'
    img.save(); bpy.data.images.remove(img)


class Canvas:
    def __init__(self):
        self.pri = np.zeros((TEX, TEX), np.float32)
        self.sec = np.zeros((TEX, TEX), np.float32)
        self.fix = np.zeros((TEX, TEX), np.float32)
        self.det = np.zeros((TEX, TEX, 3), np.float32)
        self.seam = np.ones((TEX, TEX), np.float32)
        self.rough = np.full((TEX, TEX), 217.0, np.float32)

    def set_two(self, idx, w_pri):
        """w_pri share of primary, rest secondary (both fabric)."""
        self.pri.ravel()[idx] = w_pri
        self.sec.ravel()[idx] = 1.0 - w_pri

    def detail(self, idx, w, col):
        f = self.fix.ravel(); d = self.det.reshape(-1, 3)
        keep = w > 0
        idx, w = idx[keep], w[keep]
        c = np.broadcast_to(np.asarray(col, np.float32), (len(idx), 3)) if np.ndim(col) == 1 else col[keep]
        # colour stays un-premultiplied: the shader mixes by zones.a * detail.a
        old = f[idx] > 0
        d[idx] = np.where(old[:, None], d[idx] * (1 - w[:, None]) + c * w[:, None], c)
        f[idx] = np.maximum(f[idx], w)

    def line(self, idx, d, depth=0.22, half=0.0007, soft=0.0006):
        """Seam / stitch shadow along the zero set of the distance d."""
        w = 1.0 - smoothstep(half, half + soft, np.abs(d))
        s = self.seam.ravel()
        s[idx] = np.minimum(s[idx], 1.0 - depth * w)


def main():
    t0 = time.time()
    a = np.load(os.path.join(V3_DIR, 'atlas_3d.npz'))
    pos = upsample_2x(a['pos'].astype(np.float32))
    nrm = upsample_2x(a['nrm'].astype(np.float32))
    nrm /= np.maximum(np.linalg.norm(nrm, axis=2, keepdims=True), 1e-6)
    valid = pos[..., 2] > -1.1
    X, Y, Z = pos[..., 0], pos[..., 1], pos[..., 2]
    cv = Canvas()
    logos = []

    # =================================================================== VEST
    m_t = rect_mask('torso', valid)
    lu0, lv0, lu1, lv1 = ATLAS_RECTS['lining']
    m_lin = rect_mask('lining', valid)
    row = np.arange(TEX)[:, None] * np.ones((1, TEX), np.int32)
    lin_split_row = int((1 - (lv0 + 0.60 * (lv1 - lv0))) * TEX)
    m_lin_v = m_lin & (row < lin_split_row)        # vest part of the lining chart
    m_lin_t = m_lin & ~m_lin_v
    # whole vest: secondary (body colour); lining too (black fleece / mesh)
    cv.sec[m_t | m_lin_v] = 1.0

    # surface-smoothed coordinates (~2 mm): panel edges stable over scan folds
    xs = smooth_on_island(X, m_t, 6); ys = smooth_on_island(Y, m_t, 6); zs = smooth_on_island(Z, m_t, 6)
    it = np.flatnonzero(m_t)
    x, y, z = xs.ravel()[it], ys.ravel()[it], zs.ravel()[it]
    r = np.hypot(x, y - TORSO_YC)
    phi = np.degrees(np.arctan2(x, -(y - TORSO_YC)))
    aphi = np.abs(phi)

    def arc(deg):
        return np.radians(deg) * r

    # --- accent panel (one piece: both sides + back) ------------------------
    phi_front = 65.0 + 3.0 * smoothstep(0.30, 0.52, z)
    z_band = 0.088 + 0.016 * smoothstep(90.0, 150.0, aphi)            # hem band top
    z_yoke = 0.522 + 0.026 * smoothstep(178.0, 140.0, aphi)            # back yoke edge
    d_panel = np.minimum.reduce([arc(aphi - phi_front), z - z_band, z_yoke - z])
    # rounded lower front corner (r 12 mm)
    rc = 0.012
    cx_, cz_ = arc(phi_front) + rc, z_band + rc
    in_corner = (arc(aphi) < cx_) & (z < cz_)
    d_corner = rc - np.hypot(arc(aphi) - cx_, z - cz_)
    d_panel = np.where(in_corner, np.minimum(d_panel, d_corner), d_panel)
    # armhole: black binding 10 mm wide around the measured outline
    poly = chaikin([(math.radians(p) * ARM_R, zz) for p, zz in ARMHOLE], 3)
    d_arm = poly_sdf(np.radians(aphi) * ARM_R, z, poly)                # + inside the hole
    near_arm = (z > 0.22) & (z < 0.68) & (aphi > 55) & (aphi < 135)
    d_bind = np.where(near_arm, -d_arm - 0.010, 1.0)                    # + = outside binding
    # unwrap.py cuts the armholes along one smooth curve: the binding is
    # measured in 3D from that clean cut edge, so it is 10 mm all round
    cutf = os.path.join(V3_DIR, 'armhole_cut.npz')
    if os.path.exists(cutf):
        from mathutils import kdtree
        ep = np.load(cutf)['edge_pts']
        kd_e = kdtree.KDTree(len(ep))
        for k, q in enumerate(ep.tolist()):
            kd_e.insert(q, k)
        kd_e.balance()
        ia = np.flatnonzero((np.abs(x) > 0.08) & (z > 0.18) & (z < 0.72) & (aphi > 45) & (aphi < 145))
        qa = np.stack([x[ia], y[ia], z[ia]], 1)
        de = np.array([kd_e.find(q)[2] for q in qa.tolist()], np.float32)
        d_bind = np.ones_like(d_bind)
        d_bind[ia] = de - 0.010
    d_panel = np.minimum(d_panel, d_bind)
    w_pri = aa(d_panel)
    cv.set_two(it, w_pri)

    # --- lining showing on the side panels ---------------------------------
    # Under the arms the scan shell folds into thin fins; their inner wall is
    # lining by normal but faces the viewer (no outer wall in front of it), so
    # it showed as ragged black scallops on the beige side panel. Lining in the
    # panel body (>= 15 mm off the armhole outline, below the yoke, above the
    # hem band) takes the outer colour blocking of the same angle / height;
    # lining at the openings (armholes, collar, hood, hem) stays black.
    il = np.flatnonzero(m_lin_v)
    xl = smooth_on_island(X, m_lin_v, 6).ravel()[il]
    yl = smooth_on_island(Y, m_lin_v, 6).ravel()[il]
    zl = smooth_on_island(Z, m_lin_v, 6).ravel()[il]
    rl = np.hypot(xl, yl - TORSO_YC)
    al = np.abs(np.degrees(np.arctan2(xl, -(yl - TORSO_YC))))
    pf = 65.0 + 3.0 * smoothstep(0.30, 0.52, zl)
    zb = 0.088 + 0.016 * smoothstep(90.0, 150.0, al)
    zy = 0.522 + 0.026 * smoothstep(178.0, 140.0, al)
    dl = np.minimum.reduce([np.radians(al - pf) * rl, zl - zb, zy - zl])
    dal = poly_sdf(np.radians(al) * ARM_R, zl, poly)
    dl = np.minimum(dl, np.where((zl > 0.22) & (zl < 0.68) & (al > 55) & (al < 135), -dal - 0.010, 1.0))
    body = (dal < -0.015) & (zl < 0.50) & (zl > zb + 0.010) & (al > 45) & (al < 150)
    cv.set_two(il[body], aa(dl[body]))
    print(f'  side-panel lining texels in outer colours: {int(body.sum())} of {len(il)}')

    # seams: panel edges (tonal stitch line 2.5 mm inside the panel), hem band,
    # armhole binding, front yoke
    cv.line(it, d_panel, depth=0.30, half=0.0006)
    cv.line(it, d_panel - 0.0025, depth=0.14, half=0.0003)
    cv.line(it, z - z_band, depth=0.25)                                  # hem band seam all round
    cv.line(it, d_bind, depth=0.28)                                      # binding seam
    hem = np.array([vest_hem_z(q) for q in np.linspace(-180, 180, 721)])
    z_hem = np.interp(phi, np.linspace(-180, 180, 721), hem)
    cv.line(it, z - (z_hem + 0.008), depth=0.16, half=0.0003)            # hem topstitch
    front = (aphi < 75) & (y < 0)
    z_fyoke = 0.545 + 0.020 * smoothstep(20.0, 72.0, aphi)
    cv.line(it[front], (z - z_fyoke)[front], depth=0.30)
    cv.line(it[front], (z - z_fyoke + 0.0025)[front], depth=0.14, half=0.0003)
    cv.line(it, z - z_yoke + 0.0025, depth=0.14, half=0.0003)

    # --- centre front zip (full length) -------------------------------------
    fz = (y < -0.04) & (np.abs(x) < 0.02)
    d_zip = 0.0030 - np.abs(x)
    w = aa(d_zip, 0.0006) * fz * (z > z_hem + 0.002)
    tooth = ((z * 1000.0) % 2.4) < 1.2
    col = np.where(((np.abs(x) < 0.0012) & tooth)[:, None], COL_ZIP_TOOTH, COL_ZIP).astype(np.float32)
    cv.detail(it, w, col)
    cv.line(it[fz], (np.abs(x) - 0.0034)[fz], depth=0.35, half=0.0005)
    cv.line(it[fz], (np.abs(x) - 0.0062)[fz], depth=0.14, half=0.0003)
    # zip slider + puller under the collar (silver)
    d_pull = np.minimum.reduce([0.0035 - np.abs(x - 0.0005), z - 0.586, 0.616 - z])
    cv.detail(it, aa(d_pull, 0.0005) * fz, COL_SILVER)
    cv.line(it[fz], d_pull[fz], depth=0.35, half=0.0004)

    # --- chest zip pocket (wearer's left) with accent zip garage ------------
    cz = (y < -0.03) & (x > 0.0) & (x < 0.09) & (z > 0.37) & (z < 0.58)
    def rrect(cx0, z0, z1, hw, rr):
        qx = np.abs(x - cx0) - (hw - rr)
        qz = np.abs(z - 0.5 * (z0 + z1)) - (0.5 * (z1 - z0) - rr)
        out = np.hypot(np.maximum(qx, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(qx, qz), 0)
        return rr - out                                                 # + inside
    d_trim = rrect(0.0415, 0.405, 0.540, 0.0080, 0.0055)
    sel = cz & (d_trim > -AA)
    cv.set_two(it[sel], np.maximum(cv.pri.ravel()[it[sel]], aa(d_trim[sel])))
    cv.line(it[cz], d_trim[cz], depth=0.30)
    cv.line(it[cz], d_trim[cz] - 0.0018, depth=0.14, half=0.0003)
    d_czip = rrect(0.0415, 0.414, 0.531, 0.0024, 0.0020)
    toothc = ((z * 1000.0) % 2.0) < 1.0
    colc = np.where(((np.abs(x - 0.0415) < 0.0010) & toothc)[:, None], COL_ZIP_TOOTH, COL_ZIP).astype(np.float32)
    cv.detail(it, aa(d_czip, 0.0005) * cz, colc)
    d_cpull = rrect(0.0415, 0.503, 0.533, 0.0021, 0.0012)
    cv.detail(it, aa(d_cpull, 0.0004) * cz, COL_SILVER)
    # patch pocket under the zip (tonal seam)
    pk = (y < -0.03) & (x > 0.005) & (x < 0.125) & (z > 0.36) & (z < 0.43)
    z_pk = 0.392 + 0.10 * np.maximum(x - 0.02, 0) * 0.15
    d_pk = np.minimum.reduce([z - z_pk, x - 0.020, 0.112 - x, 0.405 - z])
    cv.line(it[pk], np.where(z < 0.405, np.minimum(z - z_pk, x - 0.020), 1.0)[pk], depth=0.26)

    # --- hand pocket zips on the front panel edge ---------------------------
    for sgn in (-1, 1):
        sd = (sgn * phi > 50) & (sgn * phi < 80) & (z > 0.20) & (z < 0.36)
        dd = arc(sgn * phi - (phi_front - 1.3))                         # 1.3 deg inside the front panel
        d_hz = np.minimum.reduce([0.0022 - np.abs(dd), z - 0.235, 0.330 - z])
        cv.detail(it, aa(d_hz, 0.0005) * sd, COL_ZIP)
        cv.line(it[sd], np.where((z > 0.235) & (z < 0.33), np.abs(dd) - 0.0028, 1.0)[sd], depth=0.32, half=0.0005)
        # FHB puller tab hanging below the zip end
        d_tab = np.minimum.reduce([0.0032 - np.abs(dd), z - 0.207, 0.238 - z])
        cv.detail(it, aa(d_tab, 0.0004) * sd, (24, 24, 26))
        k = np.flatnonzero(sd & (np.abs(dd) < 0.0006) & (np.abs(z - 0.221) < 0.0008))
        if len(k):
            logos.append({'name': f'hand_tab_{sgn}', 'text': 'FHB', 'p': [float(x[k].mean()), float(y[k].mean()), 0.221],
                          'w': 0.0055, 'h': 0.024, 'rot90': True, 'bg': None, 'fg': [230, 230, 230]})

    # --- back woven label in the yoke seam (wearer's right) -----------------
    logos.append({'name': 'back_label', 'text': 'FHB', 'phi': -140.0, 'z': 0.5475, 'w': 0.036, 'h': 0.011,
                  'bg': [22, 22, 24], 'fg': [236, 236, 236], 'chart': 'torso'})

    # ================================================================ TROUSERS
    cv.pri[rect_mask('leg_negX', valid) | rect_mask('leg_posX', valid) | m_lin_t] = 1.0
    for name, sgn in (('leg_negX', -1), ('leg_posX', 1)):
        m = rect_mask(name, valid)
        L = LAYOUT[name]
        xl = smooth_on_island(X, m, 5); yl = smooth_on_island(Y, m, 5); zl = smooth_on_island(Z, m, 5)
        il = np.flatnonzero(m)
        x, y, z = xl.ravel()[il], yl.ravel()[il], zl.ravel()[il]
        cx = np.interp(z, L['centre_z'], L['centre_x']); cy = np.interp(z, L['centre_z'], L['centre_y'])
        dx, dy = x - cx, y - cy
        rl = np.hypot(dx, dy)
        ph = np.degrees(np.arctan2(dx, -dy))       # 0 front, +90 = +x
        po = sgn * ph                               # + = outer side of this leg
        apo = np.abs(po)

        def arcl(deg):
            return np.radians(deg) * rl

        # --- brass Zunft zip + leather pull tab -----------------------------
        zx = sgn * (0.068 - 0.125 * z)              # zip centre line x(z)
        fr = (y < -0.06) & (z > -0.14) & (z < 0.05)
        dzx = x - zx
        d_z = np.minimum.reduce([0.0034 - np.abs(dzx), 0.040 - z, z + 0.095])
        teeth = (((z * 1000.0) % 1.8) < 0.9) ^ (dzx > 0)
        colb = np.where(((np.abs(dzx) < 0.0026) & teeth)[:, None], COL_BRASS, COL_BRASS_D).astype(np.float32)
        colb = np.where((np.abs(dzx) < 0.0026)[:, None], colb, np.float32(COL_ZIP))
        cv.detail(il, aa(d_z, 0.0005) * fr, colb)
        cv.line(il[fr], np.where((z < 0.04) & (z > -0.095), np.abs(dzx) - 0.0040, 1.0)[fr], depth=0.30, half=0.0005)
        cv.line(il[fr], np.where((z < 0.04) & (z > -0.095), np.abs(dzx) - 0.0105, 1.0)[fr], depth=0.16, half=0.0003)
        # slider (brass) at the bottom of the zip
        d_sl = np.minimum.reduce([0.0030 - np.abs(dzx), z + 0.102, -0.088 - z])
        cv.detail(il, aa(d_sl, 0.0004) * fr, COL_BRASS)
        # shield-shaped leather tab under the slider
        tz0, tz1 = -0.128, -0.101
        half_w = 0.0085 * np.clip((z - tz0) / 0.008, 0.0, 1.0) ** 0.5
        d_tab = np.minimum.reduce([half_w - np.abs(dzx), z - tz0, tz1 - z])
        w_tab = aa(d_tab, 0.0005) * fr
        coll = np.where((np.abs(d_tab - 0.0016) < 0.00035)[:, None] & (((z * 1000) % 1.6) < 0.9)[:, None],
                        COL_STITCH_L, COL_LEATHER).astype(np.float32)
        cv.detail(il, w_tab, coll)
        cv.line(il[fr], d_tab[fr], depth=0.35, half=0.0004)

        # --- front thigh seam from the zip end out to the hip ----------------
        tz = (y < 0) & (z > -0.24) & (z < -0.02) & (apo < 100)
        z_ts = -0.150 + 0.0011 * np.maximum(po, -30) - 0.000004 * po * po
        cv.line(il[tz], (z - z_ts)[tz], depth=0.24)
        cv.line(il[tz], (z - z_ts - 0.003)[tz], depth=0.12, half=0.0003)

        # --- knee pad pockets (front, wrapping to the sides) -----------------
        kz_top, kz_bot = -0.410, -0.640
        z_kb = kz_bot + 0.020 * (apo / 90.0) ** 2              # bottom rises at the sides
        d_knee = np.minimum.reduce([kz_top - z, z - z_kb, arcl(88.0 - apo)])
        kn = (z > -0.70) & (z < -0.38)
        wk = aa(d_knee, 0.0015) * kn
        cv.seam.ravel()[il] *= (1.0 - 0.06 * wk)                 # Cordura reads a touch darker
        cv.rough.ravel()[il] = cv.rough.ravel()[il] * (1 - wk) + 236.0 * wk
        cv.line(il[kn], d_knee[kn], depth=0.30)
        cv.line(il[kn], d_knee[kn] - 0.003, depth=0.14, half=0.0003)
        cv.line(il[kn], np.where(apo < 86, z - (kz_top - 0.022), 1.0)[kn], depth=0.22)   # pocket opening
        if sgn > 0:
            logos.append({'name': 'knee_label', 'text': 'FHB', 'leg': name, 'po': 52.0, 'z': -0.448,
                          'w': 0.016, 'h': 0.008, 'bg': [20, 20, 22], 'fg': [232, 232, 232], 'sgn': sgn})

        # --- outer thigh pockets: cargo with flap (right leg), phone pocket (left)
        if sgn < 0:
            pz0, pz1, pa0, pa1 = -0.375, -0.205, 62.0, 118.0
        else:
            pz0, pz1, pa0, pa1 = -0.345, -0.235, 66.0, 112.0
        op = (po > pa0 - 12) & (po < pa1 + 12) & (z > pz0 - 0.02) & (z < pz1 + 0.04)
        d_pocket = np.minimum.reduce([z - pz0, pz1 - z, arcl(po - pa0), arcl(pa1 - po)])
        cv.line(il[op], d_pocket[op], depth=0.32)
        cv.line(il[op], d_pocket[op] - 0.003, depth=0.14, half=0.0003)
        fz1 = pz1 + 0.010
        d_flap = np.minimum.reduce([z - (pz1 - 0.038), fz1 - z, arcl(po - pa0 + 2), arcl(pa1 + 2 - po)])
        cv.line(il[op], d_flap[op], depth=0.40, half=0.0007)
        under = op & (d_flap < 0) & (d_flap > -0.004) & (z < pz1 - 0.030)
        cv.seam.ravel()[il[under]] *= (0.80 + 0.20 * np.clip(-d_flap[under] / 0.004, 0, 1))
        cv.line(il[op], d_flap[op] - 0.003, depth=0.14, half=0.0003)
        if sgn < 0:
            logos.append({'name': 'cargo_label', 'text': 'FHB', 'leg': name, 'po': 0.5 * (pa0 + pa1), 'z': pz1 - 0.019,
                          'w': 0.016, 'h': 0.007, 'bg': [20, 20, 22], 'fg': [232, 232, 232], 'sgn': sgn})

        # --- back pockets + back yoke ---------------------------------------
        bk = (y > 0) & (z > -0.24) & (z < 0.05)
        bc = -sgn * 160.0 * 0 + 180.0                      # back centre of the leg
        pb = np.where(po < 0, po + 360.0, po)               # 0..360, 180 = back
        d_bp = np.minimum.reduce([z + 0.205, -0.070 - z, arcl(pb - 152.0), arcl(214.0 - pb)])
        cv.line(il[bk], d_bp[bk], depth=0.30)
        cv.line(il[bk], d_bp[bk] - 0.003, depth=0.14, half=0.0003)
        cv.line(il[bk], np.where((pb > 150) & (pb < 216), z + 0.092, 1.0)[bk], depth=0.30)  # flap edge
        z_byoke = -0.035 - 0.030 * smoothstep(240.0, 180.0, pb)
        cv.line(il[bk], np.where(pb > 120, z - z_byoke, 1.0)[bk], depth=0.26)
        # grey stretch insert at the back hip (MAXI side view): a V-shaped
        # panel under the waistband, ~45 mm wide at the top, pointed below.
        # Soft 4 mm grid (no fine rib: that shimmered as moire on screen).
        hw_st = 0.006 + 0.016 * smoothstep(-0.090, 0.0, z)
        d_st = np.minimum.reduce([hw_st - np.abs(arcl(pb - 130.0)), z + 0.092, 0.05 - z])
        st = (z > -0.12) & (pb > 105) & (pb < 160)
        gu, gv = arcl(pb - 130.0) * 1000.0 / 4.0, z * 1000.0 / 4.0
        g = 0.5 + 0.5 * np.cos(2 * np.pi * gu) * np.cos(2 * np.pi * gv)
        cols = (np.float32((54, 54, 57))[None, :] * (1 - g[:, None]) + np.float32((74, 74, 78))[None, :] * g[:, None]).astype(np.float32)
        cv.detail(il, aa(d_st, 0.0008) * st, cols)
        cv.line(il[st], d_st[st], depth=0.28)

        # side seam (outer) and inseam
        for pa, z_lo, z_hi in ((100.0, -0.86, -0.02), (-95.0, -0.86, -0.13)):
            sm = (np.abs(po - pa) < 12) & (z > z_lo) & (z < z_hi)
            cv.line(il[sm], arcl(po - pa)[sm], depth=0.22)
            cv.line(il[sm], arcl(po - pa)[sm] - 0.003, depth=0.10, half=0.0003)
        # hem topstitch
        cv.line(il, z - (np.interp(apo, [0, 30, 80, 180], [-0.862, -0.862, -0.884, -0.884]) + 0.012), depth=0.14, half=0.0003)

    # ======================================================= logo UV frames
    pos_flat = pos.reshape(-1, 3); m_any = valid.ravel()

    def nearest_texel(p, mask_flat):
        idx = np.flatnonzero(mask_flat)
        d = np.sum((pos_flat[idx] - np.asarray(p, np.float32)) ** 2, 1)
        k = idx[np.argmin(d)]
        return k, float(np.sqrt(d.min()))

    out_logos = []
    for lg in logos:
        if 'phi' in lg:
            ph_r = math.radians(lg['phi'])
            # outermost torso texel along that angle and height
            sel = m_t.ravel() & (np.abs(pos_flat[:, 2] - lg['z']) < 0.002)
            idx = np.flatnonzero(sel)
            ang = np.arctan2(pos_flat[idx, 0], -(pos_flat[idx, 1] - TORSO_YC))
            idx = idx[np.abs(((ang - ph_r + math.pi) % (2 * math.pi)) - math.pi) < 0.02]
            rr = np.hypot(pos_flat[idx, 0], pos_flat[idx, 1] - TORSO_YC)
            P = pos_flat[idx[np.argmax(rr)]]
            chart = m_t.ravel()
        elif 'leg' in lg:
            L = LAYOUT[lg['leg']]
            cx = np.interp(lg['z'], L['centre_z'], L['centre_x']); cy = np.interp(lg['z'], L['centre_z'], L['centre_y'])
            ph_r = math.radians(lg['sgn'] * lg['po'])
            chart = rect_mask(lg['leg'], valid).ravel()
            sel = chart & (np.abs(pos_flat[:, 2] - lg['z']) < 0.002)
            idx = np.flatnonzero(sel)
            ang = np.arctan2(pos_flat[idx, 0] - cx, -(pos_flat[idx, 1] - cy))
            idx = idx[np.abs(((ang - ph_r + math.pi) % (2 * math.pi)) - math.pi) < 0.03]
            rr = np.hypot(pos_flat[idx, 0] - cx, pos_flat[idx, 1] - cy)
            P = pos_flat[idx[np.argmax(rr)]]
        else:
            P = np.asarray(lg['p'], np.float32)
            chart = m_t.ravel()
        k0, _ = nearest_texel(P, chart)
        n = nrm.reshape(-1, 3)[k0]
        up = np.array([0, 0, 1.0]); n_h = n - up * n.dot(up); n_h /= max(np.linalg.norm(n_h), 1e-6)
        right = np.cross(-n_h, up)                     # viewer's right, looking at the surface
        k_r, _ = nearest_texel(P + right * 0.01, chart)
        k_u, _ = nearest_texel(P + up * 0.01, chart)
        def uvpx(k):
            return np.array([k % TEX, k // TEX], np.float64)
        o = uvpx(k0)
        out_logos.append({**{kk: vv for kk, vv in lg.items() if kk not in ('p',)},
                          'px': o.tolist(), 'right_px_per_m': ((uvpx(k_r) - o) / 0.01).tolist(),
                          'up_px_per_m': ((uvpx(k_u) - o) / 0.01).tolist()})
    json.dump(out_logos, open(os.path.join(V3_DIR, '_logos.json'), 'w'), indent=1)

    # ================================================================== save
    u8 = lambda a_: np.clip(np.round(a_ * 255.0), 0, 255).astype(np.uint8)
    zones = np.stack([u8(cv.pri), np.zeros((TEX, TEX), np.uint8), u8(cv.sec), u8(cv.fix)], 2)
    save_png(os.path.join(V3_DIR, '_base_zones.png'), zones)
    det = np.concatenate([np.clip(cv.det, 0, 255).astype(np.uint8), u8(cv.fix)[..., None]], 2)
    save_png(os.path.join(V3_DIR, '_base_detail.png'), det)
    save_png(os.path.join(V3_DIR, '_base_seam.png'), u8(cv.seam))
    rough = cv.rough.copy()
    rough[cv.fix > 0.5] = 120.0                                   # zips / tabs / labels a bit glossier
    metal = np.zeros((TEX, TEX), np.float32)
    brassish = (cv.fix > 0.5) & (cv.det[..., 0] > 110)
    metal[brassish] = 180.0; rough[brassish] = 80.0
    pbr = np.stack([np.clip(rough, 0, 255).astype(np.uint8), metal.astype(np.uint8), np.full((TEX, TEX), 255, np.uint8)], 2)
    save_png(os.path.join(V3_DIR, '_base_pbr.png'), pbr, rgb=True)
    print(f'3D BLUEPRINT ({LOOK}) in {time.time() - t0:.1f}s, logos {len(out_logos)}')


if __name__ == '__main__':
    main()
