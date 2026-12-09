"""Give a scan figure's jacket and trousers a clean second UV layout.

The photogrammetry atlas (TEXCOORD_0) is thousands of tiny islands, so no
mask authored in it can have clean edges. This script keeps the geometry and
TEXCOORD_0 untouched and adds TEXCOORD_1 ("SobralUV"): every garment part is
unwrapped as a cylinder around its own axis

    torso, hood/collar  vertical axis, seam at the front opening
    sleeves             wrist -> shoulder axis, seam under the arm
    legs                vertical axis per leg, seam on the inner leg

so u runs around the body part and v is the height along it. Horizontal
reflective bands become straight horizontal strips in this layout, which is
where the recolour mask is authored (scripts/author_garment_mask.py).

It also bakes the scan photo into the new layout (the reference to paint or
fit the mask against) and a part-id map.

    blender -b --python scripts/unwrap_scan_garments.py -- \
        public/models/sobral-scan-strassenbau.glb \
        public/models/sobral-scan-strassenbau-uv1.glb \
        assets-src/strassenbau            # writes -bake.png, -parts.png, -layout.json, -labels.npz

    # mobile GLB of the same figure, same layout (and so the same mask):
    blender -b --python scripts/unwrap_scan_garments.py -- \
        public/models/sobral-scan-strassenbau-mobile.glb \
        public/models/sobral-scan-strassenbau-mobile-uv1.glb \
        /tmp/strassenbau-mobile assets-src/strassenbau-layout.json
"""
import json
import os
import math
import sys

import bpy
from mathutils.kdtree import KDTree
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
src, out_glb, out_prefix = argv[0], argv[1], argv[2]
# Optional 4th argument: a -layout.json to reuse (e.g. for the mobile GLB of
# the same figure), so both meshes share one SobralUV layout and one mask.
ref_layout = json.load(open(argv[3])) if len(argv) > 3 else None
SIZE = 2048
PAD = 0.012  # padding between parts, in UV units
KEEP_STRIP = 0.02  # top strip of the layout left free: inward faces map there
KEEP_UV = (0.99, 0.99)  # one spot for all lining/inside faces (primary, flat)
SEC_UV = (0.97, 0.99)   # one spot for faces painted secondary (face paint)
HIDDEN_NAVY = False     # hidden navy faces -> SEC_UV (off: doubled scan layers show through)
INNER_VISIBLE_TOL = 0.008  # m: inward face this close to the outermost surface is outside
FACEPAINT_NORMAL_MIN = 0.3  # face paint: face normal . picked surface normal
SPIKE_FIX = True    # long faces across a secondary edge -> primary (reads the zone map)
SPIKE_EDGE_X = 2.5  # x median longest edge
SPIKE_EDGE_MIN = 0.005  # m
SPIKE_FOLD = 0.35   # uv/3D scale below this x median = folded face
SPIKE_STRETCH = 3.0  # uv/3D scale above this x median = seam-straddling face
SPIKE_LONG = False  # long faces across an edge -> primary (off: cuts teeth into big-face areas)
SPIKE_VOTE_Q = 0.5  # flip a face when fewer than this share of neighbours agree
SPIKE_VOTE_R = 0.015  # m: 3D vote radius
SPIKE_VOTE_ITERS = 4
SPIKE_VOTE_PX = 30  # zone-map px around a panel edge where faces vote
SPIKE_NEAR_PX = 8   # zone-map px: 'near a secondary edge'
MOBILE_FROM_DESKTOP = True  # mobile faces take their zone from the desktop build
MOBILE_VOTE = False  # the 3D vote on the mobile mesh (off: DESKTOP-MATCH does it with a corner check)
MOBILE_MATCH_M = 0.01  # m: farthest desktop face that counts as the same surface
WELD_DIST_MOBILE = 0.0012  # m: the coarse mobile scan has wider seam gaps
WELD_DIST = 0.0004  # m: weld split seam vertices closer than this
HIDDEN_WON = 0.25  # faces that won less of their texels than this are hidden
PHOTO_FACE = True       # visible lining faces take their zone from their own photo colour
PHOTO_FACE_Z = 0.555     # m (world z): collar / hood rim at the neck counts as lining
PHOTO_FACE_BLUE = 0.005  # very dark navy has only a slight blue excess
PHOTO_FACE_COVER = 0.005  # m: a surface this close in front = doubled layer, leave it
PHOTO_FACE_R = 0.012    # m: neighbourhood for the agreement check
PHOTO_FACE_DARK = 0.22   # collar zone: a photo this dark with more blue than red is the navy lining
PHOTO_FACE_AGREE = 0.6  # share of neighbours (by area) with the same photo colour
SMOOTH_FACES = True     # majority filter along navy face-paint edges (desktop)
SMOOTH_R = 0.010        # m (scan units, the figure is ~0.75 tall): strips / notches narrower than this go
SMOOTH_NEAR = 0.03      # m: only faces this close to navy face paint
SMOOTH_Q = 0.6          # flip when this share of neighbours (by area) disagrees
SMOOTH_ITERS = 3
SMOOTH_FOLD_SHARE = 0.25  # own-side neighbours below this share of all = fold strip
SMOOTH_FOLD_Q = 0.7       # fold strips flip only on a clear majority
SMOOTH_PHOTO_KEEP = False  # yellow-photo faces never go navy (off: the per-face photo is unreliable here and it undid the edge cleanup; the placket is navy in the zone map itself)
SMOOTH_PHOTO_PRI = False  # navy faces inside a yellow photo area -> primary (off: the per-face photo is yellow over large navy areas, panels broke up)
SMOOTH_PHOTO_Q = 0.6      # share of same-side neighbours (by area) yellow in the photo
SMOOTH_LAYER = True       # doubled layer under / over navy face paint -> navy
SMOOTH_LAYER_D = 0.004    # m: search radius for the other layer
SMOOTH_LAYER_MIN = 0.0003  # m: offset along the normal (else it is the same sheet)
SMOOTH_LAYER_T = 0.0015   # m: sideways offset at most (footprints overlap)
NO_SECONDARY_MESHES = ()  # meshes without a secondary colour (off: the QRUX jacket has navy panels)
PLACKET = True            # the yellow zip placket between the navy yoke and the shirt stays primary
PLACKET_MESH = 'Worker_neutral_upper'  # the shirt the jacket opens onto
PLACKET_D = 0.022         # m: jacket faces this close to the shirt (the placket is ~20 mm wide in scan units)
PLACKET_Z = (0.30, 0.645) # m (world z): chest height, below the collar
PLACKET_R = 0.008         # m: neighbourhood of the photo majority
PLACKET_YEL = 0.5         # share of that neighbourhood (by area) hi-vis yellow in the photo
SEC_FIELD = True          # navy-spot faces -> per-vertex navy share (_SobralSec): smooth contour in the shader
SEC_FIELD_R = 0.005       # m: field radius on the desktop scan
SEC_FIELD_R_MOBILE = 0.008  # m: on the coarse mobile scan
SEC_FIELD_ONLY = ('Worker_fabric_primary',)  # mobile meshes where the field alone draws navy (the trousers keep the zone map's straight panel edges)
SEC_FIELD_SHEET = 0.0015  # m: neighbours farther off the vertex's tangent plane are another layer
PHOTO_FACE_TO_PRIMARY = False  # yellow-photo faces on navy -> primary (off: per-face photo is noisy, specks)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)  # no vertex merge: keep the glTF vertex layout


def world_co(obj):
    co = np.empty(len(obj.data.vertices) * 3, np.float64)
    obj.data.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    m = np.array(obj.matrix_world)
    return co @ m[:3, :3].T + m[:3, 3]


def mesh_faces(obj, co):
    me = obj.data
    n = len(me.polygons)
    start = np.empty(n, np.int32); me.polygons.foreach_get('loop_start', start)
    total = np.empty(n, np.int32); me.polygons.foreach_get('loop_total', total)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    fn = np.empty(n * 3, np.float64); me.polygons.foreach_get('normal', fn)
    m = np.array(obj.matrix_world)[:3, :3]
    fn = fn.reshape(-1, 3) @ m.T
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    lface = np.repeat(np.arange(n), total)
    fc = np.zeros((n, 3))
    np.add.at(fc, lface, co[lv])
    fc /= total[:, None]
    return lv, lface, fc, fn


def smooth_labels(lv, lface, co, labels, nlab, iters):
    """Majority vote over faces sharing a (position-welded) vertex."""
    key = np.round(co / 1e-4).astype(np.int64)
    _, weld = np.unique(key, axis=0, return_inverse=True)
    weld = weld.ravel()
    wl = weld[lv]
    nv = weld.max() + 1
    for _ in range(iters):
        vv = np.zeros((nv, nlab))
        np.add.at(vv, (wl, labels[lface]), 1)
        ff = np.zeros((labels.size, nlab))
        np.add.at(ff, lface, vv[wl])
        labels = ff.argmax(1)
    return labels


def unit(v):
    v = np.asarray(v, np.float64)
    return v / np.linalg.norm(v)


def circle_fit(p):
    A = np.c_[2 * p[:, 0], 2 * p[:, 1], np.ones(len(p))]
    c = np.linalg.lstsq(A, (p ** 2).sum(1), rcond=None)[0]
    return c[0], c[1], math.sqrt(max(c[2] + c[0] ** 2 + c[1] ** 2, 0))


