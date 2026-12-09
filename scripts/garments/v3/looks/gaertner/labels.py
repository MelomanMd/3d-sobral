"""Gaertner labels step (override of scripts/unwrap_scan_garments.py).

The shared labels script is the full v1 SobralUV build for the Strassenbau
scan: it expects a `Worker_neutral_upper` shirt mesh, hi-vis photo colours for
its placket / lining passes and writes a uv1 GLB the v3 pipeline never reads.
The v3 unwrap only needs the jacket part split and the per-part centre lines,
so this look computes just those:

    assets-src/gaertner-labels.npz   jacket_fc / jacket_lab (0 torso, 1 sleeve -x,
                                     2 sleeve +x, 3 hood, 4 inside), trousers_*
    assets-src/gaertner-layout.json  parts[]: name, centre_x/y/z, radius
    assets-src/gaertner-labels-{front,back}.png   debug splats

    blender -b --python labels.py -- <src.glb> <unused out.glb> assets-src/gaertner
"""
import json
import math
import os
import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
src, _out_glb, out_prefix = argv[0], argv[1], argv[2]

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from v3_common import load_config  # noqa: E402
CFG = load_config('gaertner')

SLEEVE_TOP = CFG.get('label_sleeve_top', 0.50)
HOOD_Z = CFG.get('label_hood_z', 0.60)
INNER_DOT = -0.35

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
objs = {o.name: o for o in bpy.data.objects if o.type == 'MESH'}


def world_co(obj):
    co = np.empty(len(obj.data.vertices) * 3, np.float64)
    obj.data.vertices.foreach_get('co', co)
    m = np.array(obj.matrix_world)
    return co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def mesh_faces(obj, co):
    me = obj.data
    n = len(me.polygons)
    total = np.empty(n, np.int32); me.polygons.foreach_get('loop_total', total)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    fn = np.empty(n * 3, np.float64); me.polygons.foreach_get('normal', fn)
    fn = fn.reshape(-1, 3) @ np.array(obj.matrix_world)[:3, :3].T
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    lface = np.repeat(np.arange(n), total)
    fc = np.zeros((n, 3)); np.add.at(fc, lface, co[lv]); fc /= total[:, None]
    return lv, lface, fc, fn


def smooth_labels(lv, lface, co, labels, nlab, iters):
    key = np.round(co / 1e-4).astype(np.int64)
    _, weld = np.unique(key, axis=0, return_inverse=True)
    wl = weld.ravel()[lv]
    nv = wl.max() + 1
    for _ in range(iters):
        vv = np.zeros((nv, nlab)); np.add.at(vv, (wl, labels[lface]), 1)
        ff = np.zeros((labels.size, nlab)); np.add.at(ff, lface, vv[wl])
        labels = ff.argmax(1)
    return labels


def circle_fit(p):
    A = np.c_[2 * p[:, 0], 2 * p[:, 1], np.ones(len(p))]
    c = np.linalg.lstsq(A, (p ** 2).sum(1), rcond=None)[0]
    return c[0], c[1], math.sqrt(max(c[2] + c[0] ** 2 + c[1] ** 2, 0))


