"""Elektriker v3 blueprint: FHB ADRIAN Winterjacke + FHB LEO Arbeitshose
(1120 grau-schwarz) painted in 3D scan coordinates from atlas_3d.npz.

  _base_zones.png   RGBA  R primary (grey), G tape, B secondary (black), A fixed detail
  _base_detail.png  RGBA  un-tinted colours of the fixed details (FHB labels)
  _base_seam.png    RGB   seam occlusion (multiplied into shade.png by finish.py)
  _base_pbr.png     RGB   R roughness, G metalness
  anchors.json            UV pixel anchors for the logos finish.py draws

ADRIAN (sobral.ch 384.7083.8495_0, grau-schwarz photo):
  * black (secondary) yoke over chest, shoulders and upper sleeves, its lower
    edge level with the middle of the reflective sleeve bands;
  * grey (primary) hood, collar, lower body, lower sleeves and the storm flap
    along the wearer's left front edge (the scan's own zip keeps its photo);
  * a plain grey reflective band round each upper arm (measured on the scan
    photo: this scan wears an ADRIAN), FHB label on the left upper sleeve;
  * torso lining follows the outer yoke rule by position (the lapels turn
    back and show it), collar / hood inside grey, black knit cuffs.
LEO (384.0147.6215_0): this scan wears a LEO grau-schwarz, so the grey panels
are traced from the baked scan photo (smoothed on the leg islands, then drawn
as anti-aliased signed-distance edges); the waistband is grey.

All edges are anti-aliased signed distances (+-AA metres) as in Strassenbau.
Usage: blender -b --python .../looks/elektriker/blueprint_3d.py -- elektriker
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np

V3_SCRIPTS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, V3_SCRIPTS)
from v3_common import ROOT, load_config  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
LOOK = argv[0] if argv else 'elektriker'
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
CFG = load_config(LOOK)
TEX = 4096
AA = 0.0022

ATLAS_RECTS = {
    'torso':    (0.03, 0.52, 0.47, 0.96),
    'sleeve_L': (0.53, 0.52, 0.73, 0.96),   # +x arm (wearer's left)
    'sleeve_R': (0.77, 0.52, 0.97, 0.96),   # -x arm (wearer's right)
    'hood':     (0.03, 0.28, 0.30, 0.47),
    'lining':   (0.32, 0.28, 0.47, 0.47),
    'leg_L':    (0.53, 0.03, 0.73, 0.47),   # +x leg
    'leg_R':    (0.77, 0.03, 0.97, 0.47),   # -x leg
}


# hardware swatch tiles (keep in sync with hardware.py)
SWATCH_UV = {'black_hw': (0.30, 0.06, 0.34, 0.10)}


def hem_plane_z(x, y):
    """Same planes as looks/elektriker/unwrap.py."""
    cy = np.where(x < 0, CFG['sleeve_hem_cy'][0], CFG['sleeve_hem_cy'][1])
    z_sl = CFG['sleeve_hem_z'] + CFG['sleeve_hem_tilt_y'] * (y - cy)
    z_j = CFG['jacket_hem_z'] + CFG['jacket_hem_tilt_y'] * y
    return np.where(np.abs(x) > CFG['sleeve_min_abs_x'], z_sl, z_j)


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


def rect_mask(key, valid, pad=40):
    # 40 px: faces on the cylinder seams reach ~30 px past the rect, and the
    # atlas bake margin is 20 px; the narrowest gap between rects is 82 px
    u0, v0, u1, v1 = ATLAS_RECTS[key]
    m = np.zeros((TEX, TEX), dtype=bool)
    m[max(0, int(round((1.0 - v1) * TEX)) - pad):min(TEX, int(round((1.0 - v0) * TEX)) + pad),
      max(0, int(round(u0 * TEX)) - pad):min(TEX, int(round(u1 * TEX)) + pad)] = True
    return m & valid


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smin(a, b, k):
    """Polynomial smooth minimum (rounded corner of radius ~k)."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1.0 - h) + a * h - k * h * (1.0 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def collar_distance(ax, zz, yy):
    """Signed distance (m, + inside) of the grey front collar zone: above
    z_cf(|x|) = 0.488 + 0.62 softplus(|x| - 0.045), within |x| < 0.135 and
    in front of y 0.02, corners rounded."""
    t = ax - 0.045
    soft = 0.012 * np.log1p(np.exp(np.clip(t / 0.012, -30.0, 30.0)))
    z_cf = 0.488 + 0.62 * soft
    d = smin(zz - z_cf, 0.135 - ax, 0.015)
    return smin(d, 0.02 - yy, 0.010)