def moving_avg(a, k=3):
    pad = np.pad(a, k // 2, mode='edge')
    return np.convolve(pad, np.ones(k) / k, mode='valid')


class Cyl:
    """Cylindrical unwrap around a vertical centre curve c(z).

    Body parts hang roughly vertically, so the angle is taken in the xy plane
    around the part's centre at that height and v is the height. u = angle * R.
    """

    def __init__(self, name, zs, cx, cy, seam):
        self.name = name
        self.zs, self.cx, self.cy = np.asarray(zs), np.asarray(cx), np.asarray(cy)
        s = unit([seam[0], seam[1], 0.0])
        self.b1 = -s[:2]                       # angle 0 opposite the seam
        self.b2 = np.array([-self.b1[1], self.b1[0]])

    def centre(self, z):
        return np.stack([np.interp(z, self.zs, self.cx), np.interp(z, self.zs, self.cy)], -1)

    def coords(self, p):
        rad = p[:, :2] - self.centre(p[:, 2])
        a = np.arctan2(rad @ self.b2, rad @ self.b1)
        return a, p[:, 2].copy(), np.linalg.norm(rad, axis=1)

    def radial(self, p):
        rad = p[:, :2] - self.centre(p[:, 2])
        e = np.zeros_like(p)
        e[:, :2] = rad / np.maximum(np.linalg.norm(rad, axis=1), 1e-9)[:, None]
        return e


def face_unwrap(cyl, p, lface, nfaces):
    a, h, r = cyl.coords(p)
    # Keep each face on one side of the seam: unwrap its loop angles around
    # the face's first loop.
    first = np.full(nfaces, lface.size, np.int64)
    np.minimum.at(first, lface, np.arange(lface.size))
    first = np.minimum(first, lface.size - 1)
    a0 = a[first[lface]]
    a = a0 + (a - a0 + math.pi) % (2 * math.pi) - math.pi
    return a, h, r


INNER_DOT = -0.35  # face normal . radial below this: lining / inside -> keep photo
ref_labels = np.load(argv[3].replace('-layout.json', '-labels.npz')) if ref_layout else None


def transfer_labels(kind, fc_):
    """Labels (part, inner flag) of the nearest face of the reference mesh."""
    from mathutils.kdtree import KDTree
    rfc = ref_labels[kind + '_fc']
    tree = KDTree(len(rfc))
    for i, c in enumerate(rfc):
        tree.insert(c.tolist(), i)
    tree.balance()
    idx = np.array([tree.find(c.tolist())[1] for c in fc_])
    if kind == 'jacket':
        lab = ref_labels['jacket_lab'][idx].astype(np.int64)
        return np.where(lab == 4, 0, lab), lab == 4
    return ref_labels['trousers_lab'][idx].astype(np.int64).clip(0, 1), ref_labels['trousers_in'][idx]

parts = []  # dicts: obj, faces mask, cyl
inner = {}  # mesh name -> face mask of inward faces
objs = {o.name: o for o in bpy.data.objects if o.type == 'MESH'}

# --- Jacket -----------------------------------------------------------------
jacket = objs['Worker_fabric_primary']
jco = world_co(jacket)
lv, lface, fc, fn = mesh_faces(jacket, jco)
nf = len(fc)
yc = 0.5 * (jco[:, 1].min() + jco[:, 1].max())
torso = Cyl('torso', [0, 1], [0, 0], [yc, yc], [0, -1])
hood = Cyl('hood', [0, 1], [0, 0], [yc, yc], [0, -1])
labels = np.zeros(nf, np.int64)  # 0 torso, 1 sleeve -x, 2 sleeve +x, 3 hood
cyls = {0: torso, 3: hood}
SLEEVE_TOP = 0.50
for side, lab in ((-1, 1), (1, 2)):
    # Sleeve centre per height: circle fit to the outer half of the sleeve
    # (|x| beyond the torso) where that is unambiguous, held above.
    zs = np.arange(jco[:, 2].min(), 0.34, 0.04)
    cs = []
    for z in zs:
        q = jco[(jco[:, 2] >= z) & (jco[:, 2] < z + 0.04) & (side * jco[:, 0] > 0.22)]
        cs.append(circle_fit(q[:, :2])[:2] if len(q) > 30 else (np.nan, np.nan))
    cs = np.array(cs)
    ok = ~np.isnan(cs[:, 0])
    zs, cs = zs[ok] + 0.02, cs[ok]
    # Upper arm swings in towards the shoulder joint.
    zs = np.r_[zs, 0.42, SLEEVE_TOP]
    cx = np.r_[moving_avg(cs[:, 0]), side * 0.19, side * 0.175]
    cy = np.r_[moving_avg(cs[:, 1]), cs[-3:, 1].mean(), cs[-3:, 1].mean()]
    cyl = Cyl('sleeve_L' if side < 0 else 'sleeve_R', zs, cx, cy, [-side, 0])
    a, h, r = cyl.coords(fc)
    rmax = np.interp(fc[:, 2], [zs[0], 0.30, 0.42, SLEEVE_TOP], [0.085, 0.085, 0.10, 0.11])
    outward = (fn * cyl.radial(fc)).sum(1)
    sel = (fc[:, 2] < SLEEVE_TOP) & (r < rmax) & (np.abs(outward) > 0.0) & \
          ((outward > 0) | (r < 0.04))
    labels[sel] = lab
    cyls[lab] = cyl
labels[(fc[:, 2] > 0.56) & (labels == 0)] = 3
labels = smooth_labels(lv, lface, jco, labels, 4, 4)
out_dot = np.zeros(nf)
for lab, cyl in cyls.items():
    m = labels == lab
    out_dot[m] = (fn[m] * cyl.radial(fc[m])).sum(1)
jin = smooth_labels(lv, lface, jco, (out_dot < INNER_DOT).astype(np.int64), 2, 2) == 1
if ref_layout:
    labels, jin = transfer_labels('jacket', fc)
inner[jacket.name] = jin
for lab, cyl in cyls.items():
    parts.append(dict(obj=jacket, co=jco, lv=lv, lface=lface, faces=(labels == lab) & ~jin,
                      inner=(labels == lab) & jin, cyl=cyl))
jacket_labels = np.where(jin, 4, labels)
jco_f = mesh_faces(jacket, jco)[2]

# --- Trousers ---------------------------------------------------------------
trousers = objs['Worker_trousers']
tco = world_co(trousers)
lv, lface, fc, fn = mesh_faces(trousers, tco)
tl = (fc[:, 0] > 0).astype(np.int64)
tl = smooth_labels(lv, lface, tco, tl, 2, 3)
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
    tcyl[lab] = Cyl('leg_L' if side < 0 else 'leg_R', zz, moving_avg(np.array(cx), 5),
                    moving_avg(np.array(cy), 5), [-side, 0])
out_dot = np.zeros(len(fc))
for lab, cyl in tcyl.items():
    m = tl == lab
    out_dot[m] = (fn[m] * cyl.radial(fc[m])).sum(1)
tin = smooth_labels(lv, lface, tco, (out_dot < INNER_DOT).astype(np.int64), 2, 2) == 1
if ref_layout:
    tl, tin = transfer_labels('trousers', fc)
inner[trousers.name] = tin
for lab, cyl in tcyl.items():
    parts.append(dict(obj=trousers, co=tco, lv=lv, lface=lface, faces=(tl == lab) & ~tin,
                      inner=(tl == lab) & tin, cyl=cyl))
trouser_labels = np.where(tin, 4, tl + 5)
tco_f = fc
if not ref_layout:
    # Face labels for meshes that reuse this layout (the mobile GLB): they
    # take the part of the nearest face here, so both split the same way.
    np.savez_compressed(out_prefix + '-labels.npz',
                        jacket_fc=jco_f.astype(np.float32), jacket_lab=jacket_labels.astype(np.uint8),
                        trousers_fc=tco_f.astype(np.float32), trousers_lab=(trouser_labels - 5).clip(0, 255).astype(np.uint8),
                        trousers_in=tin)

# Debug: orthographic front/back splat of the part labels.
def splat(co_f, lab, flip):
    W_, H_ = 400, 1000
    img = np.zeros((H_, W_, 3), np.float32)
    depth = np.full((H_, W_), np.inf)
    cols = np.array([[.9, .8, .1], [.1, .5, .9], [.9, .2, .2], [.6, .3, .9], [.15, .15, .15],
                     [.2, .8, .3], [.9, .5, .1]])
    x = ((co_f[:, 0] * (-1 if flip else 1) + 0.4) / 0.8 * W_).astype(int)
    y = ((co_f[:, 2] + 1.0) / 2.0 * H_).astype(int)
    d = co_f[:, 1] * (-1 if flip else 1)
    ok = (x >= 0) & (x < W_) & (y >= 0) & (y < H_)
    idx = np.where(ok)[0][np.argsort(-d[ok])]  # far first, near last
    img[y[idx], x[idx]] = cols[lab[idx]]
    return img
# --- Per-part (u, v) in metres ----------------------------------------------
if ref_layout:
    by_name = {rp['name']: rp for rp in ref_layout['parts']}
    for p in parts:
        rp = by_name[p['cyl'].name]
        p['cyl'].zs, p['cyl'].cx, p['cyl'].cy = map(np.asarray, (rp['centre_z'], rp['centre_x'], rp['centre_y']))
        p['ref'] = rp

for p in parts:
    lmask = p['faces'][p['lface']]
    a, h, r = face_unwrap(p['cyl'], p['co'][p['lv']], p['lface'], len(p['faces']))
    R = p['ref']['radius'] if ref_layout else float(np.median(r[lmask]))
    p['R'] = R
    p['r'] = r
    p['lmask'] = lmask
    p['u'] = a * R
    p['v'] = h
    p['bbox'] = (float(p['u'][lmask].min()), float(p['v'][lmask].min()),
                 float(p['u'][lmask].max()), float(p['v'][lmask].max()))

# --- Shelf packing into the unit square --------------------------------------
def pack(scale):
    order = sorted(range(len(parts)), key=lambda i: -(parts[i]['bbox'][3] - parts[i]['bbox'][1]))
    x = y = row_h = 0.0
    place = {}
    for i in order:
        u0, v0, u1, v1 = parts[i]['bbox']
        w_, h_ = (u1 - u0) * scale, (v1 - v0) * scale
        if x + w_ > 1 - PAD:
            x, y, row_h = 0.0, y + row_h + PAD, 0.0
        place[i] = (x + PAD, y + PAD)
        x += w_ + PAD
        row_h = max(row_h, h_)
    return place, y + row_h + 2 * PAD


if ref_layout:
    scale = ref_layout['scale']
    place = {}
    for i, p in enumerate(parts):
        rp = p['ref']
        p['bbox'] = (rp['u0'], rp['v0'], rp['u0'] + rp['size'][0] / scale, rp['v0'] + rp['size'][1] / scale)
        place[i] = tuple(rp['origin'])
else:
    lo, hi = 0.1, 2.0
    for _ in range(40):
        mid = (lo + hi) / 2
        _, used_h = pack(mid)
        lo, hi = (mid, hi) if used_h <= 1 - KEEP_STRIP else (lo, mid)
    scale = lo
    place, _ = pack(scale)
print(f'LAYOUT scale={scale:.4f} uv/m -> {scale * SIZE / 1000:.3f} px/mm at {SIZE}px')

layout = {'size': SIZE, 'scale': scale, 'keep_uv': KEEP_UV, 'sec_uv': SEC_UV, 'parts': []}
uv1 = {}
for i, p in enumerate(parts):
    u0, v0, u1, v1 = p['bbox']
    ox, oy = place[i]
    U = (p['u'] - u0) * scale + ox
    V = (p['v'] - v0) * scale + oy
    name = p['obj'].name
    if name not in uv1:
        uv1[name] = np.tile(KEEP_UV, (len(p['lv']), 1))
    uv1[name][p['lmask']] = np.stack([U, V], 1)[p['lmask']]
    p['UV'] = np.stack([U, V], 1)
    layout['parts'].append({
        'id': i + 1, 'name': p['cyl'].name, 'mesh': name, 'radius': p['R'],
        'origin': [ox, oy], 'size': [(u1 - u0) * scale, (v1 - v0) * scale],
        'u0': u0, 'v0': v0,
        'centre_z': np.asarray(p['cyl'].zs).tolist(), 'centre_x': np.asarray(p['cyl'].cx).tolist(),
        'centre_y': np.asarray(p['cyl'].cy).tolist(),
    })
    print(f"PART {p['cyl'].name:9s} faces={int(p['faces'].sum()):6d} R={p['R']:.3f} "
          f"size={(u1 - u0):.3f}x{(v1 - v0):.3f} m")

for name, uv in uv1.items():
    me = objs[name].data
    render_uv = me.uv_layers[0]
    layer = me.uv_layers.new(name='SobralUV')
    layer.data.foreach_set('uv', uv.astype(np.float32).ravel())
    me.uv_layers.active = render_uv
    render_uv.active_render = True

# --- Bake: scan photo and part ids into the new layout ----------------------
image = None
for node in jacket.data.materials[0].node_tree.nodes:
    if node.type == 'TEX_IMAGE' and node.image and 'BASE' in (node.label or '').upper():
        image = node.image
assert image, 'no base colour atlas'
iw, ih = image.size
px = np.empty(iw * ih * 4, np.float32)
image.pixels.foreach_get(px)
photo = px.reshape(ih, iw, 4)[:, :, :3]

bake = np.zeros((SIZE, SIZE, 3), np.float32)
pid = np.zeros((SIZE, SIZE), np.uint8)
rbuf = np.full((SIZE, SIZE), -1.0)  # outermost surface wins where layers overlap
for i, p in enumerate(parts):
    me = p['obj'].data
    me.calc_loop_triangles()
    tl_ = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get('loops', tl_)
    tl_ = tl_.reshape(-1, 3)
    tp = np.empty(len(me.loop_triangles), np.int32)
    me.loop_triangles.foreach_get('polygon_index', tp)
    keep = p['faces'][tp]
    tl_ = tl_[keep]
    uv0 = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[0].data.foreach_get('uv', uv0)
    uv0 = uv0.reshape(-1, 2)
    U1 = uv1[p['obj'].name] * SIZE
    tri_face = tp[keep]
    p['tri_stats'] = stats = np.zeros((len(tl_), 5))  # inside, won, rgb sum
    for ti, tri in enumerate(tl_):
        t1 = U1[tri]
        xmin, ymin = np.floor(t1.min(0)).astype(int)
        xmax, ymax = np.ceil(t1.max(0)).astype(int)
        xmin, ymin = max(xmin, 0), max(ymin, 0)
        xmax, ymax = min(xmax, SIZE - 1), min(ymax, SIZE - 1)
        if xmax < xmin or ymax < ymin:
            continue
        (x0, y0), (x1, y1), (x2, y2) = t1
        d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(d) < 1e-12:
            continue
        ys, xs = np.mgrid[ymin:ymax + 1, xmin:xmax + 1] + 0.5
        a = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) / d
        b = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) / d
        c = 1 - a - b
        e = -0.6 / max(abs(d) ** 0.5, 1)
        inside = (a >= e) & (b >= e) & (c >= e)
        if not inside.any():
            continue
        t0 = uv0[tri]
        su = a * t0[0, 0] + b * t0[1, 0] + c * t0[2, 0]
        sv = a * t0[0, 1] + b * t0[1, 1] + c * t0[2, 1]
        sx = np.clip((su * iw).astype(int), 0, iw - 1)
        sy = np.clip((sv * ih).astype(int), 0, ih - 1)
        sl = (slice(ymin, ymax + 1), slice(xmin, xmax + 1))
        rr = p['r'][tri]
        rp = a * rr[0] + b * rr[1] + c * rr[2]
        win = inside & (rp > rbuf[sl])
        stats[ti, 0] = inside.sum()
        stats[ti, 1] = win.sum()
        stats[ti, 2:] = photo[sy, sx][inside].sum(0)
        if not win.any():
            continue
        rbuf[sl][win] = rp[win]
        bake[sl][win] = photo[sy, sx][win]
        pid[sl][win] = i + 1
    p['tri_face'] = tri_face

