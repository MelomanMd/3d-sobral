"""Sanitaer v3 finish (python3 + PIL): chest print, hardware swatches, shade,
pbr and normal maps on top of the base buffers from blueprint_3d.py.

Outputs in assets-src/sanitaer-v3/:
  sanitaer-v3-zones.png    RGBA: R primary, G tape, B secondary, A fixed detail blend
  sanitaer-v3-detail.png   RGBA: un-tinted colours (coils, labels, lining, print, hardware)
  sanitaer-v3-shade.png    L: smoothed shell AO x seam occlusion (lining flat)
  sanitaer-v3-pbr.png      RGB: R roughness, G metalness
  (the cap islands come from sanitaer-v3-cap-bake.png, baked by hardware.py)
  sanitaer-v3-scan-normal.png  procedural twill
  blueprint-check-overlay.jpg  scan photo vs zones

    python3 scripts/garments/v3/looks/sanitaer/finish.py sanitaer
"""
import json
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

LOOK = sys.argv[1] if len(sys.argv) > 1 else 'sanitaer'
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE
while not os.path.exists(os.path.join(ROOT, 'package.json')):
    ROOT = os.path.dirname(ROOT)
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
TEX = 4096

LINING_RECT = (0.32, 0.28, 0.47, 0.47)
# Swatch tiles for hardware.py pieces (inside ATLAS_RECTS['extra'])
SWATCH_UV = {
    'primary':   (0.06, 0.06, 0.12, 0.12),
    'secondary': (0.18, 0.06, 0.24, 0.12),
    'black_hw':  (0.30, 0.06, 0.34, 0.10),
    'knit':      (0.39, 0.06, 0.44, 0.10),
    'silver':    (0.06, 0.16, 0.10, 0.20),
}
COL_BLACK = (24, 24, 27)
COL_KNIT = (21, 22, 26)
COL_SILVER = (168, 171, 176)
COL_PRINT = (196, 199, 204)
# Cap islands (hardware.py make_cap_paint; keep in sync)
CAP_RECTS = [(0.135, 0.138, 0.470, 0.214), (0.135, 0.220, 0.300, 0.270), (0.305, 0.220, 0.470, 0.270)]
CAP_CROWN = CAP_RECTS[0]
CAP_KEEP_UV = (0.466, 0.036)


def load_font(size):
    for p in ('/System/Library/Fonts/Supplemental/Arial Bold.ttf',
              '/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf',
              '/System/Library/Fonts/HelveticaNeue.ttc'):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def rect_px(r, pad=0):
    u0, v0, u1, v1 = r
    return (int(u0 * TEX) - pad, int((1.0 - v1) * TEX) - pad, int(u1 * TEX) + pad, int((1.0 - v0) * TEX) + pad)


