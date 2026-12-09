"""Garment pipeline v3, step 3a: generate exact 3D-projected 4K base maps
using atlas_3d.npz (3D world XYZ + normals on PaintUV).

Produces lossless intermediate 4K buffers in assets-src/strassenbau-v3/:
  _base_zones.png    RGBA (R=primary, G=tape, B=secondary, A=fixed_mask)
  _base_detail.png   RGBA (un-tinted zippers / fine contrast lines)
  _base_seam.png     L (seam occlusion & fine stitching shadow)
  _base_pbr.png      RGB (R=roughness, G=metalness, B=255)

Followed by author_blueprint_strassenbau.py (PIL) which adds crisp SYNQ/Q
vector badges, hardware swatch tiles, smoothed scan-AO, twill normal map,
and overlay diagnostics.

Usage:
    blender -b --python scripts/garments/v3/author_blueprint_3d.py
"""
import math
import os
import sys
import time
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from v3_common import ROOT  # noqa: E402
V3_DIR = os.path.join(ROOT, 'assets-src', 'strassenbau-v3')
TEX = 4096
from v3_common import load_config  # noqa: E402
_CFG = load_config('strassenbau')
JACKET_HEM_Z = _CFG['jacket_hem_z']   # = unwrap_panel_shells.JACKET_HEM_Z
# where a z of the original (unstretched) jacket ended up after jacket_hem_extend
_EXT = _CFG.get('jacket_hem_extend')
def hem_z(z0):
    if not _EXT or z0 >= _EXT['pivot_z']:
        return z0
    p, s = _EXT['pivot_z'], _EXT['source_z']
    return p - (p - z0) * (p - JACKET_HEM_Z) / (p - s)

ATLAS_RECTS = {
    'torso':    (0.03, 0.52, 0.47, 0.96),
    'sleeve_L': (0.53, 0.52, 0.73, 0.96),
    'sleeve_R': (0.77, 0.52, 0.97, 0.96),
    'hood':     (0.03, 0.28, 0.30, 0.47),
    'lining':   (0.32, 0.28, 0.47, 0.47),
    'leg_L':    (0.53, 0.03, 0.73, 0.47),
    'leg_R':    (0.77, 0.03, 0.97, 0.47),
}

# Measured 3D centerlines (z, cx, cy) from strassenbau-v3.blend
SLEEVE_L_CL = np.array([
    [-0.10, 0.254, -0.058],
    [-0.066, 0.250, -0.048],
    [0.014, 0.240, -0.030],
    [0.093, 0.248,  0.001],
    [0.173, 0.249,  0.024],
    [0.252, 0.246,  0.034],
    [0.331, 0.245,  0.040],
    [0.411, 0.232,  0.042],
    [0.490, 0.209,  0.036],
    [0.540, 0.195,  0.032],
], dtype=np.float32)

SLEEVE_R_CL = np.array([
    [-0.10, -0.254, -0.062],
    [-0.057, -0.249, -0.052],
    [0.020, -0.242, -0.027],
    [0.097, -0.246,  0.004],
    [0.174, -0.245,  0.027],
    [0.251, -0.240,  0.035],
    [0.329, -0.244,  0.042],
    [0.406, -0.233,  0.045],
    [0.483, -0.213,  0.035],
    [0.540, -0.195,  0.032],
], dtype=np.float32)

LEG_L_CL = np.array([
    [-0.86, 0.150, 0.044],
    [-0.822, 0.149, 0.045],
    [-0.709, 0.144, 0.051],
    [-0.596, 0.141, 0.048],
    [-0.484, 0.134, 0.029],
    [-0.371, 0.123, 0.008],
    [-0.258, 0.113, 0.005],
    [-0.146, 0.104, -0.001],
    [-0.020, 0.095, -0.015],
], dtype=np.float32)

LEG_R_CL = np.array([
    [-0.86, -0.150, 0.045],
    [-0.821, -0.149, 0.046],
    [-0.709, -0.144, 0.051],
    [-0.596, -0.141, 0.049],
    [-0.484, -0.134, 0.029],
    [-0.372, -0.123, 0.008],
    [-0.260, -0.116, 0.004],
    [-0.147, -0.106, -0.000],
    [-0.020, -0.098, -0.015],
], dtype=np.float32)