# Inward-facing faces are lining only when an outer surface covers them. In
# scan creases on the outside (hood, shoulders) they are the outermost surface
# at their place in the layout: those take their normal uv1, so they show the
# garment colour instead of a dark lining speck.
for i, p in enumerate(parts):
    inn = np.where(p['inner'])[0]
    if not len(inn):
        continue
    nfac = len(p['faces'])
    cnt = np.bincount(p['lface'], minlength=nfac).astype(np.float64)
    cu = np.bincount(p['lface'], p['UV'][:, 0], nfac) / np.maximum(cnt, 1)
    cv = np.bincount(p['lface'], p['UV'][:, 1], nfac) / np.maximum(cnt, 1)
    cr = np.bincount(p['lface'], p['r'], nfac) / np.maximum(cnt, 1)
    tx = np.clip((cu[inn] * SIZE).astype(int), 0, SIZE - 1)
    ty = np.clip((cv[inn] * SIZE).astype(int), 0, SIZE - 1)
    vis = (pid[ty, tx] == i + 1) & (cr[inn] >= rbuf[ty, tx] - INNER_VISIBLE_TOL)
    fvis = np.zeros(nfac, bool)
    fvis[inn[vis]] = True
    lm = fvis[p['lface']]
    uv1[p['obj'].name][lm] = p['UV'][lm]
    print(f"INNER {p['cyl'].name}: {len(inn)} inward faces, {int(vis.sum())} on the outside -> garment uv")

# Faces hidden under another surface of the same part (collar and hood
# insides, folded linings) cannot show their own colour in the layout: the
# outer surface took those texels. When their own photo is navy/black
# contrast fabric, they move to the lining spot (secondary in the zone map).
moved = {}
for p in parts:
    name = p['obj'].name
    st, tf = p['tri_stats'], p['tri_face']
    nfac = len(p['faces'])
    acc = np.zeros((nfac, 5))
    np.add.at(acc, tf, st)
    seen = acc[:, 0] > 0
    won = acc[:, 1] / np.maximum(acc[:, 0], 1)
    rgb = acc[:, 2:] / np.maximum(acc[:, 0], 1)[:, None]
    mxc = rgb.max(1)
    navy = rgb[:, 2] > np.maximum(rgb[:, 0], rgb[:, 1]) + 0.06  # navy, not black shadow
    hide = seen & (won < HIDDEN_WON) & navy & (mxc < 0.30) & HIDDEN_NAVY
    if name == 'Worker_trousers':  # waist under the jacket hem: shadow, not navy
        fz = np.zeros(nfac)
        np.add.at(fz, p['lface'], p['co'][p['lv'], 2])
        fz /= np.maximum(np.bincount(p['lface'], minlength=nfac), 1)
        hide &= fz < fz[p['faces']].max() - 0.12
    if hide.any():
        lm = hide[p['lface']]
        lm &= p['lmask']
        uv1[name][lm] = SEC_UV
        moved[name] = moved.get(name, 0) + int(hide.sum())
