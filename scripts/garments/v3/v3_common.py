"""Shared paths and per-look configuration for the v3 garment pipeline.

Every step takes the look name as its first argument after `--` (Blender) or
on the command line (python3 / node). Look-specific code and numbers live in
scripts/garments/v3/looks/<look>/:

    config.json      numbers measured on that scan (see DEFAULT_CONFIG)
    hardware.py      Blender: 3D details (cuffs, pockets, pullers ...)  optional
    blueprint_3d.py  Blender: paints zones/detail/seam/pbr in 3D       required
    finish.py        python3: logos, shade/pbr/normal outputs          required
    unwrap.py / bake.py / web.py   optional overrides of the shared steps

run_look.sh picks a look's own step script when it exists, else the shared one.
"""
import json
import os

V3_SCRIPTS = os.path.dirname(os.path.abspath(__file__))


def find_root(start=V3_SCRIPTS):
    p = os.path.abspath(start)
    while not os.path.exists(os.path.join(p, 'package.json')):
        parent = os.path.dirname(p)
        if parent == p:
            raise RuntimeError('project root (package.json) not found above ' + start)
        p = parent
    return p


ROOT = find_root()

# Defaults every look starts from (shell numbers measured on Strassenbau).
DEFAULT_CONFIG = {
    # garment shells
    'jacket_target_tris': 159000,
    'jacket_hem_z': -0.055,          # torso hem cut flat here
    'sleeve_hem_z': -0.048,          # sleeve hems cut flat here
    'sleeve_min_abs_x': 0.19,        # |x| beyond which a hem face is sleeve
    'trouser_cuff_z': -0.842,        # trouser cuffs levelled here
    'smooth_regions': [              # scan puckers ironed out before unwrap
        {'centre': [-0.155, 0.145, 0.490], 'radius': 0.035},
    ],
    # which inward faces go to the lining island
    'torso_lining_h': [-0.09, 0.62],
    'collar_lining_z': 0.50,
    'placket_half_x': 0.095,
    'hood_lining_h': [0.55, 0.72],
    'hood_lining_z': 0.56,
    'sleeve_lining_h': [-0.09, 0.52],
    'waist_lining_z': -0.058,
    # scan clean-up passes: off unless a look sets them (the Strassenbau values
    # 0.214 / 0.54 / 0.65 deleted hands and boots and greyed skin on other scans)
    'boot_spike_abs_x': 9.0,         # delete boot verts beyond this |x|
    'neutral_hide_below_z': -9.0,    # delete Worker_neutral verts below this z
    'nape_spill_above_z': 9.0,       # grey out hi-vis spill on the nape above this z
    # steps
    'helmet': 'kask',                # 'kask' -> fit_helmet.py, null -> keep the scan's headwear
}


def look_dir(look):
    return os.path.join(V3_SCRIPTS, 'looks', look)


def assets_dir(look):
    return os.path.join(ROOT, 'assets-src', f'{look}-v3')


def load_config(look):
    cfg = dict(DEFAULT_CONFIG)
    path = os.path.join(look_dir(look), 'config.json')
    if os.path.exists(path):
        with open(path) as f:
            cfg.update({k: v for k, v in json.load(f).items() if not k.startswith('_')})
    return cfg