# Single-period Sioen geometric Y-spoke mosaic cuts in normalized (u in [0..1], v in [0..1])
# Extended by -1 / +1 wrap segments near u=0/1 so periodicity is seamless.
SIOEN_SEGS = [
    (-0.14, 1.00,  0.00, 0.00),
    ( 0.00, 0.00,  0.15, 1.00),
    ( 0.15, 1.00,  0.30, 0.00),
    ( 0.36, 0.00,  0.46, 0.52),
    ( 0.46, 0.52,  0.31, 1.00),
    ( 0.46, 0.52,  0.74, 0.52),
    ( 0.74, 0.52,  0.60, 0.00),
    ( 0.74, 0.52,  0.86, 1.00),
    ( 0.86, 1.00,  1.00, 0.00),
    ( 1.00, 0.00,  1.15, 1.00),
]


def upsample_2x(arr):
    """Fast bilinear 2x upsample for HxWxC float32 array -> 2H x 2W x C."""
    h, w, c = arr.shape
    # Horizontal lerp
    h_out = np.empty((h, w * 2, c), dtype=np.float32)
    h_out[:, 0::2, :] = arr
    h_out[:, 1:-1:2, :] = 0.5 * (arr[:, :-1, :] + arr[:, 1:, :])
    h_out[:, -1, :] = arr[:, -1, :]
    # Vertical lerp
    out = np.empty((h * 2, w * 2, c), dtype=np.float32)
    out[0::2, :, :] = h_out
    out[1:-1:2, :, :] = 0.5 * (h_out[:-1, :, :] + h_out[1:, :, :])
    out[-1, :, :] = h_out[-1, :, :]
    return out


def rect_mask(key, valid):
    u0, v0, u1, v1 = ATLAS_RECTS[key]
    m = np.zeros((TEX, TEX), dtype=bool)
    x0 = max(0, int(round(u0 * TEX)) - 24)
    x1 = min(TEX, int(round(u1 * TEX)) + 24)
    y0 = max(0, int(round((1.0 - v1) * TEX)) - 24)
    y1 = min(TEX, int(round((1.0 - v0) * TEX)) + 24)
    m[y0:y1, x0:x1] = True
    return m & valid


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smooth_on_island(arr, mask, k, passes=3):
    """Normalised box blur (passes x (2k+1) texels ~ gaussian) of arr over
    the texels of mask only, inside the mask's bounding box."""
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


def sioen_mosaic_cuts(s_cm, t_cm, p_cm=11.4, w_cm=5.2, half_cut_cm=0.115):
    """Return True where pixels inside a reflective band lie on hairline Sioen mosaic cuts.
    Vectorized Euclidean point-to-segment distance in physical cm (zero distortion).
    """
    ux = ((s_cm / p_cm) % 1.0) * p_cm
    vy = (t_cm / w_cm) * w_cm
    min_d2 = np.full_like(ux, 1e9, dtype=np.float32)
    for u0, v0, u1, v1 in SIOEN_SEGS:
        ax, ay = u0 * p_cm, v0 * w_cm
        bx, by = u1 * p_cm, v1 * w_cm
        abx, aby = bx - ax, by - ay
        ab2 = abx * abx + aby * aby
        proj = np.clip(((ux - ax) * abx + (vy - ay) * aby) / ab2, 0.0, 1.0)
        dx = ux - (ax + proj * abx)
        dy = vy - (ay + proj * aby)
        d2 = dx * dx + dy * dy
        min_d2 = np.minimum(min_d2, d2)
    return min_d2 < (half_cut_cm * half_cut_cm)


def paint_band(mask, s_cm, t_cm, w_cm, tape, pri, sec=None, p_cm=11.4):
    """Paint reflective tape with Sioen mosaic hairline cuts onto band region."""
    in_b = mask & (t_cm >= 0.0) & (t_cm <= w_cm)
    if not in_b.any():
        return
    cuts = sioen_mosaic_cuts(s_cm[in_b], t_cm[in_b], p_cm=p_cm, w_cm=w_cm, half_cut_cm=0.115)
    # Keep tiny continuous 1mm border? Sioen cuts reach band edge cleanly -> 100% authentic.
    is_t = ~cuts
    t_vals = np.where(is_t, 255, 0).astype(np.uint8)
    p_vals = np.where(is_t, 0, 255).astype(np.uint8)
    tape[in_b] = t_vals
    pri[in_b] = p_vals
    if sec is not None:
        sec[in_b] = 0