# uv1 before any face is moved to a flat spot: meshes without a secondary
# zone go back to it at the end (the zone map is primary there, with shading).
uv1_base = {k: v.copy() for k, v in uv1.items()}
# Zip placket: a ~15 mm hi-vis strip runs between the navy chest yoke and the
# shirt. The yoke face paint and its outline swallow it (it is thinner than
# the paint radius and the smoothing filter), so it is found from geometry:
# jacket faces right next to the shirt mesh, at chest height, in a
# neighbourhood that is mostly yellow in the photo (the navy collar lining at
# the neck is not). These faces are never painted secondary.
placket = {}
if PLACKET and 'Worker_fabric_primary' in objs and PLACKET_MESH in objs:
    obj = objs['Worker_fabric_primary']
    co_w = world_co(obj)
    lv_, lface_, fc_, fn_ = mesh_faces(obj, co_w)
    nf = len(fc_)
    sco = world_co(objs[PLACKET_MESH])
    stree = KDTree(len(sco))
    for k, c in enumerate(sco):
        stree.insert(c.tolist(), k)
    stree.balance()
    zr = (fc_[:, 2] > PLACKET_Z[0]) & (fc_[:, 2] < PLACKET_Z[1])
    dsh = np.full(nf, 1.0)
    for k in np.where(zr)[0]:
        dsh[k] = stree.find(fc_[k].tolist())[2]
    cand = zr & (dsh < PLACKET_D)
    uv0 = np.empty(len(obj.data.loops) * 2, np.float32); obj.data.uv_layers[0].data.foreach_get('uv', uv0)
    uv0 = uv0.reshape(-1, 2)
    px0 = np.clip((uv0[:, 0] % 1.0 * iw).astype(int), 0, iw - 1)
    py0 = np.clip((uv0[:, 1] % 1.0 * ih).astype(int), 0, ih - 1)
    cntf = np.bincount(lface_, minlength=nf)
    rgb = np.zeros((nf, 3)); np.add.at(rgb, lface_, photo[py0, px0]); rgb /= np.maximum(cntf, 1)[:, None]
    pyel = (rgb[:, 0] > 0.50) & (rgb[:, 1] > 0.50) & (rgb[:, 2] < 0.45)
    first = np.searchsorted(lface_, np.arange(nf))
    a3 = 0.5 * np.linalg.norm(np.cross(co_w[lv_[first + 1]] - co_w[lv_[first]],
                                       co_w[lv_[first + 2]] - co_w[lv_[first]]), axis=1)
    ctree = KDTree(int(cand.sum()))
    cidx = np.where(cand)[0]
    for j, k in enumerate(cidx):
        ctree.insert(fc_[k].tolist(), j)
    ctree.balance()
    plk = np.zeros(nf, bool)
    for k in cidx:
        idx = cidx[[j for _, j, _ in ctree.find_range(fc_[k].tolist(), PLACKET_R)]]
        idx = idx[(fn_[idx] @ fn_[k]) > 0.3]
        w = a3[idx]
        if w.sum() > 0 and (w * pyel[idx]).sum() / w.sum() >= PLACKET_YEL:
            plk[k] = True
    placket['Worker_fabric_primary'] = plk
    print(f'PLACKET: {int(cand.sum())} jacket faces within {PLACKET_D * 1000:.0f} mm of the shirt, '
          f'{int(plk.sum())} in a yellow neighbourhood -> never secondary')
# Per-face paint (<prefix>-facepaint.json, shared with the mobile run): 3D
# points picked in the viewer (mesh-local glTF, y up). Faces near them move to
# the lining spot, so regions where the layout overlaps itself (folded collar
# over the shoulder) or thin seam faces with far-away uv1 still come out
# solid secondary without touching other surfaces.
fp_path = (argv[3].replace('-layout.json', '-facepaint.json') if ref_layout
           else out_prefix + '-facepaint.json')
if os.path.exists(fp_path):
    fp = json.load(open(fp_path))
    rad = fp.get('radius_m', 0.006)
    # Outlines first, from the layout as it is before any face moves: each
    # dense outline point gets the uv1 of its nearest face (inverse-distance
    # blend of the face's corners); the mask script paints them as a stroke.
    if not ref_layout:
        outline = []
        for reg in fp['regions']:
            if not reg.get('outline_points'):
                continue
            obj = objs[reg['mesh']]
            co_w = world_co(obj)
            lv_, lface_, fc_, _ = mesh_faces(obj, co_w)
            tree = KDTree(len(fc_))
            for k, c in enumerate(fc_):
                tree.insert(c.tolist(), k)
            tree.balance()
            first = np.searchsorted(lface_, np.arange(len(fc_)))
            last = np.searchsorted(lface_, np.arange(len(fc_)), side='right')
            uvs = []
            for x, y, z in reg['outline_points']:
                q = np.array((x, -z, y))
                k = tree.find(q.tolist())[1]
                if reg['zone'] == 'secondary' and obj.name in placket and placket[obj.name][k]:
                    continue
                loops = np.arange(first[k], last[k])
                uvl = uv1[obj.name][loops]
                if np.allclose(uvl, KEEP_UV) or np.allclose(uvl, SEC_UV):
                    continue
                w = 1 / (np.linalg.norm(co_w[lv_[loops]] - q, axis=1) + 1e-4)
                u, v = (uvl * w[:, None]).sum(0) / w.sum()
                uvs.append([round(float(u), 5), round(float(1 - v), 5)])  # glTF orientation
            outline.append({'name': reg['name'] + ' (outline)', 'zone': reg['zone'], 'uv': uvs})
            print(f"OUTLINE {reg['name']}: {len(uvs)} samples")
        with open(out_prefix + '-outline.json', 'w') as f:
            json.dump({'strokes': outline}, f, separators=(',', ':'))
    for reg in fp['regions']:
        if reg.get('only_reuse_layout') and not ref_layout:
            continue
        obj = objs[reg['mesh']]
        co_w = world_co(obj)
        lv_, lface_, fc_, fn_ = mesh_faces(obj, co_w)
        tree = KDTree(len(fc_))
        for k, c in enumerate(fc_):
            tree.insert(c.tolist(), k)
        tree.balance()
        hit = np.zeros(len(fc_), bool)
        pts_ = [pt[:3] for pt in reg['points']]
        nrm_ = [(pt[3], -pt[5], pt[4]) if len(pt) >= 6 else None for pt in reg['points']]
        qs = [(x, -z, y) for x, y, z in pts_]  # glTF y-up -> Blender z-up
        dists = [tree.find(q)[2] for q in qs]
        # coarser meshes (mobile) have larger faces: widen the radius with them
        r_eff = max(reg.get('radius_m', rad), 2.0 * float(np.median(dists)))
        for q, nq in zip(qs, nrm_):
            for _, k, _ in tree.find_range(q, r_eff):
                if nq is None or float(np.dot(fn_[k], nq)) > FACEPAINT_NORMAL_MIN:
                    hit[k] = True
        if reg['zone'] == 'secondary' and obj.name in placket:
            hit &= ~placket[obj.name]
        lm = hit[lface_]
        uv1[obj.name][lm] = SEC_UV
        print(f"FACEPAINT {reg['name']}: {int(hit.sum())} faces "
              f"(point-to-face median {np.median(dists) * 1000:.1f} mm, radius {r_eff * 1000:.1f} mm)")
        moved.setdefault(obj.name, 0)
# Spike faces: the scan has long, thin triangles across some panel edges
# (the SYMC strip on the back shoulder). A face whose corners fall on both
# sides of a secondary edge in the zone map draws a sharp navy wedge into the
# yellow. Such faces, when long, go to the lining spot (primary, flat).
zones_png = os.path.join(os.path.dirname(os.path.abspath(argv[1])), 'masks',
                         os.path.basename(argv[3].replace('-layout.json', '') if ref_layout else out_prefix)
                         + '-zones.png')
