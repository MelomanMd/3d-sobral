"""Schreiner v3 finish (python3 + PIL): woven FHB labels from _logos.json,
hardware swatch tiles, clean shade (AO x seams), PBR and the twill normal map.

Outputs in assets-src/schreiner-v3/:
  schreiner-v3-zones.png    RGBA R primary, G tape (unused), B secondary, A fixed-detail blend
  schreiner-v3-detail.png   RGBA un-tinted colours (zips, brass, tabs, labels)
  schreiner-v3-shade.png    L    AO x seam occlusion
  schreiner-v3-pbr.png      RGB  roughness, metalness
  schreiner-v3-scan-normal.png
  blueprint-check-overlay.jpg   scan photo vs zones (diagnostic)

    python3 scripts/garments/v3/looks/schreiner/finish.py schreiner
"""
import json
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from schreiner_common import SWATCH_UV  # noqa: E402

LOOK = 'schreiner'
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..', '..'))
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
TEX = 4096


def font(size):
    for p in ('/System/Library/Fonts/Supplemental/Arial Black.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf',
              '/System/Library/Fonts/Helvetica.ttc'):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def label_patch(text, w_px, h_px, bg, fg, ss=4):
    """Crisp label image (RGBA) w_px x h_px, rendered 4x and downsampled."""
    W, H = max(4, int(w_px * ss)), max(4, int(h_px * ss))
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if bg is not None:
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=max(1, int(H * 0.12)), fill=tuple(bg) + (255,))
    f = font(int(H * 0.62))
    d.text((W / 2, H / 2 + H * 0.02), text, fill=tuple(fg) + (255,), font=f, anchor='mm')
    return im


def place(det, fix, patch, lg, w_m, h_m, rot90=False):
    """Map the label (w_m x h_m metres on the surface) into UV via the local
    frame from the blueprint: right_px_per_m, up_px_per_m."""
    ox, oy = lg['px']
    rx, ry = lg['right_px_per_m']
    ux, uy = lg['up_px_per_m']
    if rot90:   # text runs bottom -> top (vertical tab)
        rx, ry, ux, uy = ux, uy, -rx, -ry
    # destination box corners in UV px
    corners = [(-w_m / 2, h_m / 2), (w_m / 2, h_m / 2), (w_m / 2, -h_m / 2), (-w_m / 2, -h_m / 2)]
    pts = [(ox + a * rx + b * ux, oy + a * ry + b * uy) for a, b in corners]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, y0, x1, y1 = int(math.floor(min(xs))) - 2, int(math.floor(min(ys))) - 2, int(math.ceil(max(xs))) + 2, int(math.ceil(max(ys))) + 2
    bw, bh = x1 - x0, y1 - y0
    # affine: dest (X, Y) relative to box -> patch (u, v)
    # dest = O + a*R + b*U  with a in [-w/2, w/2] (patch u: 0..W), b in [h/2..-h/2] (patch v: 0..H)
    W, H = patch.size
    det_ = rx * uy - ry * ux
    if abs(det_) < 1e-9:
        return
    # inverse of [[rx, ux], [ry, uy]]
    ia, ib, ic, idd = uy / det_, -ux / det_, -ry / det_, rx / det_
    # patch u = (a + w/2) / w * W ; v = (h/2 - b) / h * H, with a = ia*(X-ox)+ib*(Y-oy), b = ic*(X-ox)+id*(Y-oy)
    # X = x0 + i, Y = y0 + j
    sa, sb = W / w_m, H / h_m
    A = sa * ia; B = sa * ib; C = sa * (ia * (x0 - ox) + ib * (y0 - oy)) + W / 2
    D = -sb * ic; E = -sb * idd; F = -sb * (ic * (x0 - ox) + idd * (y0 - oy)) + H / 2
    warped = patch.transform((bw, bh), Image.Transform.AFFINE, (A, B, C, D, E, F), resample=Image.Resampling.BICUBIC)
    alpha = warped.split()[3]
    det.paste(warped.convert('RGB'), (x0, y0), alpha)
    fix.paste(Image.new('L', (bw, bh), 255), (x0, y0), alpha)


