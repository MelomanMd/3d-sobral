"""Numbers and layout shared by the Schreiner look scripts (Blender and python3)."""
import json
import math
import os

LOOK = 'schreiner'
HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json')))

# PaintUV atlas: one vest torso chart (no sleeves: the hoodie is a separate
# neutral mesh), two leg charts, one lining chart, hardware swatches.
ATLAS_RECTS = {
    'torso':    (0.02, 0.50, 0.98, 0.985),
    'leg_negX': (0.02, 0.02, 0.40, 0.48),    # wearer's right
    'leg_posX': (0.42, 0.02, 0.80, 0.48),    # wearer's left
    'lining':   (0.82, 0.26, 0.98, 0.48),
    'extra':    (0.82, 0.02, 0.98, 0.24),
}
# hardware swatch tiles inside 'extra' (u0, v0, u1, v1), Blender v
SWATCH_UV = {
    'primary':   (0.835, 0.035, 0.865, 0.065),
    'secondary': (0.885, 0.035, 0.915, 0.065),
    'black_hw':  (0.935, 0.035, 0.965, 0.065),
    'brass':     (0.835, 0.090, 0.865, 0.120),
    'silver':    (0.885, 0.090, 0.915, 0.120),
    'fhb_lbl':   (0.835, 0.150, 0.905, 0.185),
}

TORSO_YC = 0.0162   # vest torso axis (y), assets-src/schreiner-layout.json


def smoothstep(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def vest_hem_z(phi_deg):
    """Vest hem height by angle around the torso (0 = front, 180 = back):
    piecewise smooth through config vest_hem_profile (level front, dropped back)."""
    a = abs(((phi_deg + 180.0) % 360.0) - 180.0)
    prof = CFG['vest_hem_profile']
    for (a0, z0), (a1, z1) in zip(prof[:-1], prof[1:]):
        if a <= a1:
            return z0 + (z1 - z0) * smoothstep(a0, a1, a)
    return prof[-1][1]


def cuff_z(phi_deg):
    """Trouser cuff height by angle around the leg (0 = front)."""
    a = abs(((phi_deg + 180.0) % 360.0) - 180.0)
    return CFG['trouser_cuff_front_z'] + (CFG['trouser_cuff_back_z'] - CFG['trouser_cuff_front_z']) * smoothstep(30.0, 80.0, a)