if SPIKE_FIX and os.path.exists(zones_png):
    img = bpy.data.images.load(zones_png)
    W_, H_ = img.size
    px = np.empty(W_ * H_ * 4, np.float32)
    img.pixels.foreach_get(px)
    Bmap = px.reshape(H_, W_, 4)[:, :, 2]  # bottom-up rows = Blender uv v up
    Gmap = px.reshape(H_, W_, 4)[:, :, 1]
    Rmap = px.reshape(H_, W_, 4)[:, :, 0]
    Kmap = (Rmap < 0.5) & (Gmap < 0.5) & (Bmap < 0.5)  # keep texels (prints, labels)
    # Faces painted secondary whose own layout lands on a print (the SYMC
    # letters): back to their layout uv, so the print shows on the band.
    for p in parts:
        nm = p['obj'].name
        nfp = len(p['faces'])
        lm = p['lmask'] & np.all(np.isclose(uv1[nm], SEC_UV), axis=1)
        if not lm.any():
            continue
        UVp = p['UV']
        kx = np.clip((UVp[:, 0] * W_).astype(int), 0, W_ - 1)
        ky = np.clip((UVp[:, 1] * H_).astype(int), 0, H_ - 1)
        hit = np.zeros(nfp, bool)
        np.logical_or.at(hit, p['lface'][lm], Kmap[ky[lm], kx[lm]])
        back = hit[p['lface']] & lm
        if back.any():
            uv1[nm][back] = UVp[back]
            print(f"PRINT {p['cyl'].name}: {int(hit.sum())} painted faces back on their print")
    def _near(a, n):
        hi, lo = a.copy(), a.copy()
        for _ in range(n):
            for ax in (0, 1):
                for sh in (1, -1):
                    hi = np.maximum(hi, np.roll(hi, sh, ax)); lo = np.minimum(lo, np.roll(lo, sh, ax))
        return hi, lo
    Bmax_v, Bmin_v = _near(Bmap, SPIKE_VOTE_PX)
    Bmax_n, Bmin_n = Bmap.copy(), Bmap.copy()
    for _ in range(SPIKE_NEAR_PX):
        for ax in (0, 1):
            for sh in (1, -1):
                Bmax_n = np.maximum(Bmax_n, np.roll(Bmax_n, sh, ax))
                Bmin_n = np.minimum(Bmin_n, np.roll(Bmin_n, sh, ax))
    for name in {p['obj'].name for p in parts}:
        obj = objs[name]
        co_w = world_co(obj)
        lv_, lface_, fc_, fn_ = mesh_faces(obj, co_w)
        uvl = uv1[name]
        bx = np.clip((uvl[:, 0] * W_).astype(int), 0, W_ - 1)
        by = np.clip((uvl[:, 1] * H_).astype(int), 0, H_ - 1)
        bl = Bmap[by, bx]
        nf = len(fc_)
        bmax = np.full(nf, -1.0); bmin = np.full(nf, 2.0)
        np.maximum.at(bmax, lface_, bl); np.minimum.at(bmin, lface_, bl)
        # longest edge per face: loop -> next loop of the same face
        first = np.searchsorted(lface_, np.arange(nf))
        nxt = np.arange(len(lface_)) + 1
        last = np.r_[first[1:], len(lface_)]
        wrap = nxt == last[lface_]
        nxt[wrap] = first[lface_[wrap]]
        el = np.linalg.norm(co_w[lv_] - co_w[lv_[nxt]], axis=1)
        emax = np.zeros(nf); np.maximum.at(emax, lface_, el)
        spot = np.all(np.isclose(uvl, KEEP_UV) | np.isclose(uvl, SEC_UV), axis=1)
        spot_f = np.zeros(nf, bool); np.logical_or.at(spot_f, lface_, spot)
        lim = max(SPIKE_EDGE_MIN, SPIKE_EDGE_X * float(np.median(emax)))
        # folded faces: tiny in uv1, large in 3D (rays along a scan fold);
        # near a secondary edge they draw wedges whatever their corners say
        a3 = np.zeros(nf); a2 = np.zeros(nf)
        if True:
            i0 = first; i1 = np.minimum(first + 1, last - 1); i2 = np.minimum(first + 2, last - 1)
            a3 = 0.5 * np.linalg.norm(np.cross(co_w[lv_[i1]] - co_w[lv_[i0]], co_w[lv_[i2]] - co_w[lv_[i0]]), axis=1)
            d1, d2 = uvl[i1] - uvl[i0], uvl[i2] - uvl[i0]
            a2 = 0.5 * np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0])
        ratio = np.sqrt(a2 / np.maximum(a3, 1e-12))
        nominal = float(np.median(ratio[(a3 > 0) & ~spot_f]))
        fold = (ratio < SPIKE_FOLD * nominal) & (emax > SPIKE_EDGE_MIN)
        cu = np.zeros((nf, 2)); np.add.at(cu, lface_, uvl); cu /= np.bincount(lface_, minlength=nf)[:, None]
        cx = np.clip((cu[:, 0] * W_).astype(int), 0, W_ - 1); cy = np.clip((cu[:, 1] * H_).astype(int), 0, H_ - 1)
        edge_near = (Bmax_n[cy, cx] > 0.6) & (Bmin_n[cy, cx] < 0.4)
        spike = (((bmax > 0.6) & (bmin < 0.4) & (emax > lim) & SPIKE_LONG) | (fold & edge_near)) & ~spot_f
        # 3D majority vote near panel edges: each face takes the zone most of
        # its surface neighbours (radius SPIKE_VOTE_R) have, a few rounds, so
        # wedges and teeth narrower than the radius go while straight panel
        # edges stay. Tape texels do not vote and are not changed.
        Gmap_c = Gmap[cy, cx]
        bc = Bmap[cy, cx].astype(np.float64)
        bc[spike] = 0.0
        bc[spot_f] = np.where(np.all(np.isclose(uvl[first[spot_f]], SEC_UV), axis=1), 1.0, 0.0)
        # seam faces: corners on both sides of an unwrap cut, so the uv1
        # triangle spans the chart (a squeezed copy of the whole layout); its
        # centroid colour means nothing. They do not vote, they are voted.
        stretch = (ratio > SPIKE_STRETCH * nominal) & ~spot_f
        bc[stretch] = 0.5
        # folded faces are huge in 3D but carry no real colour: they are voted,
        # they do not vote (else a few of them keep each other primary)
        vote_w = (Gmap_c < 0.5) * a3 * ~stretch * ~spike
        cand = np.where(((Bmax_v[cy, cx] > 0.6) & (Bmin_v[cy, cx] < 0.4)) | spot_f | spike | stretch)[0]
        tree = KDTree(nf)
        for k, c in enumerate(fc_):
            tree.insert(c.tolist(), k)
        tree.balance()
        nbrs = {}
        for k in cand:
            idx = np.array([j for _, j, _ in tree.find_range(fc_[k].tolist(), SPIKE_VOTE_R)], int)
            # same surface only: neighbours facing the same way
            nbrs[k] = idx[(fn_[idx] @ fn_[k]) > 0.3]
        # faces the edge runs through keep their texture (smooth AA edge)
        mixed = (bmax > 0.6) & (bmin < 0.4) & ~spike & ~stretch & ~spot_f
        val = bc.copy()
        for _ in range(SPIKE_VOTE_ITERS):
            new = val.copy()
            for k in cand:
                idx = nbrs[k]; w = vote_w[idx]
                if w.sum() > 0 and Gmap_c[k] < 0.5 and not mixed[k]:
                    new[k] = float((val[idx] * w).sum() / w.sum())
            # flip only clear outliers (wedges); faces on a real edge (~50/50)
            # keep their texture colour and its smooth anti-aliased boundary
            val = np.where(new > 1 - SPIKE_VOTE_Q, 1.0, np.where(new < SPIKE_VOTE_Q, 0.0, val))
        now_sec = val > 0.5
        was_sec = bc > 0.5
        to_sec = ((now_sec & ~was_sec) | (stretch & now_sec)) & (Gmap_c < 0.5)
        to_pri = ((~now_sec & was_sec) | (stretch & ~now_sec & (val < 0.5))) & (Gmap_c < 0.5)
        if ref_layout and MOBILE_FROM_DESKTOP and not MOBILE_VOTE:
            # mobile faces are big: a whole-face flip draws a tooth across the
            # edge. DESKTOP-MATCH below recolours them with a corner check.
            to_sec[:] = False; to_pri[:] = False
        spike |= to_pri
        uv1[name][spike[lface_]] = KEEP_UV
        uv1[name][to_sec[lface_]] = SEC_UV
        print(f'VOTE {name}: {int(stretch.sum())} seam faces, {len(cand)} faces near panel edges, {int(to_sec.sum())} -> secondary, {int(to_pri.sum())} -> primary')
        moved.setdefault(name, 0)
        print(f'SPIKE {name}: {int(spike.sum())} faces -> lining spot ({int(fold.sum())} folded, {int((fold & edge_near).sum())} of them at a secondary edge)')