def smooth_on_island(arr, mask, k, passes=3):
    """Normalised box blur of arr over the texels of mask only (Strassenbau)."""
    out = arr.astype(np.float32).copy()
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
    sub[w > 0] = (num / np.maximum(den, 1e-9))[w > 0]
    return out


def load_png(path):
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = 'Non-Color'
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[::-1].copy()


def save_png(path, arr_u8, is_rgb=False):
    h, w = arr_u8.shape[:2]
    buf = np.empty((h, w, 4), dtype=np.float32)
    if is_rgb:
        buf[..., :3] = arr_u8[::-1, :, :3] / 255.0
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


class Paint:
    """Weighted channel painter: w in [0, 1] blends a texel to one zone."""

    def __init__(self):
        self.pri = np.full((TEX, TEX), 1.0, np.float32)
        self.tape = np.zeros((TEX, TEX), np.float32)
        self.sec = np.zeros((TEX, TEX), np.float32)
        self.fix = np.zeros((TEX, TEX), np.float32)
        self.det = np.zeros((TEX, TEX, 4), np.uint8)
        self.seam = np.full((TEX, TEX), 1.0, np.float32)

    def put(self, mask, w, zone):
        """Blend weight w (array over mask texels) of zone into the texels."""
        if not mask.any():
            return
        w = np.clip(w, 0.0, 1.0).astype(np.float32)
        keep = 1.0 - w
        for name in ('pri', 'tape', 'sec'):
            ch = getattr(self, name)
            ch[mask] = ch[mask] * keep + (w if name == zone else 0.0)

    def sdf(self, mask, d, zone, aa=AA):
        """Paint zone where signed distance d >= 0 (metres), +-aa ramp."""
        w = np.clip((d + aa) / (2.0 * aa), 0.0, 1.0)
        hit = w > 0.0
        if hit.any():
            m2 = np.zeros_like(mask)
            m2[mask] = hit
            self.put(m2, w[hit], zone)

    def seam_line(self, mask, d, half=0.0009, depth=0.22):
        """Darken a thin seam where |d| < half (metres), smooth profile."""
        a = np.clip(1.0 - np.abs(d) / half, 0.0, 1.0)
        a = a * a * (3 - 2 * a)
        sub = self.seam[mask]
        self.seam[mask] = np.minimum(sub, 1.0 - depth * a)


def sleeve_frame(x, y, z, side, cl):
    """Angle (deg, 0 front, +90 outer, +-180 back) and radius around a sleeve
    centre line cl (rows z, cx, cy)."""
    cx = np.interp(z, cl[:, 0], cl[:, 1])
    cy = np.interp(z, cl[:, 0], cl[:, 2])
    dx = (x - cx) * side
    dy = -(y - cy)
    return np.degrees(np.arctan2(dx, dy)), np.hypot(dx, dy)


def centre_line(x, y, z, mask, z0, z1, step=0.03):
    zs, cx, cy = [], [], []
    for zz in np.arange(z0, z1, step):
        q = mask & (z >= zz) & (z < zz + step)
        if q.sum() > 200:
            zs.append(zz + step / 2)
            cx.append(0.5 * (np.percentile(x[q], 2) + np.percentile(x[q], 98)))
            cy.append(0.5 * (np.percentile(y[q], 2) + np.percentile(y[q], 98)))
    return np.array([zs, cx, cy], np.float32).T


def make_anchor(x, y, z, m, cl, side, phi_deg, tgt_z):
    """UV pixel anchor (row, col, metres per px along rows / columns) of the
    surface point at angle phi_deg and height tgt_z around centre line cl."""
    phi, r = sleeve_frame(x[m], y[m], z[m], side, cl)
    cand = (np.abs(phi - phi_deg) < 5.0) & (np.abs(z[m] - tgt_z) < 0.004)
    if not cand.any():
        return None
    idx = np.flatnonzero(m)[cand]
    rr, cc = np.unravel_index(idx, (TEX, TEX))
    r0, c0 = float(np.median(rr)), float(np.median(cc))
    R = int(r0), int(c0)
    sub = m[R[0] - 30:R[0] + 30, R[1] - 30:R[1] + 30]
    rr2, cc2 = np.nonzero(sub)
    zz = z[R[0] - 30:R[0] + 30, R[1] - 30:R[1] + 30][sub]
    ph, rad = sleeve_frame(x[R[0] - 30:R[0] + 30, R[1] - 30:R[1] + 30][sub],
                           y[R[0] - 30:R[0] + 30, R[1] - 30:R[1] + 30][sub], zz, side, cl)
    arc = np.radians(ph) * np.median(rad)
    return dict(row=r0, col=c0, m_per_px_row=float(np.polyfit(rr2, zz, 1)[0]),
                m_per_px_col=float(np.polyfit(cc2, arc, 1)[0]))