def moving_avg(a, k=3):
    return np.convolve(np.pad(a, k // 2, mode='edge'), np.ones(k) / k, mode='valid')


class Cyl:
    def __init__(self, name, zs, cx, cy, seam):
        self.name = name
        self.zs, self.cx, self.cy = np.asarray(zs, float), np.asarray(cx, float), np.asarray(cy, float)
        s = np.array(seam[:2], float); s /= np.linalg.norm(s)
        self.b1 = -s
        self.b2 = np.array([-self.b1[1], self.b1[0]])

    def centre(self, z):
        return np.stack([np.interp(z, self.zs, self.cx), np.interp(z, self.zs, self.cy)], -1)

    def coords(self, p):
        rad = p[:, :2] - self.centre(p[:, 2])
        return np.arctan2(rad @ self.b2, rad @ self.b1), p[:, 2].copy(), np.linalg.norm(rad, axis=1)

    def radial(self, p):
        rad = p[:, :2] - self.centre(p[:, 2])
        e = np.zeros_like(p)
        e[:, :2] = rad / np.maximum(np.linalg.norm(rad, axis=1), 1e-9)[:, None]
        return e


layout = []

# --- jacket --------------------------------------------------------------
jacket = objs['Worker_fabric_primary']
jco = world_co(jacket)
lv, lface, fc, fn = mesh_faces(jacket, jco)
nf = len(fc)
yc = 0.5 * (jco[:, 1].min() + jco[:, 1].max())
cyls = {0: Cyl('torso', [0, 1], [0, 0], [yc, yc], [0, -1]),
        3: Cyl('hood', [0, 1], [0, 0], [yc, yc], [0, -1])}
labels = np.zeros(nf, np.int64)
for side, lab in ((-1, 1), (1, 2)):
    zs = np.arange(jco[:, 2].min(), 0.34, 0.04)
    cs = []
    for z in zs:
        q = jco[(jco[:, 2] >= z) & (jco[:, 2] < z + 0.04) & (side * jco[:, 0] > CFG.get('label_sleeve_fit_x', 0.22))]
        cs.append(circle_fit(q[:, :2])[:2] if len(q) > 30 else (np.nan, np.nan))
    cs = np.array(cs)
    ok = ~np.isnan(cs[:, 0])
    zs, cs = zs[ok] + 0.02, cs[ok]
    zs = np.r_[zs, 0.42, SLEEVE_TOP]
    cx = np.r_[moving_avg(cs[:, 0]), side * 0.19, side * 0.175]
    cy = np.r_[moving_avg(cs[:, 1]), cs[-3:, 1].mean(), cs[-3:, 1].mean()]
    cyl = Cyl('sleeve_L' if side < 0 else 'sleeve_R', zs, cx, cy, [-side, 0])
    a, h, r = cyl.coords(fc)
    rmax = np.interp(fc[:, 2], [zs[0], 0.30, 0.42, SLEEVE_TOP], CFG.get('label_sleeve_rmax', [0.085, 0.085, 0.10, 0.11]))
    outward = (fn * cyl.radial(fc)).sum(1)
    sel = (fc[:, 2] < SLEEVE_TOP) & (r < rmax) & ((outward > 0) | (r < 0.04))
    labels[sel] = lab
    cyls[lab] = cyl
# hood: everything above HOOD_Z behind the neck (the open front collar stays torso)
labels[(fc[:, 2] > HOOD_Z) & (labels == 0) & (fc[:, 1] > CFG.get('label_hood_min_y', -1.0))] = 3
labels = smooth_labels(lv, lface, jco, labels, 4, 4)
out_dot = np.zeros(nf)
for lab, cyl in cyls.items():
    m = labels == lab
    out_dot[m] = (fn[m] * cyl.radial(fc[m])).sum(1)
jin = smooth_labels(lv, lface, jco, (out_dot < INNER_DOT).astype(np.int64), 2, 2) == 1
jacket_labels = np.where(jin, 4, labels)
for lab, cyl in cyls.items():
    m = labels == lab
    r = np.linalg.norm(fc[m, :2] - cyl.centre(fc[m, 2]), axis=1)
    layout.append(dict(name=cyl.name, centre_z=cyl.zs.tolist(), centre_x=cyl.cx.tolist(),
                       centre_y=cyl.cy.tolist(), radius=float(np.median(r)) if m.any() else 0.1))
jfc = fc

# --- trousers --------------------------------------------------------------
trousers = objs['Worker_trousers']
tco = world_co(trousers)
lv, lface, fc, fn = mesh_faces(trousers, tco)
tl = smooth_labels(lv, lface, tco, (fc[:, 0] > 0).astype(np.int64), 2, 3)
tcyl = {}
for lab, side in ((0, -1), (1, 1)):
    sel = tco[np.sign(tco[:, 0]) == side]
    zs = np.arange(sel[:, 2].min(), sel[:, 2].max(), 0.04)
    cx, cy, zz = [], [], []
    for z in zs:
        q = sel[(sel[:, 2] >= z) & (sel[:, 2] < z + 0.04)]
        if len(q) > 30:
            cx.append(0.5 * (q[:, 0].min() + q[:, 0].max()))
            cy.append(0.5 * (q[:, 1].min() + q[:, 1].max()))
            zz.append(z + 0.02)
    tcyl[lab] = Cyl('leg_L' if side < 0 else 'leg_R', zz, moving_avg(np.array(cx), 5), moving_avg(np.array(cy), 5), [-side, 0])
out_dot = np.zeros(len(fc))
for lab, cyl in tcyl.items():
    m = tl == lab
    out_dot[m] = (fn[m] * cyl.radial(fc[m])).sum(1)
tin = smooth_labels(lv, lface, tco, (out_dot < INNER_DOT).astype(np.int64), 2, 2) == 1
for lab, cyl in tcyl.items():
    m = tl == lab
    r = np.linalg.norm(fc[m, :2] - cyl.centre(fc[m, 2]), axis=1)
    layout.append(dict(name=cyl.name, centre_z=cyl.zs.tolist(), centre_x=cyl.cx.tolist(),
                       centre_y=cyl.cy.tolist(), radius=float(np.median(r))))

np.savez_compressed(out_prefix + '-labels.npz',
                    jacket_fc=jfc.astype(np.float32), jacket_lab=jacket_labels.astype(np.uint8),
                    trousers_fc=fc.astype(np.float32), trousers_lab=tl.astype(np.uint8), trousers_in=tin)
json.dump({'parts': layout}, open(out_prefix + '-layout.json', 'w'), indent=1)


def splat(co_f, lab, flip, path):
    W_, H_ = 400, 1000
    img = np.zeros((H_, W_, 4), np.float32); img[..., 3] = 1
    cols = np.array([[.9, .8, .1], [.1, .5, .9], [.9, .2, .2], [.6, .3, .9], [.15, .15, .15], [.2, .8, .3], [.9, .5, .1]])
    x = ((co_f[:, 0] * (-1 if flip else 1) + 0.4) / 0.8 * W_).astype(int)
    y = ((co_f[:, 2] + 1.0) / 2.0 * H_).astype(int)
    d = co_f[:, 1] * (-1 if flip else 1)
    ok = (x >= 0) & (x < W_) & (y >= 0) & (y < H_)
    idx = np.where(ok)[0][np.argsort(-d[ok])]
    img[y[idx], x[idx], :3] = cols[lab[idx]]
    im = bpy.data.images.new('splat', W_, H_)
    im.pixels.foreach_set(img.ravel())
    im.filepath_raw = path; im.file_format = 'PNG'; im.save()


allc = np.r_[jfc, fc]
alll = np.r_[jacket_labels, np.where(tin, 4, tl + 5)]
splat(allc, alll, False, out_prefix + '-labels-front.png')
splat(allc, alll, True, out_prefix + '-labels-back.png')
print('LABELS', {k: int((jacket_labels == k).sum()) for k in range(5)}, 'trousers inside', int(tin.sum()))