def cap_layers(pri, tape, sec, fix, det, shade, rough, metal):
    """Cap islands from the baked cap photo: primary (helmet palette colour)
    x shade from the photo's luminance, the Carhartt patch as fixed detail."""
    path = os.path.join(V3_DIR, f'{LOOK}-v3-cap-bake.png')
    if not os.path.exists(path):
        print('no cap bake: cap keeps the flat colour'); return
    bake = Image.open(path).convert('RGBA')
    # the patch: dark block near the front centre of the crown chart
    cb = rect_px(CAP_CROWN)
    crown = bake.crop(cb)
    W, H = crown.size
    cp = crown.load()
    lums = []
    for yy in range(0, H, 3):
        for xx in range(int(W * 0.40), int(W * 0.60), 3):
            r, g, b, a = cp[xx, yy]
            if a > 200:
                lums.append(0.3 * r + 0.59 * g + 0.11 * b)
    lums.sort()
    med = lums[len(lums) // 2] if lums else 120.0
    pts = []
    for yy in range(int(H * 0.25), int(H * 0.58)):
        for xx in range(int(W * 0.43), int(W * 0.57)):
            r, g, b, a = cp[xx, yy]
            # patch = dark label or its light logo: far from the fabric median
            if a > 200 and abs(0.3 * r + 0.59 * g + 0.11 * b - med) > 0.28 * med:
                pts.append((xx, yy))
    patch = None
    if len(pts) > 200:
        mx = sorted(p_[0] for p_ in pts)[len(pts) // 2]
        my = sorted(p_[1] for p_ in pts)[len(pts) // 2]
        pts = [p_ for p_ in pts if abs(p_[0] - mx) < 80 and abs(p_[1] - my) < 50]
        xs = sorted(p_[0] for p_ in pts); ys = sorted(p_[1] for p_ in pts)
        n = len(xs)
        x0p, x1p = xs[int(n * 0.01)], xs[int(n * 0.99)]
        # the label is symmetric about its logo; one side is lit like the
        # fabric in the scan, so mirror the better-defined side
        lx = [p_[0] for p_ in pts if 0.3 * sum(cp[p_[0], p_[1]][:3]) / 1.0 > 0 and
              0.3 * cp[p_[0], p_[1]][0] + 0.59 * cp[p_[0], p_[1]][1] + 0.11 * cp[p_[0], p_[1]][2] > 1.35 * med]
        if len(lx) > 20:
            lc = sorted(lx)[len(lx) // 2]
            half = max(x1p - lc, lc - x0p)
            x0p, x1p = lc - half, lc + half
        patch = (x0p + 1, ys[int(n * 0.01)] + 1, x1p, ys[int(n * 0.99)])
        print('cap patch (crown px)', patch, 'median lum', round(med, 1))
    for r in CAP_RECTS:
        box = rect_px(r, pad=8)
        sub = bake.crop(box)
        sp = sub.load()
        w, h = sub.size
        P, S, T_, F = (c.crop(box) for c in (pri, sec, tape, fix))
        SH, RO, ME = (c.crop(box) for c in (shade, rough, metal))
        D = det.crop(box)
        pp, ssp, tp, fp, shp, rp, mp, dp = (c.load() for c in (P, S, T_, F, SH, RO, ME, D))
        for yy in range(h):
            for xx in range(w):
                r_, g_, b_, a_ = sp[xx, yy]
                if a_ < 8:
                    continue
                lum = 0.3 * r_ + 0.59 * g_ + 0.11 * b_
                # skin / hair bleeding in at the rim, and unlit holes: fabric median
                if (r_ > g_ * 1.15 and r_ > b_ * 1.3) or lum < 0.30 * med:
                    lum = med
                sv = max(0.55, min(1.12, lum / med)) / 1.05
                pp[xx, yy] = 255; ssp[xx, yy] = 0; tp[xx, yy] = 0; fp[xx, yy] = 0
                shp[xx, yy] = max(0, min(255, int(round(255 * sv))))
                rp[xx, yy] = 226; mp[xx, yy] = 0
        if r is CAP_CROWN and patch:
            ox, oy = cb[0] - box[0], cb[1] - box[1]
            x0, y0, x1, y1 = patch
            # rounded label, 2 px anti-aliased border, photo colours
            m = Image.new('L', ((x1 - x0) * 4, (y1 - y0) * 4), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, m.width - 1, m.height - 1], radius=10, fill=255)
            m = m.resize((x1 - x0, y1 - y0), Image.LANCZOS)
            mpx = m.load()
            # the scan's label is a lit dark grey and the box takes a rim of
            # grey cap fabric: on a black cap both showed as a light frame.
            # The box is kept inside the label; everything but the white logo
            # is darkened to the real black Carhartt label (keeping its folds).
            lab = []
            for yy in range(y1 - y0):
                for xx in range(x1 - x0):
                    r_, g_, b_, _ = sp[xx + x0 + ox, yy + y0 + oy]
                    l_ = 0.3 * r_ + 0.59 * g_ + 0.11 * b_
                    if l_ < 0.80 * med:
                        lab.append(l_)
            lab.sort()
            lab_med = lab[len(lab) // 2] if lab else 0.5 * med
            k_lab = 30.0 / max(lab_med, 1.0)
            for yy in range(y1 - y0):
                for xx in range(x1 - x0):
                    a = mpx[xx, yy]
                    if a == 0:
                        continue
                    X, Y = xx + x0 + ox, yy + y0 + oy
                    r_, g_, b_, _ = sp[X, Y]
                    l_ = 0.3 * r_ + 0.59 * g_ + 0.11 * b_
                    if l_ > 1.30 * med:
                        dp[X, Y] = (r_, g_, b_, 255)  # white Carhartt logo
                    else:
                        dp[X, Y] = tuple(min(255, int(c * k_lab)) for c in (r_, g_, b_)) + (255,)
                    fp[X, Y] = max(fp[X, Y], a)
                    shp[X, Y] = 243
        for c_, src in ((pri, P), (sec, S), (tape, T_), (fix, F), (shade, SH), (rough, RO), (metal, ME), (det, D)):
            c_.paste(src, box[:2])
    # texel for the cap's inner faces
    kx, ky = int(CAP_KEEP_UV[0] * TEX), int((1.0 - CAP_KEEP_UV[1]) * TEX)
    # (inner faces and brim edges): cap colour, a little darker, not the
    # grey scan photo, which showed as grey bits on the brim of a black cap
    for c_, val in ((pri, 255), (sec, 0), (tape, 0), (fix, 0), (shade, 200), (rough, 226), (metal, 0)):
        ImageDraw.Draw(c_).rectangle([kx - 6, ky - 6, kx + 6, ky + 6], fill=val)


def hood_badge(shade, hb):
    """Tonal Blaklader hexagon badge with a B on the stowed hood (sobral.ch
    4890 back view): darker hexagon, darker rim, the B in fabric brightness.
    Drawn in metres and mapped into the hood chart by the measured local UV
    frame, so it is not stretched by the chart. Multiplies the shade, so it
    reads on every palette."""
    # the scan carries the badge as a raised 52 x 54 mm hexagon: match it
    Hm = min(max(hb.get('h_m', 0.05), 0.040), 0.054)
    Wm = Hm * 0.95
    S = 40.0                                     # badge raster px per mm
    bw, bh = int(Wm * 1000 * S), int(Hm * 1000 * S)
    img = Image.new('L', (bw, bh), 255)
    d = ImageDraw.Draw(img)
    cx_, cy_ = bw / 2, bh / 2

    def hexagon(rx, ry):
        return [(cx_ + rx * math.cos(math.radians(90 + 60 * k)), cy_ - ry * math.sin(math.radians(90 + 60 * k))) for k in range(6)]
    d.polygon(hexagon(bw / 2 / math.cos(math.radians(30)) * 0.99, bh / 2 * 0.99), fill=120)       # rim
    rim = 2.2 * S
    d.polygon(hexagon(bw / 2 / math.cos(math.radians(30)) - rim * 1.15, bh / 2 - rim * 1.15), fill=170)
    font = load_font(int(Hm * 1000 * S * 0.66))
    d.text((cx_, cy_ + Hm * 1000 * S * 0.02), 'B', fill=255, font=font, anchor='mm')
    cx, cy = hb['centre']
    ux, uy = hb['up_px_per_m']
    sx, sy = hb['side_px_per_m']
    # atlas offset = side * ms + up * mu  (ms along +x world, mu along +z)
    det_ = sx * uy - ux * sy
    if abs(det_) < 1e-6:
        print('hood badge: degenerate frame'); return
    inv = ((uy / det_, -ux / det_), (-sy / det_, sx / det_))        # (ms, mu) = inv @ (dX, dY)
    ext = int(0.6 * max(Hm, Wm) * max(math.hypot(ux, uy), math.hypot(sx, sy))) + 4
    X0, Y0 = int(cx) - ext, int(cy) - ext
    # badge px: bx = (-ms + Wm/2) * 1000 S  (seen from behind, image right = -x), by = (Hm/2 - mu) * 1000 S
    k = 1000.0 * S
    a = -inv[0][0] * k; b_ = -inv[0][1] * k
    c = (-(inv[0][0] * (X0 - cx) + inv[0][1] * (Y0 - cy)) + Wm / 2) * k
    d2 = -inv[1][0] * k; e = -inv[1][1] * k
    f = (-(inv[1][0] * (X0 - cx) + inv[1][1] * (Y0 - cy)) + Hm / 2) * k
    # supersample: transform the badge at 4x output then shrink
    big = img.transform((2 * ext * 4, 2 * ext * 4), Image.AFFINE, (a / 4, b_ / 4, c, d2 / 4, e / 4, f), resample=Image.BILINEAR, fillcolor=255)
    patch = big.resize((2 * ext, 2 * ext), Image.LANCZOS)
    region = shade.crop((X0, Y0, X0 + 2 * ext, Y0 + 2 * ext))
    shade.paste(ImageChops.multiply(region, patch), (X0, Y0))
    print('hood badge', round(Hm * 1000), 'mm at atlas', (int(cx), int(cy)))


def main():
    zones = Image.open(os.path.join(V3_DIR, '_base_zones.png')).convert('RGBA')
    pri, tape, sec, fix = zones.split()
    det = Image.open(os.path.join(V3_DIR, '_base_detail.png')).convert('RGBA')
    seam_occ = Image.open(os.path.join(V3_DIR, '_base_seam.png')).convert('L')
    pbr = Image.open(os.path.join(V3_DIR, '_base_pbr.png')).convert('RGB')
    marks = json.load(open(os.path.join(V3_DIR, '_marks.json')))

    # 1. "BLAKLADER" print next to the chest pocket zip (outer side),
    #    drawn large, scaled into the measured UV frame of the chest.
    ct = marks.get('chest_text')
    if ct:
        text = 'BLÅKLÄDER'
        L_m, H_m = 0.052, 0.0062                 # print length / cap height on the jacket
        S = 12                                   # supersampling of the text raster
        font = load_font(int(H_m * 1000 * S * 1.35))
        tmp = Image.new('L', (int(L_m * 1000 * S * 1.15), int(H_m * 1000 * S * 2.2)), 0)
        ImageDraw.Draw(tmp).text((tmp.width / 2, tmp.height / 2), text, fill=255, font=font, anchor='mm')
        bbox = tmp.getbbox()
        tmp = tmp.crop(bbox)
        # local frame: up (along the zip, text baseline direction) and side vectors in px per metre
        upx, upy = ct['up_px_per_m']
        sdx, sdy = ct['side_px_per_m']
        tw_px = L_m * math.hypot(upx, upy)
        th_px = H_m * math.hypot(sdx, sdy)
        # reads top -> bottom, letter tops toward the zip (sobral.ch 4890 close-up)
        ang = math.degrees(math.atan2(upy, -upx))     # image y down
        glyph = tmp.resize((max(1, int(round(tw_px * 4))), max(1, int(round(th_px * 4)))), Image.LANCZOS)
        glyph = glyph.rotate(ang, resample=Image.BICUBIC, expand=True)
        glyph = glyph.resize((max(1, glyph.width // 4), max(1, glyph.height // 4)), Image.LANCZOS)
        cx, cy = ct['centre']
        x0, y0 = int(round(cx - glyph.width / 2)), int(round(cy - glyph.height / 2))
        det.paste(Image.new('RGBA', glyph.size, COL_PRINT + (255,)), (x0, y0), glyph)
        fix.paste(ImageChops.lighter(fix.crop((x0, y0, x0 + glyph.width, y0 + glyph.height)), glyph), (x0, y0))

    # 2. Swatch tiles for the 3D hardware
    dp, ds, dt, df, dd = (ImageDraw.Draw(c) for c in (pri, sec, tape, fix, det))

    def fill_swatch(key, p_val, s_val, t_val, f_val, det_col=None):
        u0, v0, u1, v1 = SWATCH_UV[key]
        x0, x1 = int((u0 - 0.015) * TEX), int((u1 + 0.015) * TEX)
        y0, y1 = int((1.0 - (v1 + 0.015)) * TEX), int((1.0 - (v0 - 0.015)) * TEX)
        dp.rectangle([x0, y0, x1, y1], fill=p_val)
        ds.rectangle([x0, y0, x1, y1], fill=s_val)
        dt.rectangle([x0, y0, x1, y1], fill=t_val)
        df.rectangle([x0, y0, x1, y1], fill=f_val)
        if det_col:
            dd.rectangle([x0, y0, x1, y1], fill=det_col + (255,))

    fill_swatch('primary', 255, 0, 0, 0)
    fill_swatch('secondary', 0, 255, 0, 0)
    fill_swatch('black_hw', 0, 0, 0, 255, COL_BLACK)
    fill_swatch('knit', 0, 0, 0, 255, COL_KNIT)
    fill_swatch('silver', 0, 0, 0, 255, COL_SILVER)

    rough, metal, b_ch = pbr.split()
    for key, rv, mv in (('black_hw', 120, 0), ('knit', 240, 0), ('silver', 70, 140)):
        u0, v0, u1, v1 = SWATCH_UV[key]
        box = [int((u0 - 0.015) * TEX), int((1.0 - (v1 + 0.015)) * TEX), int((u1 + 0.015) * TEX), int((1.0 - (v0 - 0.015)) * TEX)]
        ImageDraw.Draw(rough).rectangle(box, fill=rv)
        ImageDraw.Draw(metal).rectangle(box, fill=mv)

    # 4. Shade: smoothed AO (inner walls now sit in the lining island, so the
    #    outer charts carry clean outside AO) x seam occlusion; lining flat.
    ao_path = os.path.join(V3_DIR, f'{LOOK}-v3-scan-ao.png')
    if os.path.exists(ao_path):
        ao = Image.open(ao_path).convert('L').filter(ImageFilter.GaussianBlur(radius=10.0))
        ao = ao.point(lambda p: int(214 + (p / 255.0) * 41))
    else:
        ao = Image.new('L', (TEX, TEX), 240)
    shade = ImageChops.multiply(ao, seam_occ)
    if marks.get('hood_badge'):
        hood_badge(shade, marks['hood_badge'])
    u0, v0, u1, v1 = LINING_RECT
    ImageDraw.Draw(shade).rectangle([int(u0 * TEX) - 30, int((1 - v1) * TEX) - 30, int(u1 * TEX) + 30, int((1 - v0) * TEX) + 30], fill=215)
    for key in SWATCH_UV:
        su0, sv0, su1, sv1 = SWATCH_UV[key]
        ImageDraw.Draw(shade).rectangle([int((su0 - 0.015) * TEX), int((1 - sv1 - 0.015) * TEX), int((su1 + 0.015) * TEX), int((1 - sv0 + 0.015) * TEX)], fill=232)

    # 5. Cap islands (helmet role), then save zones / detail / pbr / shade
    cap_layers(pri, tape, sec, fix, det, shade, rough, metal)
    Image.merge('RGBA', (pri, tape, sec, fix)).save(os.path.join(V3_DIR, f'{LOOK}-v3-zones.png'))
    det.save(os.path.join(V3_DIR, f'{LOOK}-v3-detail.png'))
    Image.merge('RGB', (rough, metal, b_ch)).save(os.path.join(V3_DIR, f'{LOOK}-v3-pbr.png'))
    shade.save(os.path.join(V3_DIR, f'{LOOK}-v3-shade.png'))

    # 6. Procedural twill normal map (2048)
    NW = 2048
    tile = Image.new('RGB', (16, 16), (128, 128, 255))
    tp = tile.load()
    for yy in range(16):
        for xx in range(16):
            dg = ((xx + yy) % 8) / 8.0
            tp[xx, yy] = (int(128 + 9 * math.sin(2 * math.pi * dg)), int(128 + 9 * math.cos(2 * math.pi * dg)), 252)
    nrm = Image.new('RGB', (NW, NW))
    for yy in range(0, NW, 16):
        for xx in range(0, NW, 16):
            nrm.paste(tile, (xx, yy))
    nrm.save(os.path.join(V3_DIR, f'{LOOK}-v3-scan-normal.png'))

    # 7. Diagnostic overlay (navy / black / tape / detail) over the scan photo
    small = 1024
    # per channel: an RGBA resize premultiplies by A (= fix, mostly 0)
    z4 = Image.merge('RGBA', [c.resize((small, small), Image.BILINEAR) for c in (pri, tape, sec, fix)])
    d4 = Image.merge('RGBA', [c.resize((small, small), Image.BILINEAR) for c in det.split()])
    zp, dpx = z4.load(), d4.load()
    prev = Image.new('RGB', (small, small))
    pp = prev.load()
    for yy in range(small):
        for xx in range(small):
            p_, t_, s_, f_ = zp[xx, yy]
            if f_ > 128:
                c = dpx[xx, yy][:3]
            elif t_ > 128:
                c = (200, 200, 200)
            elif s_ > 128:
                c = (240, 60, 160)
            else:
                c = (40, 60, 140)
            pp[xx, yy] = c
    scan = Image.open(os.path.join(V3_DIR, f'{LOOK}-v3-scan-photo.png')).convert('RGB').resize((small, small))
    Image.blend(scan, prev, 0.55).save(os.path.join(V3_DIR, 'blueprint-check-overlay.jpg'), quality=90)
    print('WROTE', LOOK, 'v3 zones/detail/shade/pbr/normal')


if __name__ == '__main__':
    main()