# Linings (collar inside, hood rim): the layout squeezes them into slivers
# between the outer fabric, so the zone map cannot hold their colour (tiny
# navy fragments are filtered out). A lining face that is navy in its own
# photo goes to the secondary spot, when nothing covers it (a doubled scan
# layer under the outer surface would show through) and most of its 3D
# neighbours are navy too (no specks).
# Desktop only: on the coarse mobile mesh a whole-face flip draws shards;
# DESKTOP-MATCH carries the result over with its corner check.
if PHOTO_FACE and SPIKE_FIX and os.path.exists(zones_png) and not (ref_layout and MOBILE_FROM_DESKTOP):
    from mathutils.bvhtree import BVHTree
    for name in sorted({p['obj'].name for p in parts}):
        obj = objs[name]
        co_w = world_co(obj)
        lv_, lface_, fc_, fn_ = mesh_faces(obj, co_w)
        nf = len(fc_)
        # own photo colour: the scan atlas at the face's corners and centre
        me_ = obj.data
        uv0 = np.empty(len(me_.loops) * 2, np.float32); me_.uv_layers[0].data.foreach_get('uv', uv0)
        uv0 = uv0.reshape(-1, 2)
        def _ph(uv):
            x = np.clip((uv[:, 0] % 1.0 * iw).astype(int), 0, iw - 1)
            y = np.clip((uv[:, 1] % 1.0 * ih).astype(int), 0, ih - 1)
            return photo[y, x]
        cnt_ = np.bincount(lface_, minlength=nf)[:, None].astype(np.float64)
        rgb = np.zeros((nf, 3)); np.add.at(rgb, lface_, _ph(uv0))
        c0 = np.zeros((nf, 2)); np.add.at(c0, lface_, uv0); c0 /= cnt_
        rgb = (rgb + _ph(c0) * cnt_) / (2 * cnt_)
        inner_f = np.asarray(inner.get(name, np.zeros(nf, bool)), bool)
        seen = np.ones(nf, bool)
        # linings: inward-facing faces, and the collar / hood rim at the neck
        # (outer folds lower down, e.g. the placket, shade into the dark shirt)
        lining = inner_f | (fc_[:, 2] > PHOTO_FACE_Z)
        mxc = rgb.max(1)
        pnavy = seen & (rgb[:, 2] > np.maximum(rgb[:, 0], rgb[:, 1]) + PHOTO_FACE_BLUE) & (mxc < 0.32)
        # collar lining round the neck: in shadow the navy reads dark grey-green
        # (more blue than red); a shaded yellow has almost no blue
        pnavy |= seen & (fc_[:, 2] > PHOTO_FACE_Z) & (mxc < PHOTO_FACE_DARK) & (rgb[:, 2] > rgb[:, 0] + 0.02)
        pyel = seen & (rgb[:, 0] > 0.50) & (rgb[:, 1] > 0.50) & (rgb[:, 2] < 0.45)
        uvl = uv1[name]
        first = np.searchsorted(lface_, np.arange(nf))
        cu = np.zeros((nf, 2)); np.add.at(cu, lface_, uvl); cu /= np.bincount(lface_, minlength=nf)[:, None]
        cx = np.clip((cu[:, 0] * W_).astype(int), 0, W_ - 1); cy = np.clip((cu[:, 1] * H_).astype(int), 0, H_ - 1)
        zsec = Bmap[cy, cx] > 0.5
        ztape = Gmap[cy, cx] > 0.5
        on_sec = np.all(np.isclose(uvl[first], SEC_UV), axis=1)
        on_keep = np.all(np.isclose(uvl[first], KEEP_UV), axis=1)
        zsec = (zsec & ~on_keep) | on_sec
        ztape &= ~(on_sec | on_keep)
        cand = lining & ~ztape & ((pnavy & ~zsec) | (pyel & zsec))
        if not cand.any():
            continue
        polys = [list(pl.vertices) for pl in obj.data.polygons]
        bvh = BVHTree.FromPolygons([tuple(c) for c in co_w], polys)
        covered = np.zeros(nf, bool)
        for k in np.where(cand)[0]:
            o = fc_[k] + fn_[k] * 2e-4
            hit = bvh.ray_cast(o.tolist(), fn_[k].tolist(), PHOTO_FACE_COVER)
            covered[k] = hit[0] is not None
        cand &= ~covered
        # neighbours (same surface) must mostly share the photo colour
        tree = KDTree(nf)
        for k, c in enumerate(fc_):
            tree.insert(c.tolist(), k)
        tree.balance()
        i0 = first; i1 = first + 1; i2 = first + 2
        a3 = 0.5 * np.linalg.norm(np.cross(co_w[lv_[i1]] - co_w[lv_[i0]], co_w[lv_[i2]] - co_w[lv_[i0]]), axis=1)
        ok = np.zeros(nf, bool)
        for k in np.where(cand)[0]:
            idx = np.array([j for _, j, _ in tree.find_range(fc_[k].tolist(), PHOTO_FACE_R)], int)
            idx = idx[((fn_[idx] @ fn_[k]) > 0.3) & seen[idx]]
            w = a3[idx]
            if w.sum() <= 0:
                continue
            share = (w * (pnavy[idx] if pnavy[k] else pyel[idx])).sum() / w.sum()
            ok[k] = share >= PHOTO_FACE_AGREE
        to_sec = ok & pnavy
        to_pri = ok & pyel & PHOTO_FACE_TO_PRIMARY
        # isolated flips (a shadow stripe in the photo) read as a dark dot: a
        # flipped face keeps navy only if its neighbourhood ends up mostly navy
        navy_after = zsec | to_sec
        for k in np.where(to_sec)[0]:
            idx = np.array([j for _, j, _ in tree.find_range(fc_[k].tolist(), PHOTO_FACE_R)], int)
            idx = idx[(fn_[idx] @ fn_[k]) > 0.3]
            w = a3[idx]
            if w.sum() > 0 and (w * navy_after[idx]).sum() / w.sum() < PHOTO_FACE_AGREE:
                to_sec[k] = False
        uvl[to_sec[lface_]] = SEC_UV
        uvl[to_pri[lface_]] = KEEP_UV
        moved.setdefault(name, 0)
        print(f'PHOTO-FACE {name}: {int(cand.sum())} folded faces off-colour, {int(covered.sum())} covered, '
              f'{int(to_sec.sum())} -> secondary, {int(to_pri.sum())} -> primary')
# Navy face-paint regions (collar lining, chest panel): their edges mix
# whole faces snapped to the navy spot, faces snapped to the primary spot and
# textured faces, so they read ragged (orange slivers and teeth along the
# boundary). An area-weighted majority filter on the surface (same side
# only) near those regions smooths the boundary: strips and notches narrower
# than about SMOOTH_R go, real panel edges stay. Tapes and print are left.
if SMOOTH_FACES and SPIKE_FIX and os.path.exists(zones_png) and not (ref_layout and MOBILE_FROM_DESKTOP):
    for name in sorted({p['obj'].name for p in parts}):
        obj = objs[name]
        co_w = world_co(obj)
        lv_, lface_, fc_, fn_ = mesh_faces(obj, co_w)
        nf = len(fc_)
        uvl = uv1[name]
        first = np.searchsorted(lface_, np.arange(nf))
        cntf = np.bincount(lface_, minlength=nf)
        on_sec = np.all(np.isclose(uvl[first], SEC_UV), axis=1)
        on_keep = np.all(np.isclose(uvl[first], KEEP_UV), axis=1)
        if not on_sec.any():
            continue
        # texel zone per face: share of corners + centre that are navy / tape / print
        bx = np.clip((uvl[:, 0] * W_).astype(int), 0, W_ - 1)
        by = np.clip((uvl[:, 1] * H_).astype(int), 0, H_ - 1)
        cu = np.zeros((nf, 2)); np.add.at(cu, lface_, uvl); cu /= cntf[:, None]
        cx = np.clip((cu[:, 0] * W_).astype(int), 0, W_ - 1); cy = np.clip((cu[:, 1] * H_).astype(int), 0, H_ - 1)
        bs = np.zeros(nf); np.add.at(bs, lface_, (Bmap[by, bx] > 0.5).astype(float))
        bs = (bs + (Bmap[cy, cx] > 0.5)) / (cntf + 1)
        gs = np.zeros(nf); np.add.at(gs, lface_, (Gmap[by, bx] > 0.5).astype(float))
        gs = (gs + (Gmap[cy, cx] > 0.5)) / (cntf + 1)
        pr = np.zeros(nf, bool); np.logical_or.at(pr, lface_, Kmap[by, bx])
        flat = on_sec | on_keep
        val = np.where(on_sec, 1.0, np.where(on_keep, 0.0, bs))
        fixed = ~flat & ((gs > 0.0) | pr)  # tape / print faces: neither voted nor voting
        # spread from the navy face-paint, so only those regions are touched
        tree = KDTree(nf)
        for k, c in enumerate(fc_):
            tree.insert(c.tolist(), k)
        tree.balance()
        near = np.zeros(nf, bool)
        for k in np.where(on_sec)[0]:
            for _, j, _ in tree.find_range(fc_[k].tolist(), SMOOTH_NEAR):
                near[j] = True
        cand = np.where(near & ~fixed)[0]
        i0 = first; i1 = first + 1; i2 = first + 2
        a3 = 0.5 * np.linalg.norm(np.cross(co_w[lv_[i1]] - co_w[lv_[i0]], co_w[lv_[i2]] - co_w[lv_[i0]]), axis=1)
        w_all = a3 * ~fixed
        # doubled scan layers: a second sheet a few mm off a navy panel, facing
        # the same way, pokes through it as primary lines. A face that lies
        # over / under navy face paint (offset along the normal, footprints
        # overlapping) takes navy. Opposite-facing layers (collar outside vs
        # its navy lining) are not doubles and are left.
        plk_ = placket.get(name, np.zeros(nf, bool))
        val = np.where(plk_, 0.0, val)
        layer = 0
        val0 = val.copy()
        if SMOOTH_LAYER:
            for k in cand:
                if val[k] >= 0.5 or plk_[k]:
                    continue
                for _, j, _ in tree.find_range(fc_[k].tolist(), SMOOTH_LAYER_D):
                    if not on_sec[j] or fn_[j] @ fn_[k] < 0.5:
                        continue
                    d = fc_[j] - fc_[k]
                    dn = abs(float(d @ fn_[k]))
                    dt = float(np.linalg.norm(d - (d @ fn_[k]) * fn_[k]))
                    if dn > SMOOTH_LAYER_MIN and dt < SMOOTH_LAYER_T:
                        val[k] = 1.0; layer += 1
                        break
        nbrs = {}
        fold_ = np.zeros(nf, bool)
        for k in cand:
            idx = np.array([j for _, j, _ in tree.find_range(fc_[k].tolist(), SMOOTH_R)], int)
            same = idx[(fn_[idx] @ fn_[k]) > 0.3]
            # scan folds: a thin strip of faces turned the other way, visible
            # as a line across the panel; it has (almost) no neighbours on
            # its own side, so it votes with all of them, by a stricter share
            ws, wa = w_all[same[same != k]].sum(), w_all[idx[idx != k]].sum()
            if wa > 0 and ws < SMOOTH_FOLD_SHARE * wa:
                nbrs[k] = idx; fold_[k] = True
            else:
                nbrs[k] = same
        v = val.copy()
        for _ in range(SMOOTH_ITERS):
            new = v.copy()
            for k in cand:
                idx = nbrs[k]; w = w_all[idx]
                if w.sum() > 0:
                    new[k] = float((v[idx] * w).sum() / w.sum())
            q = np.where(fold_, SMOOTH_FOLD_Q, SMOOTH_Q)
            v = np.where(new > q, 1.0, np.where(new < 1 - q, 0.0, v))
        # flip only faces whose colour actually changes
        to_sec = (v > 0.5) & (val0 < 0.5) & ~fixed
        to_pri = (v < 0.5) & (val0 > 0.5) & ~fixed
        to_sec &= ~plk_
        # a face that is clearly hi-vis yellow in its own photo is never
        # painted navy (the narrow yellow zip placket between the navy chest
        # panel and the shirt is thinner than the filter radius)
        me_ = obj.data
        uv0 = np.empty(len(me_.loops) * 2, np.float32); me_.uv_layers[0].data.foreach_get('uv', uv0)
        uv0 = uv0.reshape(-1, 2)
        px0 = np.clip((uv0[:, 0] % 1.0 * iw).astype(int), 0, iw - 1)
        py0 = np.clip((uv0[:, 1] % 1.0 * ih).astype(int), 0, ih - 1)
        rgb = np.zeros((nf, 3)); np.add.at(rgb, lface_, photo[py0, px0])
        rgb /= cntf[:, None]
        pyel = (rgb[:, 0] > 0.50) & (rgb[:, 1] > 0.50) & (rgb[:, 2] < 0.45)
        kept_yel = int((to_sec & pyel).sum()) if SMOOTH_PHOTO_KEEP else 0
        if SMOOTH_PHOTO_KEEP:
            to_sec &= ~pyel
        # and the reverse: a navy face in a coherent yellow area of the photo
        # (most of its same-side neighbours yellow too) becomes primary, so the
        # placket reads as a strip, not as streaks
        if SMOOTH_PHOTO_PRI:
            for k in cand:
                if not pyel[k] or v[k] < 0.5 or fold_[k]:
                    continue
                idx = nbrs[k]; w = a3[idx]
                if w.sum() > 0 and (w * pyel[idx]).sum() / w.sum() >= SMOOTH_PHOTO_Q:
                    to_pri[k] = True; to_sec[k] = False
        uvl[to_sec[lface_]] = SEC_UV
        uvl[to_pri[lface_]] = KEEP_UV
        moved.setdefault(name, 0)
        print(f'SMOOTH {name}: {kept_yel} yellow-photo faces kept, {len(cand)} faces near navy face paint ({int(fold_.sum())} fold strips, {layer} doubled-layer faces), {int(to_sec.sum())} -> secondary, '
              f'{int(to_pri.sum())} -> primary')
