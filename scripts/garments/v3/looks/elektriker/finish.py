"""Elektriker v3 finish (python3 + PIL only, no numpy): FHB labels, shade,
PBR and normal outputs from the _base_*.png buffers of blueprint_3d.py.

Outputs in assets-src/elektriker-v3/:
  elektriker-v3-zones.png   RGBA R primary, G tape, B secondary, A fixed detail
  elektriker-v3-detail.png  RGBA un-tinted detail colours (zip, FHB label)
  elektriker-v3-shade.png   L    blurred clean-shell AO x seam occlusion
  elektriker-v3-pbr.png     RGB  R roughness, G metalness
  elektriker-v3-scan-normal.png  procedural twill
  blueprint-check-overlay.jpg    scan photo vs zones
"""
import json
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

LOOK = sys.argv[1] if len(sys.argv) > 1 else 'elektriker'
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE
while not os.path.exists(os.path.join(ROOT, 'package.json')):
    ROOT = os.path.dirname(ROOT)
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
TEX = 4096

COL_WHITE = (236, 238, 240, 255)
COL_LABEL = (22, 23, 26, 255)


def load_font(size):
    for p in ('/System/Library/Fonts/Supplemental/Arial Bold.ttf',
              '/System/Library/Fonts/HelveticaNeue.ttc',
              '/System/Library/Fonts/Helvetica.ttc'):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_label(det, fix, a, w_m, h_m, text, bg=COL_LABEL, fg=COL_WHITE):
    """Woven label centred on anchor a (row, col, metres per px), drawn at 4x
    and downsampled for clean edges. Text reads upright on the garment."""
    w_px = max(8, int(round(w_m / abs(a['m_per_px_col']))))
    h_px = max(6, int(round(h_m / abs(a['m_per_px_row']))))
    S = 4
    lab = Image.new('RGBA', (w_px * S, h_px * S), (0, 0, 0, 0))
    dl = ImageDraw.Draw(lab)
    dl.rounded_rectangle([0, 0, w_px * S - 1, h_px * S - 1], radius=int(h_px * S * 0.18), fill=bg)
    dl.text((w_px * S / 2, h_px * S / 2), text, fill=fg, font=load_font(int(h_px * S * 0.62)), anchor='mm')
    if a['m_per_px_row'] > 0:          # rows go up the garment: flip vertically
        lab = lab.transpose(Image.FLIP_TOP_BOTTOM)
    if a['m_per_px_col'] < 0:          # columns run against the reading direction
        lab = lab.transpose(Image.FLIP_LEFT_RIGHT)
    lab = lab.resize((w_px, h_px), Image.LANCZOS)
    x0, y0 = int(round(a['col'] - w_px / 2)), int(round(a['row'] - h_px / 2))
    det.paste(lab, (x0, y0), lab)
    alpha = lab.split()[3]
    fix.paste(Image.new('L', alpha.size, 255), (x0, y0), alpha)


def main():
    zones = Image.open(os.path.join(V3_DIR, '_base_zones.png')).convert('RGBA')
    pri, tape, sec, fix = zones.split()
    det = Image.open(os.path.join(V3_DIR, '_base_detail.png')).convert('RGBA')
    seam = Image.open(os.path.join(V3_DIR, '_base_seam.png')).convert('L')
    pbr = Image.open(os.path.join(V3_DIR, '_base_pbr.png')).convert('RGB')
    anchors = json.load(open(os.path.join(V3_DIR, 'anchors.json')))

    if 'fhb_sleeve' in anchors:
        draw_label(det, fix, anchors['fhb_sleeve'], 0.032, 0.014, 'FHB')
    for key in ('fhb_leo_shin', 'fhb_leo_back'):
        if key in anchors:
            draw_label(det, fix, anchors[key], 0.024, 0.011, 'FHB')

    rough, metal, b_ch = pbr.split()
    rough.paste(Image.new('L', (TEX, TEX), 120), mask=fix)
    Image.merge('RGB', (rough, metal, b_ch)).save(os.path.join(V3_DIR, f'{LOOK}-v3-pbr.png'))
    Image.merge('RGBA', (pri, tape, sec, fix)).save(os.path.join(V3_DIR, f'{LOOK}-v3-zones.png'))
    det.save(os.path.join(V3_DIR, f'{LOOK}-v3-detail.png'))

    ao_path = os.path.join(V3_DIR, f'{LOOK}-v3-scan-ao.png')
    if os.path.exists(ao_path):
        ao = Image.open(ao_path).convert('L').filter(ImageFilter.GaussianBlur(radius=12.0))
        ao = ao.point(lambda p: int(222 + (p / 255.0) * 33))
    else:
        ao = Image.new('L', (TEX, TEX), 240)
    ImageChops.multiply(ao, seam).save(os.path.join(V3_DIR, f'{LOOK}-v3-shade.png'))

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

    # diagnostic: zones as flat colours over the scan photo
    small = 1024
    p_s, t_s, s_s, f_s = (c.resize((small, small), Image.BILINEAR) for c in (pri, tape, sec, fix))
    grey = Image.new('RGB', (small, small), (99, 116, 124))
    black = Image.new('RGB', (small, small), (28, 28, 30))
    silver = Image.new('RGB', (small, small), (190, 192, 190))
    prev = Image.composite(black, grey, s_s)
    prev = Image.composite(silver, prev, t_s)
    prev = Image.composite(det.convert('RGB').resize((small, small)), prev, f_s)
    photo = Image.open(os.path.join(V3_DIR, f'{LOOK}-v3-scan-photo.png')).convert('RGB').resize((small, small))
    Image.blend(photo, prev, 0.5).save(os.path.join(V3_DIR, 'blueprint-check-overlay.jpg'), quality=90)
    prev.save(os.path.join(V3_DIR, 'blueprint-check-zones.png'))
    print('WROTE', LOOK, 'v3 maps')


if __name__ == '__main__':
    main()