def main():
    zones = Image.open(os.path.join(V3_DIR, '_base_zones.png')).convert('RGBA')
    pri, tape, sec, fix = zones.split()
    det_rgba = Image.open(os.path.join(V3_DIR, '_base_detail.png')).convert('RGBA')
    det = det_rgba.convert('RGB')
    seam = Image.open(os.path.join(V3_DIR, '_base_seam.png')).convert('L')
    pbr = Image.open(os.path.join(V3_DIR, '_base_pbr.png')).convert('RGB')

    # 1. woven labels (UV frames measured in 3D by blueprint_3d.py)
    for lg in json.load(open(os.path.join(V3_DIR, '_logos.json'))):
        scale = 30000.0   # px per metre for the patch raster (oversampled, warped down)
        patch = label_patch(lg['text'], lg['w'] * scale / 10, lg['h'] * scale / 10, lg.get('bg'), lg['fg'])
        place(det, fix, patch, lg, lg['w'], lg['h'], rot90=lg.get('rot90', False))

    # 2. hardware swatches (for hardware.py parts)
    dp, ds, df, dd = ImageDraw.Draw(pri), ImageDraw.Draw(sec), ImageDraw.Draw(fix), ImageDraw.Draw(det)
    swatch = {'primary': (255, 0, 0, None), 'secondary': (0, 255, 0, None), 'black_hw': (0, 0, 255, (26, 26, 28)),
              'brass': (0, 0, 255, (186, 152, 74)), 'silver': (0, 0, 255, (150, 152, 156)), 'fhb_lbl': (0, 0, 255, (22, 22, 24))}
    for key, (p_, s_, f_, col) in swatch.items():
        u0, v0, u1, v1 = SWATCH_UV[key]
        box = [int((u0 - 0.008) * TEX), int((1 - v1 - 0.008) * TEX), int((u1 + 0.008) * TEX), int((1 - v0 + 0.008) * TEX)]
        dp.rectangle(box, fill=p_); ds.rectangle(box, fill=s_); df.rectangle(box, fill=f_)
        if col:
            dd.rectangle(box, fill=col)
    u0, v0, u1, v1 = SWATCH_UV['fhb_lbl']
    dd.text((0.5 * (u0 + u1) * TEX, (1 - 0.5 * (v0 + v1)) * TEX), 'FHB', fill=(235, 235, 235),
            font=font(int((v1 - v0) * TEX * 0.6)), anchor='mm')

    rough, metal, b_ch = pbr.split()
    pbr_out = Image.merge('RGB', (rough, metal, b_ch))

    det_out = Image.merge('RGBA', (*det.split(), fix))
    Image.merge('RGBA', (pri, tape, sec, fix)).save(os.path.join(V3_DIR, f'{LOOK}-v3-zones.png'))
    det_out.save(os.path.join(V3_DIR, f'{LOOK}-v3-detail.png'))

    ao_p = os.path.join(V3_DIR, f'{LOOK}-v3-scan-ao.png')
    if os.path.exists(ao_p):
        ao = Image.open(ao_p).convert('L').filter(ImageFilter.GaussianBlur(radius=10.0))
        ao = ao.point(lambda p: int(222 + (p / 255.0) * 33))
    else:
        ao = Image.new('L', (TEX, TEX), 240)
    ImageChops.multiply(ao, seam).save(os.path.join(V3_DIR, f'{LOOK}-v3-shade.png'))
    pbr_out.save(os.path.join(V3_DIR, f'{LOOK}-v3-pbr.png'))

    # softshell / twill micro normal (2048, tiled 16 px)
    tile = Image.new('RGB', (16, 16), (128, 128, 255)); tp = tile.load()
    for yy in range(16):
        for xx in range(16):
            dg = ((xx + yy) % 8) / 8.0
            tp[xx, yy] = (int(128 + 7 * math.sin(2 * math.pi * dg)), int(128 + 7 * math.cos(2 * math.pi * dg)), 253)
    nrm = Image.new('RGB', (2048, 2048))
    for yy in range(0, 2048, 16):
        for xx in range(0, 2048, 16):
            nrm.paste(tile, (xx, yy))
    nrm.save(os.path.join(V3_DIR, f'{LOOK}-v3-scan-normal.png'))

    # diagnostic overlay: scan photo vs zones (beige / black / detail)
    ph = Image.open(os.path.join(V3_DIR, f'{LOOK}-v3-scan-photo.png')).convert('RGB').resize((1024, 1024))
    pr = pri.resize((1024, 1024)); sc = sec.resize((1024, 1024)); fx = fix.resize((1024, 1024)); dt = det.resize((1024, 1024))
    prev = Image.composite(Image.new('RGB', (1024, 1024), (184, 155, 114)), Image.new('RGB', (1024, 1024), (40, 40, 44)), pr)
    prev = Image.composite(dt, prev, fx)
    Image.blend(ph, prev, 0.5).save(os.path.join(V3_DIR, 'blueprint-check-overlay.jpg'), quality=90)
    print('WROTE schreiner v3 maps in', V3_DIR)


if __name__ == '__main__':
    main()
