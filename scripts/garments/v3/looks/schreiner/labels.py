"""Schreiner labels step (look override of scripts/unwrap_scan_garments.py).

The shared labels script assumes a hooded jacket with sleeves. The Schreiner
scan wears a sleeveless softshell vest (FHB JUSTUS) over a hoodie: the vest is
Worker_fabric_primary (one torso part, its folded hood lies on the back), the
hoodie sleeves and hood are Worker_neutral_upper (neutral, kept as scanned).
So this step only measures what unwrap.py needs:

  assets-src/schreiner-layout.json   torso axis, leg centre lines (z, cx, cy)
  assets-src/schreiner-labels.npz    raw face labels: vest 0 outer / 4 inward,
                                     trousers 0 leg -x / 1 leg +x, inward flag
  assets-src/schreiner-labels-{front,back}.png  debug splats

    blender -b --python scripts/garments/v3/looks/schreiner/labels.py -- \
        public/models/sobral-scan-schreiner.glb <ignored> assets-src/schreiner
"""
import json
import struct
import sys
import zlib

import bpy
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, _OUT_GLB, PREFIX = argv[0], argv[1], argv[2]


def world_faces(obj):
    me = obj.data
    mw = np.array(obj.matrix_world)
    nf = len(me.polygons)
    fc = np.zeros((nf, 3), np.float64); me.polygons.foreach_get('center', fc.ravel())
    fn = np.zeros((nf, 3), np.float64); me.polygons.foreach_get('normal', fn.ravel())
    co = np.zeros((len(me.vertices), 3), np.float64); me.vertices.foreach_get('co', co.ravel())
    return co @ mw[:3, :3].T + mw[:3, 3], fc @ mw[:3, :3].T + mw[:3, 3], fn @ mw[:3, :3].T


def moving_avg(a, k=5):
    return np.convolve(np.pad(a, k // 2, mode='edge'), np.ones(k) / k, mode='valid')


def png(path, a):
    a = np.ascontiguousarray(a.astype(np.uint8)); H, W = a.shape[:2]
    raw = b''.join(b'\x00' + a[y].tobytes() for y in range(H))
    def ch(t, b):
        return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
                           + ch(b'IDAT', zlib.compress(raw, 6)) + ch(b'IEND', b''))


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
objs = {o.name: o for o in bpy.data.objects if o.type == 'MESH'}

# vest: torso axis = mid of the y extent, inward faces by radial dot
vco, vfc, vfn = world_faces(objs['Worker_fabric_primary'])
yc = 0.5 * (vco[:, 1].min() + vco[:, 1].max())
rad = vfc[:, :2] - np.array([0.0, yc])
rad /= np.maximum(np.linalg.norm(rad, axis=1, keepdims=True), 1e-9)
v_in = (vfn[:, :2] * rad).sum(1) < -0.35
v_lab = np.where(v_in, 4, 0)

# trousers: legs split at x = 0, centre line per 4 cm slice
tco, tfc, tfn = world_faces(objs['Worker_trousers'])
legs = {}
t_lab = (tfc[:, 0] > 0).astype(np.int64)
t_in = np.zeros(len(tfc), bool)
for lab, side, name in ((0, -1, 'leg_negX'), (1, 1, 'leg_posX')):
    sel = tco[np.sign(tco[:, 0]) == side]
    zs, cx, cy = [], [], []
    for z in np.arange(sel[:, 2].min(), sel[:, 2].max(), 0.04):
        q = sel[(sel[:, 2] >= z) & (sel[:, 2] < z + 0.04)]
        if len(q) > 30:
            # robust extents: the hands / pocket flaps stick out on single slices
            x0, x1 = np.percentile(q[:, 0], [2, 98]); y0, y1 = np.percentile(q[:, 1], [2, 98])
            zs.append(z + 0.02); cx.append(0.5 * (x0 + x1)); cy.append(0.5 * (y0 + y1))
    legs[name] = {'centre_z': list(map(float, zs)), 'centre_x': list(map(float, moving_avg(np.array(cx)))),
                  'centre_y': list(map(float, moving_avg(np.array(cy))))}
    m = t_lab == lab
    c = np.stack([np.interp(tfc[m, 2], zs, legs[name]['centre_x']), np.interp(tfc[m, 2], zs, legs[name]['centre_y'])], 1)
    r = tfc[m, :2] - c
    r /= np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-9)
    t_in[np.flatnonzero(m)] = (tfn[m, :2] * r).sum(1) < -0.35

layout = {'torso_centre_y': float(yc), 'vest_z': [float(vco[:, 2].min()), float(vco[:, 2].max())], **legs}
json.dump(layout, open(PREFIX + '-layout.json', 'w'), indent=1)
np.savez_compressed(PREFIX + '-labels.npz', jacket_fc=vfc.astype(np.float32), jacket_lab=v_lab.astype(np.uint8),
                    trousers_fc=tfc.astype(np.float32), trousers_lab=t_lab.astype(np.uint8), trousers_in=t_in)

# debug splats (front: -y toward the viewer)
COLS = np.array([[230, 200, 60], [60, 140, 230], [230, 90, 60], [120, 200, 120], [90, 90, 90]], np.uint8)
for view, flip in (('front', 1), ('back', -1)):
    W, H = 400, 1000
    img = np.full((H, W, 3), 40, np.uint8); depth = np.full((H, W), np.inf)
    for fc, lab in ((vfc, v_lab), (tfc, np.where(t_in, 4, t_lab + 1))):
        X = ((flip * fc[:, 0] + 0.4) / 0.8 * W).astype(int).clip(0, W - 1)
        Y = ((0.97 - fc[:, 2]) / 1.94 * H).astype(int).clip(0, H - 1)
        dep = flip * fc[:, 1]
        for i in np.argsort(-dep):
            if dep[i] < depth[Y[i], X[i]]:
                depth[Y[i], X[i]] = dep[i]; img[Y[i], X[i]] = COLS[lab[i]]
    png(f'{PREFIX}-labels-{view}.png', img)
print('LABELS', PREFIX, 'torso yc', round(yc, 4), {k: len(v['centre_z']) for k, v in legs.items()})
