"""Gaertner v3 finish (python3 + PIL): final zones / detail / shade / pbr /
normal maps from the _base_* buffers of blueprint_3d.py.

  gaertner-v3-zones.png    RGBA: R primary, G black rib, B secondary, A fixed detail
  gaertner-v3-detail.png   RGBA: un-tinted HH prints, orange hood binding
  gaertner-v3-shade.png    L: island-blurred shell AO x seam / stitch shading (from blueprint)
  gaertner-v3-pbr.png      RGB: R roughness, G metalness, B 255
  gaertner-v3-scan-normal.png  softshell weave normal tile
  blueprint-check-overlay.jpg  zones over the scan photo (diagnostic)
"""
import math
import os
import sys
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from v3_common import ROOT  # noqa: E402
LOOK = 'gaertner'
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
TEX = 4096


def main():
    p = lambda n: os.path.join(V3_DIR, n)
    for n in ('_base_zones.png', '_base_detail.png', '_base_seam.png', '_base_pbr.png'):
        if not os.path.exists(p(n)):
            raise FileNotFoundError(f'Missing {p(n)}: run blueprint_3d.py first')
    zones = Image.open(p('_base_zones.png')).convert('RGBA')
    det = Image.open(p('_base_detail.png')).convert('RGBA')
    seam = Image.open(p('_base_seam.png')).convert('L')
    pbr = Image.open(p('_base_pbr.png')).convert('RGB')

    zones.save(p(f'{LOOK}-v3-zones.png'))
    det.save(p(f'{LOOK}-v3-detail.png'))

    # _base_seam.png already holds island-blurred AO x seam shading, dilated
    # into the gutter (blueprint_3d.py): a plain blur here darkened every seam
    seam.save(p(f'{LOOK}-v3-shade.png'))
    pbr.save(p(f'{LOOK}-v3-pbr.png'))

    # fine softshell weave (diagonal), 2048 tile
    NW = 2048
    tile = Image.new('RGB', (16, 16))
    tp = tile.load()
    for yy in range(16):
        for xx in range(16):
            dgl = ((xx + yy) % 8) / 8.0
            tp[xx, yy] = (int(128 + 8 * math.sin(2 * math.pi * dgl)), int(128 + 8 * math.cos(2 * math.pi * dgl)), 252)
    nrm = Image.new('RGB', (NW, NW))
    for yy in range(0, NW, 16):
        for xx in range(0, NW, 16):
            nrm.paste(tile, (xx, yy))
    nrm.save(p(f'{LOOK}-v3-scan-normal.png'))

    # diagnostic overlay: palette colours over the scan photo
    small = zones.resize((1024, 1024), Image.Resampling.BILINEAR)
    pr, tp_, sc, fx = small.split()
    dsm = det.resize((1024, 1024), Image.Resampling.BILINEAR)
    col = Image.new('RGB', (1024, 1024), (84, 97, 81))
    col.paste(Image.new('RGB', (1024, 1024), (36, 48, 47)), mask=sc)
    col.paste(Image.new('RGB', (1024, 1024), (28, 28, 26)), mask=tp_)
    col.paste(dsm.convert('RGB'), mask=fx)
    photo = Image.open(p(f'{LOOK}-v3-scan-photo.png')).convert('RGB').resize((1024, 1024), Image.Resampling.BILINEAR)
    Image.blend(photo, col, 0.5).save(p('blueprint-check-overlay.jpg'), quality=90)
    print('WROTE gaertner v3 maps in', V3_DIR)


if __name__ == '__main__':
    main()