# Mobile: the coarse mesh's own layout is noisy along folds and seams
# (triangle shards: navy wedges on yellow, yellow holes in navy panels).
# The desktop build is clean, so each mobile face takes its zone from the
# nearest desktop faces on the same surface. Faces the desktop puts on a
# panel edge keep their own texture and its smooth edge.
desk_glb = argv[1].replace('-mobile', '')
mobile_field = {}  # mesh name -> desktop navy field read at the mobile vertices
if ref_layout and MOBILE_FROM_DESKTOP and desk_glb != argv[1] and os.path.exists(desk_glb) and SPIKE_FIX:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=desk_glb)
    imported = [o for o in bpy.data.objects if o not in before]
    def zone_of(uvl, lface_, first, nf):
        bx = np.clip((uvl[:, 0] * W_).astype(int), 0, W_ - 1)
        by = np.clip((uvl[:, 1] * H_).astype(int), 0, H_ - 1)
        cu = np.zeros((nf, 2)); np.add.at(cu, lface_, uvl); cu /= np.bincount(lface_, minlength=nf)[:, None]
        cx = np.clip((cu[:, 0] * W_).astype(int), 0, W_ - 1); cy = np.clip((cu[:, 1] * H_).astype(int), 0, H_ - 1)
        z = Bmap[cy, cx].astype(np.float64)
        g = Gmap[cy, cx]
        sec = np.all(np.isclose(uvl[first], SEC_UV), axis=1)
        kep = np.all(np.isclose(uvl[first], KEEP_UV), axis=1)
        z[sec] = 1.0; z[kep] = 0.0; g = np.where(sec | kep, 0.0, g)
        bl = Bmap[by, bx]
        bmax = np.full(nf, -1.0); bmin = np.full(nf, 2.0)
        np.maximum.at(bmax, lface_, bl); np.minimum.at(bmin, lface_, bl)
        mixed = (bmax > 0.6) & (bmin < 0.4) & ~sec & ~kep
        return z, g, mixed
    for name in {p['obj'].name for p in parts}:
        d = next((o for o in imported if o.type == 'MESH' and o.name.split('.')[0] == name), None)
        if d is None:
            continue
        dco = world_co(d)
        dlv, dlf, dfc, dfn = mesh_faces(d, dco)
        dnf = len(dfc)
        lay = d.data.uv_layers.get('SobralUV') or d.data.uv_layers[1]
        duv = np.empty(len(d.data.loops) * 2, np.float64); lay.data.foreach_get('uv', duv); duv = duv.reshape(-1, 2)
        dfirst = np.searchsorted(dlf, np.arange(dnf))
        dz, dg, dmixed = zone_of(duv, dlf, dfirst, dnf)
        # the desktop's navy field (SEC_FIELD): per vertex, and per face as navy
        dat = next((a for a in d.data.attributes if a.name.lower().lstrip('_') == 'sobralsec'), None)
        dw = None
        if dat is not None and dat.domain == 'POINT':
            dw = np.empty(len(d.data.vertices), np.float32); dat.data.foreach_get('value', dw)
            dwf = np.zeros(dnf); np.add.at(dwf, dlf, dw[dlv]); dwf /= np.bincount(dlf, minlength=dnf)
            dz = np.maximum(dz, (dwf > 0.5).astype(np.float64))
            dmixed |= (np.maximum.reduceat(dw[dlv], dfirst) > 0.5) & (np.minimum.reduceat(dw[dlv], dfirst) < 0.5)
        dtree = KDTree(dnf)
        for k, c in enumerate(dfc):
            dtree.insert(c.tolist(), k)
        dtree.balance()
        obj = objs[name]
        co_w = world_co(obj)
        lv_, lface_, fc_, fn_ = mesh_faces(obj, co_w)
        nf = len(fc_)
        first = np.searchsorted(lface_, np.arange(nf))
        mz, mg, mmixed = zone_of(uv1[name], lface_, first, nf)
        dval = np.full(nf, 0.5); dedge = np.ones(nf, bool); dist = np.zeros(nf)
        for k in range(nf):
            hits = dtree.find_n(fc_[k].tolist(), 8)
            idx = np.array([h[1] for h in hits]); dd = np.array([h[2] for h in hits])
            ok = (dfn[idx] @ fn_[k] > 0.3) & (dd < MOBILE_MATCH_M)
            if not ok.any():
                continue
            idx = idx[ok]
            if (dg[idx] > 0.5).mean() > 0.5:
                continue  # tape: leave it
            dval[k] = float(dz[idx].mean()); dedge[k] = bool(dmixed[idx].any()); dist[k] = dd[ok].min()
        # big mobile faces reach past a panel edge with their corners: a face
        # is only recoloured whole when the desktop agrees at every corner too
        # (else a navy face pokes a tooth into the primary, or vice versa)
        nv = len(co_w)
        vz = np.full(nv, 0.5)
        vmix = np.zeros(nv, bool)
        vn = np.zeros((nv, 3)); np.add.at(vn, lv_, fn_[lface_])
        vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-9)[:, None]
        for vi in np.unique(lv_):
            hits = dtree.find_n(co_w[vi].tolist(), 4)
            idx = np.array([h[1] for h in hits]); dd = np.array([h[2] for h in hits])
            ok = (dfn[idx] @ vn[vi] > 0.3) & (dd < MOBILE_MATCH_M)
            if ok.any():
                vz[vi] = float(dz[idx[ok]].mean()); vmix[vi] = bool(dmixed[idx[ok]].any())
        if dw is not None and SEC_FIELD:
            # the mobile field is the desktop field read at each mobile vertex
            vt = KDTree(len(dco))
            for k, c in enumerate(dco):
                vt.insert(c.tolist(), k)
            vt.balance()
            dvn = np.zeros((len(dco), 3)); np.add.at(dvn, dlv, dfn[dlf]); dvn /= np.maximum(np.linalg.norm(dvn, axis=1), 1e-9)[:, None]
            mw = np.zeros(nv, np.float32)
            for vi in np.unique(lv_):
                hits = vt.find_n(co_w[vi].tolist(), 6)
                idx = np.array([h[1] for h in hits]); dd = np.array([h[2] for h in hits])
                ok = (dvn[idx] @ vn[vi] > 0.3) & (dd < MOBILE_MATCH_M)
                if ok.any():
                    wt = 1.0 / np.maximum(dd[ok], 1e-5)
                    mw[vi] = float((dw[idx[ok]] * wt).sum() / wt.sum())
            mobile_field[name] = mw
            at = obj.data.attributes.get('_SobralSec') or obj.data.attributes.new('_SobralSec', 'FLOAT', 'POINT')
            at.data.foreach_set('value', mw)   # bmesh welding below keeps it per vertex
        cz_max = np.full(nf, -1.0); cz_min = np.full(nf, 2.0); cmix = np.zeros(nf, bool)
        np.maximum.at(cz_max, lface_, vz[lv_]); np.minimum.at(cz_min, lface_, vz[lv_])
        np.logical_or.at(cmix, lface_, vmix[lv_])
        # faces on print texels (SYMC letters) keep their uv1: a flat spot
        # would paint the print over
        bxm = np.clip((uv1[name][:, 0] * W_).astype(int), 0, W_ - 1)
        bym = np.clip((uv1[name][:, 1] * H_).astype(int), 0, H_ - 1)
        on_print = np.zeros(nf, bool); np.logical_or.at(on_print, lface_, Kmap[bym, bxm])
        sure = ~dedge & (mg < 0.5) & ~cmix & ~on_print
        corner_sec = cz_min > 0.85
        corner_pri = cz_max < 0.15
        to_sec = sure & (dval > 0.85) & corner_sec & (mz < 0.5)
        to_pri = sure & (dval < 0.15) & corner_pri & (mz > 0.5)
        # mixed mobile faces inside a solid desktop area get the solid colour too
        to_sec |= sure & (dval > 0.85) & corner_sec & mmixed
        to_pri |= sure & (dval < 0.15) & corner_pri & mmixed
        uv1[name][to_sec[lface_]] = SEC_UV
        uv1[name][to_pri[lface_]] = KEEP_UV
        moved.setdefault(name, 0)
        print(f'DESKTOP-MATCH {name}: {int(to_sec.sum())} -> secondary, {int(to_pri.sum())} -> primary '
              f'(median match {np.median(dist[dist > 0]) * 1000:.1f} mm)')
    for o in imported:
        bpy.data.objects.remove(o, do_unlink=True)