def main():
    t0 = time.time()
    d = np.load(os.path.join(V3_DIR, 'atlas_3d.npz'))
    pos = upsample_2x(d['pos'].astype(np.float32))
    nrm = upsample_2x(d['nrm'].astype(np.float32))
    nrm /= np.maximum(np.linalg.norm(nrm, axis=2, keepdims=True), 1e-6)
    valid = pos[:, :, 2] > -1.1
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    photo = load_png(os.path.join(V3_DIR, f'{LOOK}-v3-scan-photo.png'))[..., :3]
    lum = photo @ np.array([0.2126, 0.7152, 0.0722], np.float32)

    M = {k: rect_mask(k, valid) for k in ATLAS_RECTS}
    P = Paint()
    anchors = {}

    # ---------------------------------------------------------------- ADRIAN
    jacket = M['torso'] | M['sleeve_L'] | M['sleeve_R'] | M['hood']

    # Reflective sleeve bands, measured on the scan photo: light, unsaturated
    # texels on the upper sleeves. Fit z = a + b cos(phi) + c sin(phi) per
    # sleeve (the band ring is tilted with the arm) and its mean width.
    bands = {}
    sat = photo.max(2) - photo.min(2)
    for key, side in (('sleeve_L', 1.0), ('sleeve_R', -1.0)):
        m = M[key]
        cl = centre_line(x, y, z, m, -0.02, 0.50)
        phi, r = sleeve_frame(x[m], y[m], z[m], side, cl)
        refl = (lum[m] > 0.42) & (sat[m] < 0.10) & (z[m] > 0.20) & (z[m] < 0.50)
        pr, zr = np.radians(phi[refl]), z[m][refl]
        A = np.c_[np.ones_like(pr), np.cos(pr), np.sin(pr)]
        coef = np.linalg.lstsq(A, zr, rcond=None)[0]
        res = zr - A @ coef
        ok = np.abs(res) < 0.03
        coef = np.linalg.lstsq(A[ok], zr[ok], rcond=None)[0]
        res = zr[ok] - A[ok] @ coef
        half = float(np.percentile(np.abs(res), 96))
        bands[key] = dict(cl=cl, side=side, coef=coef.tolist(), half=half)
        print(f'BAND {key}: z = {coef[0]:.3f} + {coef[1]:.3f} cos + {coef[2]:.3f} sin, half width {half * 100:.2f} cm, {refl.sum()} texels')
    half_band = float(np.clip(np.mean([b['half'] for b in bands.values()]), 0.014, 0.022))
    z_yoke = float(np.mean([b['coef'][0] for b in bands.values()]))
    print(f'YOKE line z={z_yoke:.3f}, band half width {half_band * 100:.2f} cm')

    # Hood lying on the back: lower rim z = z0 + k x^2 (config hood_rim);
    # everything above it (|x| < max_abs_x) is hood / collar -> primary.
    hr = CFG['hood_rim']
    # from an island-smoothed position (~6 mm): the draped hood sides are
    # crumpled, the raw z/x cut them into specks
    xs_h, zs_h = x.copy(), z.copy()
    for key in ('torso', 'hood'):
        mk = M[key] & (z > 0.45)
        xs_h[mk] = smooth_on_island(x, mk, 20)[mk]
        zs_h[mk] = smooth_on_island(z, mk, 20)[mk]
    d_hood = np.minimum(zs_h - (hr['z0'] + hr['k'] * xs_h * xs_h), hr['max_abs_x'] - np.abs(xs_h))
    # Front collar: the open collar is crumpled and its cylindrical PaintUV
    # folds over itself above z ~0.5, so any yoke edge drawn through it comes
    # out as black specks (one texel, several surface layers). The whole front
    # collar zone is grey, its edge runs below the folds (QA r2/r3).
    # The edge is one smooth curve, as on the product: level at the placket,
    # rising in a soft knee to the shoulder, with rounded joins (smooth min /
    # max) to the sides and to the hood rim. It is measured on z smoothed only
    # lightly (k 6): the k 20 hood smoothing pulled the folded collar's height
    # down the lapel and left a grey stripe with a stepped corner (r6).
    xc6, zc6 = x.copy(), z.copy()
    for key in ('torso', 'hood'):
        mk = M[key] & (z > 0.40)
        xc6[mk] = smooth_on_island(x, mk, 6)[mk]
        zc6[mk] = smooth_on_island(z, mk, 6)[mk]
    d_collar = collar_distance(np.abs(xc6), zc6, y)
    d_hood = smax(d_hood, d_collar, 0.010)

    # Front opening edges per height (innermost |x| of the outward front
    # torso texels on each side), smoothed over z.
    front = M['torso'] & (y < -0.06) & (nrm[..., 1] < -0.2) & (z > -0.06) & (z < 0.62)
    zs = np.arange(-0.06, 0.62, 0.01)
    edge = {}
    for s in (-1.0, 1.0):
        ex = []
        for zz in zs:
            q = front & (z >= zz) & (z < zz + 0.01) & (s * x > 0.01)
            ex.append(np.percentile(s * x[q], 1.5) if q.sum() > 30 else np.nan)
        ex = np.array(ex)
        good = ~np.isnan(ex)
        ex = np.interp(zs, zs[good], ex[good])
        ex = np.convolve(np.pad(ex, 4, mode='edge'), np.ones(9) / 9, mode='valid')
        edge[s] = ex
        print(f'FRONT EDGE {"+x" if s > 0 else "-x"}: |x| {ex.min():.3f}..{ex.max():.3f}')
    zc = zs + 0.005
    # distance from the front edge along x (front panel is nearly flat)
    # x smoothed on the torso island (~8 mm) so the flap seam runs straight
    xs_f = x.copy()
    mk = M['torso'] & (y < 0.0)
    xs_f[mk] = smooth_on_island(x, mk, 12)[mk]
    from_edge_p = np.where(xs_f > 0, xs_f - np.interp(z, zc, edge[1.0]), 9.0)
    from_edge_n = np.where(xs_f < 0, -xs_f - np.interp(z, zc, edge[-1.0]), 9.0)

    FLAP_W = 0.050          # grey storm flap on the wearer's left (+x) edge
    # The scan's sleeve / torso split wanders between |x| 0.16 and 0.19 at
    # band height (front and back), so a band that stopped at the island
    # border ended in light and black wedges (r6). The band now runs on to
    # the torso and ends on the level line |x| = X_END, just inside the
    # innermost sleeve texel; the yoke line meets the band centre there.
    X_END = 0.155

    # yoke: secondary above z_yoke on the torso, minus hood/collar and flap
    # the hood island also carries the shoulder tops (labels: z > 0.56)
    m_t = M['torso'] | M['hood']
    # near the armholes the yoke line bends to the band centre of the
    # adjacent sleeve (the band ring is tilted): a level line left a black
    # wedge under the band end at the armhole seam
    z_line = np.full(int(m_t.sum()), z_yoke, np.float32)
    xt, yt, ztt = x[m_t], y[m_t], z[m_t]
    for key, b in bands.items():
        sel = (np.sign(xt) == b['side']) & (np.abs(xt) > 0.12)
        phi_t, _ = sleeve_frame(xt[sel], yt[sel], ztt[sel], b['side'], b['cl'])
        pr = np.radians(phi_t)
        zc_t = b['coef'][0] + b['coef'][1] * np.cos(pr) + b['coef'][2] * np.sin(pr)
        t_bl = smoothstep(0.11, X_END, np.abs(xt[sel]))
        z_line[sel] = z_yoke * (1 - t_bl) + zc_t * t_bl
    d_yoke_t = np.minimum.reduce([
        z[m_t] - z_line,
        -d_hood[m_t],
        np.where(y[m_t] < 0, from_edge_p[m_t] - FLAP_W, 1.0),
    ])
    P.sdf(m_t, d_yoke_t, 'sec')
    P.seam_line(m_t, z[m_t] - z_line)
    flap_seam = m_t & (y < -0.04) & (z > -0.07)
    P.seam_line(flap_seam, from_edge_p[flap_seam] - FLAP_W, depth=0.30)

    # hood region on the hood island and on any torso texel above the rim
    for key in ('hood', 'torso'):
        m = M[key]
        P.sdf(m, d_hood[m], 'pri', aa=0.0018)
    rim = jacket & (np.abs(d_hood) < 0.004) & (y > -0.02)
    P.seam_line(rim, d_hood[rim], half=0.0012, depth=0.35)

    # sleeves: black above the band, grey below, band = tape
    for key, b in bands.items():
        m = M[key]
        phi, _ = sleeve_frame(x[m], y[m], z[m], b['side'], b['cl'])
        pr = np.radians(phi)
        zc_b = b['coef'][0] + b['coef'][1] * np.cos(pr) + b['coef'][2] * np.sin(pr)
        dz = z[m] - zc_b
        P.sdf(m, dz, 'sec')                         # above the band centre: yoke
        P.sdf(m, half_band - np.abs(dz), 'tape', aa=0.0012)
        P.seam_line(m, np.abs(dz) - half_band, half=0.0008, depth=0.25)

    # the band continued on the torso / hood islands out of |x| = X_END
    for key, b in bands.items():
        m = m_t & (np.sign(x) == b['side']) & (np.abs(x) > X_END - 0.01) & (z > 0.25) & (z < 0.50)
        if not m.any():
            continue
        phi, _ = sleeve_frame(x[m], y[m], z[m], b['side'], b['cl'])
        pr = np.radians(phi)
        zc_b = b['coef'][0] + b['coef'][1] * np.cos(pr) + b['coef'][2] * np.sin(pr)
        dz = z[m] - zc_b
        d_end = np.abs(x[m]) - X_END
        P.sdf(m, np.minimum(half_band - np.abs(dz), d_end), 'tape', aa=0.0012)
        P.seam_line(m, np.where(d_end > 0, np.abs(dz) - half_band, 1.0), half=0.0008, depth=0.25)
        P.seam_line(m, np.where(np.abs(dz) < half_band, d_end, 1.0), half=0.0008, depth=0.25)

    # FHB label on the wearer's left upper sleeve (outer side, 7.5 cm above
    # the band): anchor for finish.py
    bL = bands['sleeve_L']
    a80 = math.radians(80)
    tgt_z = bL['coef'][0] + bL['coef'][1] * math.cos(a80) + bL['coef'][2] * math.sin(a80) + half_band + 0.075
    a = make_anchor(x, y, z, M['sleeve_L'], bL['cl'], 1.0, 80.0, tgt_z)
    if a:
        anchors['fhb_sleeve'] = a
        print('ANCHOR fhb_sleeve', a)

    # hem: 6 mm darker welt seam above the flat cut, black knit cuff inside
    for key in ('torso', 'sleeve_L', 'sleeve_R'):
        m = M[key]
        dz = z[m] - hem_plane_z(x[m], y[m])
        P.seam_line(m, dz - 0.012, half=0.0008, depth=0.25)

    # lining: torso inside black, collar / hood inside grey, sleeve cuffs
    # black knit; trousers inner waistband (bottom strip) grey
    m_l = M['lining']
    u0, v0, u1, v1 = ATLAS_RECTS['lining']
    rows = np.arange(TEX)[:, None].repeat(TEX, 1)
    v_tex = 1.0 - (rows + 0.5) / TEX
    trousers_lin = m_l & (v_tex < 0.299)
    jacket_lin = m_l & ~trousers_lin
    # only the sleeve-hem lining strip (v 0.30-0.335) is the black knit cuff;
    # torso / collar / hood insides are the grey facing: black there showed as
    # ragged specks along the open front edges and the collar
    cuff_in = jacket_lin & (v_tex > 0.299) & (v_tex < 0.337)
    P.put(cuff_in, np.ones(int(cuff_in.sum())), 'sec')
    # the lapels turn back and show the torso lining (strip v 0.38-0.47) in
    # front of the black yoke (qa_pick r5: lining 1-4 mm in front of the
    # outer at z 0.47-0.52): paint it with the outer's yoke rule by position,
    # so lining and outer agree wherever the lining shows
    tl = jacket_lin & (v_tex > 0.378)
    if tl.any():
        xl = smooth_on_island(x, tl, 12)
        zl = smooth_on_island(z, tl, 12)
        axl = np.abs(xl[tl])
        d_hood_l = smax(
            np.minimum(zl[tl] - (hr['z0'] + hr['k'] * xl[tl] ** 2), hr['max_abs_x'] - axl),
            collar_distance(axl, zl[tl], y[tl]), 0.010)
        fe_p = np.where(xl[tl] > 0, xl[tl] - np.interp(zl[tl], zc, edge[1.0]), 9.0)
        d_yoke_l = np.minimum.reduce([
            zl[tl] - z_yoke, -d_hood_l,
            np.where(y[tl] < 0, fe_p - FLAP_W, 1.0)])
        P.sdf(tl, d_yoke_l, 'sec')

    # ---------------------------------------------------------------- LEO
    for key in ('leg_L', 'leg_R'):
        m = M[key]
        if not m.any():
            continue
        # grey vs black from the scan photo: the grey cloth reads ~0.30-0.45,
        # the glossy black 0.03-0.2 with thin highlight streaks; a smoothed
        # score keeps the panels and drops the streaks.
        g = smoothstep(0.16, 0.30, lum) * (sat < 0.12)
        gs = smooth_on_island(g, m, 10)
        gs = smooth_on_island(gs, m, 10)
        # signed distance in pixels from the 0.5 contour, then metres
        gy, gx = np.gradient(gs)
        gm = np.hypot(gx, gy)
        dpx = (gs - 0.5) / np.maximum(gm, 1e-4)
        # metres per pixel on this island (around the leg)
        rr, cc = np.nonzero(m)
        mpp = 0.6e-3
        dm = np.clip(dpx[m] * mpp, -0.05, 0.05)
        grey = np.zeros_like(m)
        P.put(m, np.ones(int(m.sum())), 'sec')
        P.sdf(m, dm, 'pri')
        P.seam_line(m, dm, half=0.0008, depth=0.28)
        # waistband (top ~4 cm under the jacket) grey
        ztop = np.percentile(z[m], 99.5)
        P.sdf(m, z[m] - (ztop - 0.040), 'pri', aa=0.0015)
        P.seam_line(m, z[m] - (ztop - 0.040), half=0.0008, depth=0.25)
    # FHB label on the LEO left knee pad (front-outer, as in the photo)
    m = M['leg_L']
    cl_l = centre_line(x, y, z, m, -0.8, -0.05)
    a = make_anchor(x, y, z, m, cl_l, 1.0, 40.0, -0.43)
    if a:
        anchors['fhb_leo_shin'] = a
        print('ANCHOR fhb_leo_shin', a)
    # trousers inner waistband grey
    P.put(trousers_lin, np.ones(int(trousers_lin.sum())), 'pri')

    # ---------------------------------------------------------------- save
    u8 = lambda a: (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    # hardware swatch tile (hardware.py pullers): fixed black on every palette
    for (su0, sv0, su1, sv1), col in ((SWATCH_UV['black_hw'], (24, 24, 26, 255)),):
        r0, r1 = int((1.0 - sv1) * TEX), int((1.0 - sv0) * TEX)
        c0, c1 = int(su0 * TEX), int(su1 * TEX)
        for ch in (P.pri, P.tape, P.sec):
            ch[r0:r1, c0:c1] = 0.0
        P.fix[r0:r1, c0:c1] = 1.0
        P.det[r0:r1, c0:c1] = col
    zones = np.stack([u8(P.pri), u8(P.tape), u8(P.sec), u8(P.fix)], axis=2)
    save_png(os.path.join(V3_DIR, '_base_zones.png'), zones)
    save_png(os.path.join(V3_DIR, '_base_detail.png'), P.det)
    s8 = u8(P.seam)
    save_png(os.path.join(V3_DIR, '_base_seam.png'), np.stack([s8, s8, s8], 2), is_rgb=True)
    rough = np.full((TEX, TEX), 222, np.uint8)
    metal = np.zeros((TEX, TEX), np.uint8)
    t = P.tape > 0.5
    rough[t] = 80
    metal[t] = 40
    rough[P.fix > 0.5] = 110
    save_png(os.path.join(V3_DIR, '_base_pbr.png'), np.stack([rough, metal, np.full_like(rough, 255)], 2), is_rgb=True)
    json.dump(anchors, open(os.path.join(V3_DIR, 'anchors.json'), 'w'), indent=1)
    print(f'BLUEPRINT {LOOK} in {time.time() - t0:.1f}s')


if __name__ == '__main__':
    main()