def save_png(path, rgba_u8, is_rgb=False):
    """Save (H, W, 4) or (H, W, 3) uint8 numpy array (row 0 = top) to PNG via Blender."""
    h, w = rgba_u8.shape[:2]
    if is_rgb:
        buf = np.empty((h, w, 4), dtype=np.float32)
        buf[:, :, :3] = rgba_u8[::-1, :, :] * (1.0 / 255.0)
        buf[:, :, 3] = 1.0
    else:
        buf = (rgba_u8[::-1, :, :].astype(np.float32)) * (1.0 / 255.0)
    img = bpy.data.images.new('_tmp_out', width=w, height=h, alpha=(not is_rgb))
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(buf.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    bpy.context.scene.render.image_settings.color_mode = 'RGB' if is_rgb else 'RGBA'
    bpy.context.scene.render.image_settings.color_depth = '8'
    img.save()
    bpy.data.images.remove(img)


def main():
    t0 = time.time()
    d = np.load(os.path.join(V3_DIR, 'atlas_3d.npz'))
    pos_2k = d['pos'].astype(np.float32)
    nrm_2k = d['nrm'].astype(np.float32)

    pos = upsample_2x(pos_2k)
    nrm = upsample_2x(nrm_2k)
    # Re-normalize normals
    nl = np.linalg.norm(nrm, axis=2, keepdims=True)
    nrm = np.where(nl > 1e-4, nrm / np.maximum(nl, 1e-6), 0.0)
    valid = pos[:, :, 2] > -1.1

    x = pos[:, :, 0]
    y = pos[:, :, 1]
    z = pos[:, :, 2]

    m_torso = rect_mask('torso', valid)
    m_sl    = rect_mask('sleeve_L', valid)
    m_sr    = rect_mask('sleeve_R', valid)
    m_hood  = rect_mask('hood', valid)
    m_lin   = rect_mask('lining', valid)
    m_legl  = rect_mask('leg_L', valid)
    m_legr  = rect_mask('leg_R', valid)

    # Output channels (uint8)
    pri = np.full((TEX, TEX), 255, dtype=np.uint8)
    tape = np.zeros((TEX, TEX), dtype=np.uint8)
    sec = np.zeros((TEX, TEX), dtype=np.uint8)
    fix = np.zeros((TEX, TEX), dtype=np.uint8)
    det = np.zeros((TEX, TEX, 4), dtype=np.uint8)
    seam = np.full((TEX, TEX), 255, dtype=np.uint8)

    # =========================================================================
    # 1. QRUX JACKET TORSO (m_torso)
    # =========================================================================
    # Torso elliptical circumference (~105cm -> 9 seamless repeats of 11.67cm = ~4.5 across back, matching qrux-back.png!)
    phi_t = np.arctan2(x[m_torso], -(y[m_torso] - 0.015))
    s_cm_t = np.zeros((TEX, TEX), dtype=np.float32)
    s_cm_t[m_torso] = (phi_t + math.pi) * (105.0 / (2.0 * math.pi))
    p_torso = 105.0 / 9.0

    # 1a. Torso Hem Band: raised slightly to z=0.062 +/- 0.026 so ~5cm yellow hem skirt shows underneath (qrux-front/back)
    t_hem = (z - hem_z(0.062 - 0.026)) * 100.0
    paint_band(m_torso, s_cm_t, t_hem, 5.2, tape, pri, sec, p_cm=p_torso)

    # 1b. Torso Chest/Back Band: back z=0.232, pronounced V-arch upward on front y<0 to z=0.302 (qrux-front/34a)
    z_c_chest = 0.232 + 0.070 * smoothstep(0.015, -0.125, y)
    t_chest = (z - (z_c_chest - 0.026)) * 100.0
    paint_band(m_torso, s_cm_t, t_chest, 5.2, tape, pri, sec, p_cm=p_torso)

    # Subtle 4mm navy piping edge along bottom jacket hem (qrux-front/back);
    # the hem is cut flat at JACKET_HEM_Z in unwrap_panel_shells.py
    hem_trim = m_torso & (z <= JACKET_HEM_Z + 0.004)
    sec[hem_trim] = 255
    pri[hem_trim] = 0

    # 1c. Right Chest Navy Pocket Panel (wearer's right: solid matte navy, smooth anti-aliased borders)
    z_top_chest = 0.486 - 0.30 * np.maximum(0.0, x + 0.145)
    x_out_chest = -0.184 + 0.12 * np.maximum(0.0, z - 0.355)
    # Soft 1.5px anti-aliased edge on x_in=-0.078 & outer seam so vertical border is smooth, never serrated!
    # Outer edge as an angle around the torso axis (= x_out_chest, measured
    # -64.5 deg): a radial cut crosses the folds squarely, where the old x / y
    # planes ran almost tangent to the chest side and came out serrated.
    phi_c = np.degrees(np.arctan2(x, -(y - 0.015)))
    r_c = np.hypot(x, y - 0.015)
    d_pocket = np.minimum.reduce([
        np.radians(phi_c + 64.5) * r_c,
        (-0.078 - x),
        (z - (z_c_chest + 0.024)),
        (z_top_chest - z),
    ])
    chest_navy = m_torso & (d_pocket >= 0.0)
    chest_aa = m_torso & (d_pocket > -0.0022) & (d_pocket < 0.0022)
    sec[chest_navy] = 255
    pri[chest_navy] = 0
    tape[chest_navy] = 0
    if chest_aa.any():
        w_aa = np.clip((d_pocket[chest_aa] + 0.0022) / 0.0044, 0.0, 1.0)
        sec[chest_aa] = (w_aa * 255).astype(np.uint8)
        pri[chest_aa] = ((1.0 - w_aa) * 255).astype(np.uint8)
        tape[chest_aa] = 0

    # Chest pocket vertical dark zipper (x in [-0.085..-0.080], z in [0.340..0.460])
    chest_zip = (
        m_torso & (y < -0.04) & (x >= -0.085) & (x <= -0.080) & (z >= 0.340) & (z <= 0.460)
    )
    fix[chest_zip] = 255
    det[chest_zip] = (20, 22, 26, 255)

    # 1d. Right back-shoulder navy insert (QRUX raglan panel), traced from
    # qrux-back.png (navy columns per photo row, luminance < 0.33; outer edge
    # smoothed past the SYNQ label). Rows -> z by the two back tapes (row 709
    # = z 0.232, row 1010 = z 0.062); columns -> x orthographically from
    # behind, scaled so the photo's widest outer edge (col 888) lands on the
    # model's armhole seam (x ~ -0.175). Painted on torso texels only: the
    # lower outer edge runs past the seam, so the seam itself (a mesh edge
    # between UV islands) is the panel's clean outer border, as on the jacket.
    CRESC_ROWS = np.array([200, 210, 220, 230, 240, 250, 260, 270, 280, 290, 300, 310, 320, 330, 340,
                           350, 360, 370, 380, 390, 400, 410, 420, 430, 440, 450], np.float32)
    CRESC_CMIN = np.array([747, 753, 762, 771, 780, 788, 797, 807, 818, 826, 833, 839, 842, 845, 849,
                           852, 855, 858, 860, 862, 863, 863, 862, 862, 861, 859], np.float32)
    CRESC_CMAX = np.array([751, 762, 775, 789, 801, 816, 830, 843, 855, 866, 873, 878, 882, 885, 888,
                           886, 881, 878, 877, 876, 875, 874, 872, 870, 866, 860], np.float32)
    k_z = (0.232 - 0.062) / (1010.0 - 709.0)          # m per photo row
    k_x = 0.175 / (888.0 - 599.0)                       # m per photo column (centre col 599)
    zc_tab = 0.232 + (709.0 - CRESC_ROWS) * k_z         # decreasing z
    xin_tab = -(CRESC_CMIN - 599.0) * k_x
    xout_tab = -(CRESC_CMAX - 599.0) * k_x
    # below the widest point push the outer edge past the seam: the torso /
    # sleeve island border cuts it there
    past_seam = 0.014 * smoothstep(0.455, 0.430, zc_tab)
    xout_tab = xout_tab - past_seam
    sm = np.array([0.25, 0.5, 0.25], np.float32)
    xin_tab = np.convolve(np.pad(xin_tab, 1, mode='edge'), sm, mode='valid')
    xout_tab = np.convolve(np.pad(xout_tab, 1, mode='edge'), sm, mode='valid')
    zt, xi, xo = zc_tab[::-1], xin_tab[::-1], xout_tab[::-1]   # np.interp needs increasing z
    z_bot, z_top = float(zt[0]), float(zt[-1])
    # Edges from a surface-smoothed x (normalised box-blur over the torso
    # island, ~2cm): the scan's folds made the raw x oscillate across the
    # lower outer edge, where the back turns toward the arm (hairy fringe).
    m_blur = m_torso & (z > 0.30) & (z < 0.60) & (y > 0.0) & (x < 0.0)
    x_s = smooth_on_island(x, m_blur, 30)
    z_s = smooth_on_island(z, m_blur, 30)
    c_band = np.interp(z_s, zt, 0.5 * (xi + xo))
    w_band = np.interp(z_s, zt, 0.5 * np.abs(xi - xo)) + 0.0010
    slope = np.gradient(0.5 * (xi + xo), zt)
    cos_t = 1.0 / np.sqrt(1.0 + np.interp(z_s, zt, slope) ** 2)
    d_cresc = np.minimum.reduce([
        (w_band - np.abs(x_s - c_band)) * cos_t,
        (z_s - z_bot) + 0.003,
        (z_top - z_s) + 0.002,
    ])
    back_face = (y > 0.05) & (x_s > -0.19)   # both shell sides: normals there point either way
    m_cresc = m_torso & back_face
    back_crescent = m_cresc & (d_cresc >= 0.0022)
    cresc_aa = m_cresc & (d_cresc > -0.0022) & (d_cresc < 0.0022)
    sec[back_crescent] = 255
    pri[back_crescent] = 0
    tape[back_crescent] = 0
    if cresc_aa.any():
        w_aa = np.clip((d_cresc[cresc_aa] + 0.0022) / 0.0044, 0.0, 1.0)
        sec[cresc_aa] = np.maximum(sec[cresc_aa], (w_aa * 255).astype(np.uint8))
        pri[cresc_aa] = np.minimum(pri[cresc_aa], ((1.0 - w_aa) * 255).astype(np.uint8))
        tape[cresc_aa] = 0

    # =========================================================================
    # 2. QRUX SHOULDER REFLECTIVE TAPE (visible across top of shoulders front, side & back!)
    # =========================================================================
    sx_abs = np.abs(x)
    y_sh_c = 0.022 + 0.12 * (sx_abs - 0.135)
    m_sh_band = (
        (m_torso | m_hood)
        & (sx_abs >= 0.130)
        & (sx_abs <= 0.226)
        & (nrm[:, :, 2] > 0.20)
        & (z >= 0.495)
        & (z <= 0.585)
        & (y <= 0.105)
        & (y >= -0.068)
    )
    s_cm_sh = (sx_abs - 0.130) * 100.0
    t_cm_sh = (y - (y_sh_c - 0.026)) * 100.0
    paint_band(m_sh_band, s_cm_sh, t_cm_sh, 5.2, tape, pri, sec, p_cm=10.8)

    # =========================================================================
    # 3. QRUX SLEEVES (Bicep & Forearm Seamless Rings + Back Diagonal Piping)
    # =========================================================================
    for skey, mask, cl, sgn in (
        ('sleeve_L', m_sl, SLEEVE_L_CL,  1.0),
        ('sleeve_R', m_sr, SLEEVE_R_CL, -1.0),
    ):
        if not mask.any():
            continue
        zm = z[mask]
        cx_m = np.interp(zm, cl[:, 0], cl[:, 1])
        cy_m = np.interp(zm, cl[:, 0], cl[:, 2])
        dx_m = (x[mask] - cx_m) * sgn  # + = outer side, - = inner armpit
        dy_m = -(y[mask] - cy_m)       # + = front, - = back
        phi_deg = np.degrees(np.arctan2(dx_m, dy_m))  # 0=front, +90=outer, +-180=back, -90=inner

        # 3a. Bicep band: 3 exact seamless repeats around ~35.6cm circumference (P=11.87cm!)
        circ_bi = 35.6
        p_bi = circ_bi / 3.0
        s_bi = ((phi_deg % 360.0) / 360.0) * circ_bi
        zc_bi = 0.372 + 0.010 * np.cos(np.radians(phi_deg - 90.0))
        t_bi = (zm - (zc_bi - 0.025)) * 100.0
        in_bi = (t_bi >= 0.0) & (t_bi <= 5.0)
        if in_bi.any():
            cuts = sioen_mosaic_cuts(s_bi[in_bi], t_bi[in_bi], p_cm=p_bi, w_cm=5.0, half_cut_cm=0.115)
            idx = np.flatnonzero(mask)[in_bi]
            t_flat = tape.ravel(); p_flat = pri.ravel(); s_flat = sec.ravel()
            t_flat[idx] = np.where(~cuts, 255, 0).astype(np.uint8)
            p_flat[idx] = np.where(~cuts, 0, 255).astype(np.uint8)
            s_flat[idx] = 0

        # 3b. Forearm band: 3 exact repeats (~31cm), natural gentle ~1cm tilt matching qrux-front/34a/34b
        circ_fa = 31.0
        p_fa = circ_fa / 3.0
        s_fa = ((phi_deg % 360.0) / 360.0) * circ_fa
        zc_fa = 0.114 + 0.010 * np.cos(np.radians(phi_deg - 40.0))
        t_fa = (zm - (zc_fa - 0.025)) * 100.0
        in_fa = (t_fa >= 0.0) & (t_fa <= 5.0)
        if in_fa.any():
            cuts = sioen_mosaic_cuts(s_fa[in_fa], t_fa[in_fa], p_cm=p_fa, w_cm=5.0, half_cut_cm=0.115)
            idx = np.flatnonzero(mask)[in_fa]
            t_flat = tape.ravel(); p_flat = pri.ravel(); s_flat = sec.ravel()
            t_flat[idx] = np.where(~cuts, 255, 0).astype(np.uint8)
            p_flat[idx] = np.where(~cuts, 0, 255).astype(np.uint8)
            s_flat[idx] = 0

        # 3c. Back diagonal sleeve piping (smooth sweep from high cap z=0.514 -> bicep -> inner elbow z=0.215)
        t_pip = np.clip((0.514 - zm) / (0.514 - 0.215), 0.0, 1.0)
        e_pip = t_pip * t_pip * (3.0 - 2.0 * t_pip)
        phi_target = 96.0 + 116.0 * e_pip
        d_deg = ((phi_deg - phi_target + 180.0) % 360.0) - 180.0
        r_arm = np.hypot(dx_m, dy_m)
        d_cm = np.abs(d_deg) * (math.pi / 180.0) * r_arm * 100.0
        in_pip = (zm >= 0.215) & (zm <= 0.514) & (d_cm <= 0.19)
        if in_pip.any():
            idx = np.flatnonzero(mask)[in_pip]
            sec.ravel()[idx] = 255
            pri.ravel()[idx] = 0
            tape.ravel()[idx] = 0
            seam.ravel()[idx] = 185

    # Upper outer shoulder-cap piping (high cap z~0.522 smoothly curving into back sleeve piping!)
    z_cap = 0.522 - 0.55 * (y * y)
    in_cap = (
        (m_torso | m_sl | m_sr)
        & (sx_abs >= 0.196)
        & (y >= -0.065)
        & (y <= 0.070)
        & (np.abs(z - z_cap) <= 0.0018)
    )
    sec[in_cap] = 255
    pri[in_cap] = 0
    tape[in_cap] = 0
    seam[in_cap] = 185

    # =========================================================================
    # 4. HOOD CENTER-BACK VERTICAL REFLECTIVE STRIP (m_hood only, ZERO collar front!)
    # =========================================================================
    m_hood_strip = (
        m_hood
        & (y > 0.085)
        & (z >= 0.580)
        & (z <= 0.708)
        & (nrm[:, :, 2] < 0.85)
    )
    # 5.0 cm wide centered along x=0, vertical arc along s_cm with Sioen 10.5cm period
    s_cm_hd = (z - 0.580) * 118.0
    t_cm_hd = (x - (-0.025)) * 100.0
    paint_band(m_hood_strip, s_cm_hd, t_cm_hd, 5.0, tape, pri, sec, p_cm=10.5)

    # =========================================================================
    # 5. LINING (m_lin: interior collar/hem = Secondary, inner trousers waistband = Secondary)
    # =========================================================================
    # Strict FRONT collar opening (y < 0.015 so back hood-hinge inner faces STAY primary!) & hem/waist interiors
    lin_sec = (
        m_lin
        & (
            ((z > 0.42) & (z < 0.55) & (sx_abs < 0.082) & (y < 0.015))
            | ((z > JACKET_HEM_Z - 0.037) & (z < JACKET_HEM_Z + 0.007))
            | ((z > -0.065) & (z < -0.010) & (y > -0.04))
        )
    )
    sec[lin_sec] = 255
    pri[lin_sec] = 0

    # =========================================================================
    # 6. BEAQON TROUSERS (m_legl, m_legr — 100% 3D mirror symmetric!)
    # =========================================================================
    for lkey, mask, cl, sgn in (
        ('leg_L', m_legl, LEG_L_CL,  1.0),
        ('leg_R', m_legr, LEG_R_CL, -1.0),
    ):
        if not mask.any():
            continue
        # panel edges from a ~5mm surface-smoothed position: the raw scan
        # folds made every z / angle cut on the legs come out ragged
        xl = smooth_on_island(x, mask, 6)
        yl = smooth_on_island(y, mask, 6)
        zl = smooth_on_island(z, mask, 6)
        zm = zl[mask]
        cx_m = np.interp(zm, cl[:, 0], cl[:, 1])
        cy_m = np.interp(zm, cl[:, 0], cl[:, 2])
        dx_m = (xl[mask] - cx_m) * sgn  # + = outer leg, - = inner thigh
        dy_m = -(yl[mask] - cy_m)       # + = front, - = back
        phi_deg = np.degrees(np.arctan2(dx_m, dy_m))  # 0=front, +90=outer, +-180=back, -90=inner
        idx_all = np.flatnonzero(mask)

        # 6a. Two EQUAL-HEIGHT 5.6cm shin bands positioned cleanly higher up calf (beaqon-front/back/side-a)
        # Leaves ~10.8cm cuff below lower band and ~5cm below knee panel; 3 exact seamless Sioen repeats!
        circ_sh = 32.8
        p_sh = circ_sh / 3.0
        s_sh = ((phi_deg % 360.0) / 360.0) * circ_sh
        for z_bot in (-0.734, -0.638):
            t_sh = (zm - z_bot) * 100.0
            in_sh = (t_sh >= 0.0) & (t_sh <= 5.6)
            if in_sh.any():
                cuts = sioen_mosaic_cuts(s_sh[in_sh], t_sh[in_sh], p_cm=p_sh, w_cm=5.6, half_cut_cm=0.115)
                idx = idx_all[in_sh]
                tape.ravel()[idx] = np.where(~cuts, 255, 0).astype(np.uint8)
                pri.ravel()[idx] = np.where(~cuts, 0, 255).astype(np.uint8)
                sec.ravel()[idx] = 0

        # Every navy panel below is painted from a signed distance in metres
        # (z planes direct, angle cuts as arc length on the leg radius) with
        # the same +-2.2mm anti-aliased edge as the jacket: hard boolean cuts
        # on the scan's noisy surface came out ragged.
        r_l = np.hypot(dx_m, dy_m)
        AA = 0.0022

        def arc(deg):
            return np.radians(deg) * r_l

        def paint_navy(d):
            w = np.clip((d + AA) / (2.0 * AA), 0.0, 1.0)
            hit = w > 0.0
            if not hit.any():
                return
            idx = idx_all[hit]
            wv = w[hit]
            sec.ravel()[idx] = np.maximum(sec.ravel()[idx], (wv * 255).astype(np.uint8))
            pri.ravel()[idx] = np.minimum(pri.ravel()[idx], ((1.0 - wv) * 255).astype(np.uint8))
            tape.ravel()[idx[wv > 0.5]] = 0

        # 6b. Rear navy yoke (beaqon-back): from the waistband down to the
        # top of the back pocket flaps, wrapping to the hips (|phi| >= 58);
        # full ring above z=-0.062 (waistband)
        Z_YOKE = -0.106
        d_yoke = np.maximum(zm - (-0.062), np.minimum(zm - Z_YOKE, arc(np.abs(phi_deg) - 58.0)))
        paint_navy(d_yoke)

        # 6b-2. Trapezoid back pocket flaps hanging from the yoke (bottom
        # slopes down toward centre back)
        sx_leg = np.abs(xl[mask])
        yb = yl[mask]
        t_flap = smoothstep(0.140, 0.044, sx_leg)  # 0=outer hip, 1=inner center back
        z_flap_bot = -0.130 - 0.014 * t_flap       # -0.130 outer -> -0.144 center back
        d_flap = np.minimum.reduce([
            zm - z_flap_bot,
            (Z_YOKE + 0.004) - zm,
            sx_leg - 0.042,
            0.144 - sx_leg,
            yb - 0.030,
        ])
        paint_navy(d_flap)
        # 2mm shadow seams: under the flap and where it hangs from the yoke
        d_ends = np.minimum.reduce([sx_leg - 0.042, 0.144 - sx_leg, yb - 0.030])
        in_flap_sh = (d_ends > 0.0) & (
            ((zm < z_flap_bot) & (zm >= z_flap_bot - 0.0028))
            | (np.abs(zm - (Z_YOKE + 0.001)) < 0.0010))
        if in_flap_sh.any():
            seam.ravel()[idx_all[in_flap_sh]] = 180

        # 6c. Smooth curved BEAQON knee reinforcement panel (z in [-0.532..-0.355])
        # Flat top at z=-0.355 (flush with ruler pocket bottom band & below cargo pocket!)
        # Outer silhouette: drops slightly forward mid-knee (~75 deg), sweeps gracefully backward in convex arc
        # Back silhouette: clean near-horizontal bottom across back knee (~-0.532)
        tk = np.clip((zm - (-0.532)) / (-0.355 - (-0.532)), 0.0, 1.0)
        # Upper section tk>=0.62 stays ~76..82 deg; lower tk<0.62 sweeps smoothly from 76 -> 132 deg
        t_sweep = np.clip(1.0 - tk / 0.62, 0.0, 1.0)
        sweep_ease = 0.5 - 0.5 * np.cos(math.pi * t_sweep)
        phi_outer_front = np.where(
            tk >= 0.62,
            76.0 + 6.0 * ((tk - 0.62) / 0.38),
            76.0 + 56.0 * sweep_ease,
        )
        # Near-horizontal back bottom edge across back thigh/calf
        abs_phi = np.abs(phi_deg)
        z_bot_back = -0.532 + 0.012 * np.clip((180.0 - abs_phi) / 52.0, 0.0, 1.0) ** 2
        # outer / back span: phi from phi_outer_front through 180 to -118
        phi_w = np.where(phi_deg >= 0.0, phi_deg, phi_deg + 360.0)
        d_knee_outer_back = np.minimum.reduce([
            -0.355 - zm,
            zm - z_bot_back,
            arc(phi_w - phi_outer_front),
            arc(242.0 - phi_w),
        ])

        # 6d. Continuous slim medial inner-thigh gusset (NEVER spills onto front thigh or rear buttocks!)
        d_inner_gusset = np.minimum.reduce([
            -0.155 - zm,
            zm - (-0.355),
            arc(-72.0 - phi_deg),
            arc(phi_deg + 126.0),
            yb + 0.048,
            0.055 - yb,
        ])
        # Taper inner knee smoothly downward to point at z=-0.495
        ti = np.clip((zm - (-0.495)) / (-0.355 - (-0.495)), 0.0, 1.0)
        phi_in_front = -114.0 + 40.0 * ti   # -74 at top -> -114 at tip
        phi_in_back = -126.0 - 16.0 * ti    # -142 at top -> -126 at tip
        d_inner_knee = np.minimum.reduce([
            -0.355 - zm + 0.003,             # overlap the gusset: no seam gap
            zm - (-0.495),
            arc(phi_in_front - phi_deg),
            arc(phi_deg - phi_in_back),
        ])
        paint_navy(np.maximum.reduce([d_knee_outer_back, d_inner_gusset, d_inner_knee]))

        # 6e. Razor-fine twin-needle seam shading + subtle primary thread (NOT thick yellow dashes!)
        # Dual hairline lines 4mm apart along outer knee side seam (phi ~ 96 deg) and back inner seam (phi ~ -142 deg)
        for phi_seam, z_lo, z_hi in ((96.0, -0.505, -0.105), (-142.0, -0.520, -0.356)):
            d_deg = ((phi_deg - phi_seam + 180.0) % 360.0) - 180.0
            r_l = np.hypot(dx_m, dy_m)
            d_mm = np.abs(d_deg) * (math.pi / 180.0) * r_l * 1000.0
            dash = ((zm * 1000.0) % 7.0) < 4.2
            twin = ((np.abs(d_mm - 2.2) < 0.65) | (np.abs(d_mm + 2.2) < 0.65))
            in_st = (zm >= z_lo) & (zm <= z_hi) & dash & twin
            if in_st.any():
                idx = idx_all[in_st]
                seam.ravel()[idx] = 185
                # Keep navy panels pure solid dark-on-dark with subtle recessed stitch shadow (no bright yellow dots)
                p_flat = pri.ravel(); s_flat = sec.ravel()
                on_sec = s_flat[idx] > 128
                p_flat[idx[on_sec]] = 0
                s_flat[idx[on_sec]] = 255

    # Save 4K base maps
    zones = np.stack([pri, tape, sec, fix], axis=2)
    save_png(os.path.join(V3_DIR, '_base_zones.png'), zones, is_rgb=False)
    save_png(os.path.join(V3_DIR, '_base_detail.png'), det, is_rgb=False)

    seam_rgba = np.stack([seam, seam, seam, np.full_like(seam, 255)], axis=2)
    save_png(os.path.join(V3_DIR, '_base_seam.png'), seam, is_rgb=False) if False else None
    save_png(os.path.join(V3_DIR, '_base_seam.png'), np.stack([seam, seam, seam], axis=2), is_rgb=True)

    # PBR: R=roughness (217 fabric, 72 tape, 92 hw), G=metalness (0 fabric, 56 tape), B=255
    rough = np.full((TEX, TEX), 217, dtype=np.uint8)
    metal = np.zeros((TEX, TEX), dtype=np.uint8)
    is_t = tape > 128
    rough[is_t] = 72
    metal[is_t] = 56
    rough[fix > 128] = 92
    pbr = np.stack([rough, metal, np.full_like(rough, 255)], axis=2)
    save_png(os.path.join(V3_DIR, '_base_pbr.png'), pbr, is_rgb=True)

    print(f'3D BLUEPRINT generated in {time.time() - t0:.1f}s -> _base_*.png')


if __name__ == '__main__':
    main()