# Placket faces that an earlier stage still put on navy (flat spot, or uv1
# on navy texels) take the primary spot.
for name, plk in placket.items():
    obj = objs[name]
    lv_, lface_, fc_, _ = mesh_faces(obj, world_co(obj))
    nf = len(fc_)
    uvl = uv1[name]
    first = np.searchsorted(lface_, np.arange(nf))
    on_sec = np.all(np.isclose(uvl[first], SEC_UV), axis=1)
    navy_t = np.zeros(nf, bool)
    if SPIKE_FIX and 'Bmap' in globals():
        cu = np.zeros((nf, 2)); np.add.at(cu, lface_, uvl); cu /= np.bincount(lface_, minlength=nf)[:, None]
        cx = np.clip((cu[:, 0] * W_).astype(int), 0, W_ - 1); cy = np.clip((cu[:, 1] * H_).astype(int), 0, H_ - 1)
        navy_t = (Bmap[cy, cx] > 0.5) & ~on_sec & ~np.all(np.isclose(uvl[first], KEEP_UV), axis=1)
    fix = plk & (on_sec | navy_t)
    uvl[fix[lface_]] = KEEP_UV
    moved.setdefault(name, 0)
    print(f'PLACKET {name}: {int((plk & on_sec).sum())} faces off the navy spot, {int((plk & navy_t).sum())} off navy texels -> primary')
# Meshes without a secondary colour (the jacket): every face some stage put
# on the navy spot returns to its own uv1, which reads primary (and tape)
# from the zone map with the fold shading.
for name in NO_SECONDARY_MESHES:
    if name not in uv1:
        continue
    obj = objs[name]
    lv_, lface_, fc_, _ = mesh_faces(obj, world_co(obj))
    nf = len(fc_)
    first = np.searchsorted(lface_, np.arange(nf))
    on_sec = np.all(np.isclose(uv1[name][first], SEC_UV), axis=1)
    lm = on_sec[lface_]
    uv1[name][lm] = uv1_base[name][lm]
    moved.setdefault(name, 0)
    print(f'NO-SECONDARY {name}: {int(on_sec.sum())} faces back from the navy spot to their own uv1')
for name, n in moved.items():
    objs[name].data.uv_layers['SobralUV'].data.foreach_set('uv', uv1[name].astype(np.float32).ravel())
    print(f'HIDDEN {name}: {n} navy faces under the outer surface -> lining spot')


def save_png(path, arr):
    hgt, wid = arr.shape[:2]
    img = bpy.data.images.new('out', wid, hgt, alpha=True)
    rgba = np.ones((hgt, wid, 4), np.float32)
    rgba[:, :, :3] = arr if arr.ndim == 3 else arr[:, :, None]
    img.pixels.foreach_set(rgba.ravel())  # rows bottom-up, same as UV v
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


save_png(out_prefix + '-bake.png', bake)
save_png(out_prefix + '-labels-front.png', splat(jco_f, jacket_labels, False))
save_png(out_prefix + '-labels-back.png', splat(jco_f, jacket_labels, True))
save_png(out_prefix + '-tlabels-front.png', splat(tco_f, trouser_labels, False))
save_png(out_prefix + '-parts.png', pid.astype(np.float32) / 255.0)
with open(out_prefix + '-layout.json', 'w') as f:
    json.dump(layout, f, indent=2)

# Weld hairline cracks: the scan is split along every photo-atlas seam and
# the split vertices sit a fraction of a millimetre apart, so the background
# shows through as thin dark lines. Corner UVs (photo and SobralUV) stay per
# loop, so nothing moves on the surface.
import bmesh
for name in {p['obj'].name for p in parts}:
    me = objs[name].data
    bm = bmesh.new()
    bm.from_mesh(me)
    nb0 = sum(1 for e in bm.edges if e.is_boundary)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=WELD_DIST_MOBILE if ref_layout else WELD_DIST)
    nb1 = sum(1 for e in bm.edges if e.is_boundary)
    bm.to_mesh(me)
    bm.free()
    me.update()
    print(f'WELD {name}: open edges {nb0} -> {nb1}')

# Smooth navy edges. Faces on the navy spot are whole-face navy, so their
# edge is a staircase of triangles (coarse on the mobile scan). Instead each
# vertex gets the area share of navy-spot faces within SEC_FIELD_R on the
# same surface (attribute _SobralSec); the faces go to the primary spot and
# the shader draws navy where the interpolated share passes 0.5. That line
# cuts through the triangles: a smooth contour instead of teeth.
if SEC_FIELD:
    from mathutils.kdtree import KDTree as _KD
    R_ = SEC_FIELD_R_MOBILE if ref_layout else SEC_FIELD_R
    for name in {p['obj'].name for p in parts}:
        me = objs[name].data
        nl = len(me.loops)
        uvs = np.empty(nl * 2, np.float32); me.uv_layers['SobralUV'].data.foreach_get('uv', uvs); uvs = uvs.reshape(-1, 2)
        co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
        np_ = len(me.polygons)
        ls = np.empty(np_, np.int64); me.polygons.foreach_get('loop_start', ls)
        lt = np.empty(np_, np.int64); me.polygons.foreach_get('loop_total', lt)
        lvi = np.empty(nl, np.int64); me.loops.foreach_get('vertex_index', lvi)
        lface = np.repeat(np.arange(np_), lt)
        on = np.ones(np_, bool); np.logical_and.at(on, lface, np.all(np.isclose(uvs, SEC_UV, atol=1e-4), axis=1))
        if not on.any() and name not in mobile_field:
            continue
        spot = on.copy()   # faces moved off the navy spot below
        if 'Bmap' in globals():
            # faces reading navy texels count as navy too (else the field dips
            # inside panels made of both kinds)
            cu = np.zeros((np_, 2)); np.add.at(cu, lface, uvs); cu /= lt[:, None]
            cx = np.clip((cu[:, 0] * W_).astype(int), 0, W_ - 1); cy = np.clip((cu[:, 1] * H_).astype(int), 0, H_ - 1)
            kp = np.ones(np_, bool); np.logical_and.at(kp, lface, np.all(np.isclose(uvs, KEEP_UV, atol=1e-4), axis=1))
            on = on | ((Bmap[cy, cx] > 0.5) & ~kp)
        fc = np.empty(np_ * 3); me.polygons.foreach_get('center', fc); fc = fc.reshape(-1, 3)
        fn = np.empty(np_ * 3); me.polygons.foreach_get('normal', fn); fn = fn.reshape(-1, 3)
        fa = np.empty(np_); me.polygons.foreach_get('area', fa)
        vn = np.zeros_like(co); np.add.at(vn, lvi, fn[lface] * fa[lface, None])
        vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-12)[:, None]
        tree = _KD(np_)
        for k in range(np_):
            tree.insert(fc[k].tolist(), k)
        tree.balance()
        # only vertices near navy faces can be non-zero
        near = np.zeros(len(co), bool); near[lvi[on[lface]]] = True
        sec_tree = _KD(int(on.sum()))
        for j, k in enumerate(np.where(on)[0]):
            sec_tree.insert(fc[k].tolist(), j)
        sec_tree.balance()
        # big faces: the radius always reaches the vertex's own face centres
        rv = np.full(len(co), R_)
        np.maximum.at(rv, lvi, 1.2 * np.linalg.norm(fc[lface] - co[lvi], axis=1))
        w = np.zeros(len(co), np.float32)
        if name in mobile_field:
            me.attributes['_SobralSec'].data.foreach_get('value', w)
        for vi in (range(0) if name in mobile_field else range(len(co))):
            if not near[vi] and sec_tree.find(co[vi].tolist())[2] > rv[vi]:
                continue
            hits = tree.find_range(co[vi].tolist(), rv[vi])
            if not hits:
                continue
            idx = np.array([h[1] for h in hits])
            ok = (fn[idx] @ vn[vi] > 0.3) & (np.abs((fc[idx] - co[vi]) @ vn[vi]) < SEC_FIELD_SHEET)   # same sheet, not a layer behind
            idx = idx[ok]
            if not len(idx):
                continue
            a = fa[idx]
            w[vi] = float((a * on[idx]).sum() / max(a.sum(), 1e-12))
        # navy-spot faces now read primary; the field draws the navy
        lm = spot[lface]
        uvs[lm] = KEEP_UV
        me.uv_layers['SobralUV'].data.foreach_set('uv', uvs.ravel())
        at = me.attributes.get('_SobralSec') or me.attributes.new('_SobralSec', 'FLOAT', 'POINT')
        # mobile jacket: the desktop field is the only navy (+2 tells the shader
        # to drop the zone map's navy, which the coarse mobile layout makes ragged)
        at.data.foreach_set('value', w + (2.0 if name in mobile_field and name in SEC_FIELD_ONLY else 0.0))
        print(f'SEC-FIELD {name}: {int(spot.sum())} navy-spot faces -> field (R {R_ * 1000:.0f} mm), {int((w > 0.5).sum())} vertices navy')

bpy.ops.export_scene.gltf(
    filepath=out_glb, export_format='GLB',
    export_draco_mesh_compression_enable=True,
    export_image_format='AUTO', export_yup=True,
    export_extras=True,  # keeps material extras such as sobralRole
    export_attributes=True,  # _SobralSec (navy share per vertex)
)
print('WROTE', out_glb)
