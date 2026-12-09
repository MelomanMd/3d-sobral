"""Bake a recolour mask for a scan figure's jacket and trousers.

The scan's own photo texture stays the material. The mask (RGB, atlas UV space):
  R = recolour weight (garment colour replaces the photo colour),
  G = reflective tape: uniform silver composited over the result,
  B = flat shading: inside R, ignore the photo luminance (dark scan patches,
      off-hue specks) and use a constant shade instead.
Thin dark details (zips, seams, lettering) keep the photo (R = 0).

Tape and dark patches are decided on the 3D surface, not in the atlas: the
photogrammetry atlas is thousands of tiny islands, so per-texel morphology
mixes unrelated islands and gives ragged edges. Per-face texel fractions are
averaged onto the (position-merged) vertices and diffused over the mesh.
The tape fraction is averaged horizontally at the same height (bands run
around a standing figure), so tape edges are straight even where the scan
is ragged. The fields are
rasterised back into the atlas linearly and thresholded per pixel.

No polygon, UV or material edits; the GLB is only read.

    blender -b --python scripts/bake_scan_fabric_mask.py -- \
        public/models/sobral-scan-strassenbau.glb public/models/masks/strassenbau-fabric.png

Prints refLuminance (fabric) and tapeLuminance (linear) for the viewer config.
"""
import sys
import bpy
import mathutils
import mathutils.kdtree
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
src, out = argv[0], argv[1]
ROLES = ('fabric_primary', 'trousers')
OUT_SIZE = 2048
SMOOTH_RADIUS = 0.010  # metres of surface diffusion for the dark-patch decision
TAPE_T = 0.22          # grey-fraction threshold of the height-averaged tape field

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src, merge_vertices=True)

image = None
for name in ROLES:
    for node in bpy.data.materials[name].node_tree.nodes:
        if node.type == 'TEX_IMAGE' and node.image and 'BASE' in (node.label or '').upper():
            image = image or node.image
assert image, 'no base colour atlas on jacket/trousers'
w, h = image.size
px = np.empty(w * h * 4, dtype=np.float32)
image.pixels.foreach_get(px)
rgb = px.reshape(h, w, 4)[:, :, :3]  # sRGB 0..1, rows bottom-up


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


# Per-texel classes.
mx, mn = rgb.max(2), rgb.min(2)
s = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
dlt = np.maximum(mx - mn, 1e-6)
hue = np.select([mx == r, mx == g], [((g - b) / dlt) % 6, (b - r) / dlt + 2], (r - g) / dlt + 4) / 6

meshes = [o for o in bpy.data.objects
          if o.type == 'MESH' and o.data.materials and o.data.materials[0].name in ROLES]


def mesh_arrays(me, size):
    me.calc_loop_triangles()
    uv = np.empty(len(me.loops) * 2, dtype=np.float32)
    me.uv_layers.active.data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2) * size
    loops = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    me.loop_triangles.foreach_get('loops', loops)
    lverts = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get('vertex_index', lverts)
    return uv[loops].reshape(-1, 3, 2), lverts[loops].reshape(-1, 3)


def tri_pixels(tri, W, H, margin):
    (x0, y0), (x1, y1), (x2, y2) = tri
    xmin, xmax = int(max(min(x0, x1, x2) - 1, 0)), int(min(max(x0, x1, x2) + 1, W - 1))
    ymin, ymax = int(max(min(y0, y1, y2) - 1, 0)), int(min(max(y0, y1, y2) + 1, H - 1))
    if xmax < xmin or ymax < ymin:
        return None
    d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    if abs(d) < 1e-9:
        return None
    ys, xs = np.mgrid[ymin:ymax + 1, xmin:xmax + 1] + 0.5
    a = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) / d
    bb = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) / d
    c = 1 - a - bb
    e = -margin / max(abs(d) ** 0.5, 1)
    inside = (a >= e) & (bb >= e) & (c >= e)
    return (slice(ymin, ymax + 1), slice(xmin, xmax + 1)), inside, np.stack([a, bb, c], -1)


# Pass 1: per-face fractions of grey (tape) and dark texels, plus used texels
# and the fabric hue.
used = np.zeros((h, w), dtype=bool)
grey = (s < 0.32) & (mx > 0.42) & (mx < 0.95)
dark = mx < 0.25
per_mesh = []
for obj in meshes:
    tris, tverts = mesh_arrays(obj.data, (w, h))
    ft = np.zeros(len(tris), np.float32)
    fd = np.zeros(len(tris), np.float32)
    fa = np.zeros(len(tris), np.float32)
    for i, tri in enumerate(tris):
        res = tri_pixels(tri, w, h, 0.0)
        if res is None:
            continue
        sl, inside, _ = res
        n = inside.sum()
        if not n:
            # Sub-texel triangle: sample its centroid.
            cx, cy = np.clip(tri.mean(0).astype(int), 0, (w - 1, h - 1))
            ft[i], fd[i], fa[i] = grey[cy, cx], dark[cy, cx], 1
            continue
        used[sl] |= inside
        ft[i] = grey[sl][inside].mean()
        fd[i] = dark[sl][inside].mean()
        fa[i] = n
    per_mesh.append((obj, tverts, ft, fd, fa))

cand = used & (s > 0.45) & (mx > 0.25)
hist, edges = np.histogram(hue[cand], bins=72, range=(0, 1))
h0 = (edges[hist.argmax()] + edges[hist.argmax() + 1]) / 2
dist = np.abs(hue - h0)
dist = np.minimum(dist, 1 - dist)
hue_m = (1 - smooth(0.05, 0.09, dist)) * smooth(0.28, 0.45, s) * smooth(0.08, 0.20, mx)

def grid_lookup(grid, mn_, pts, pn):
    """Trilinear lookup in the height grid, blending the two nearest normal bins."""
    pn = pn / np.maximum(np.linalg.norm(pn, axis=1, keepdims=True), 1e-9)
    fa_ = (np.arctan2(pn[:, 1], pn[:, 0]) + np.pi) / (2 * np.pi) * 8 - 0.5
    b0 = np.floor(fa_).astype(int)
    bw = fa_ - b0
    top = np.abs(pn[:, 2]) > 0.85
    g = (pts - mn_) / np.array([0.01, 0.01, 0.004]) - 0.5
    g0 = np.floor(g).astype(int)
    fr = g - g0
    hi = np.array(grid.shape[1:]) - 1
    def at(bins):
        v = np.zeros(len(pts), np.float32)
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    idx = np.clip(g0 + [dx, dy, dz], 0, hi)
                    w_ = (np.where(dx, fr[:, 0], 1 - fr[:, 0]) * np.where(dy, fr[:, 1], 1 - fr[:, 1])
                          * np.where(dz, fr[:, 2], 1 - fr[:, 2]))
                    v += w_ * grid[bins, idx[:, 0], idx[:, 1], idx[:, 2]]
        return v
    val = (1 - bw) * at(b0 % 8) + bw * at((b0 + 1) % 8)
    return np.where(top, at(np.full(len(pts), 8)), val)


vert_vals = {}
grids = {}
for obj, tverts, ft, fd, fa in per_mesh:
    me = obj.data
    nv = len(me.vertices)
    mw = np.array(obj.matrix_world)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    nrm = np.empty(nv * 3, np.float32)
    me.vertex_normals.foreach_get('vector', nrm)
    nrm = nrm.reshape(-1, 3) @ mw[:3, :3].T
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    ed = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get('vertices', ed)
    ed = ed.reshape(-1, 2)
    # Weld coincident vertices (UV-seam duplicates) for surface adjacency:
    # each vertex links to a representative at the same 1 mm grid cell.
    kd = mathutils.kdtree.KDTree(nv)
    for i, p_ in enumerate(co):
        kd.insert(p_, i)
    kd.balance()
    weld = [(i, j) for i, p_ in enumerate(co) for (_, j, _) in kd.find_range(p_, 0.0015) if j > i]
    if weld:
        ed = np.concatenate([ed, np.array(weld, np.int32)])
    el = np.linalg.norm(co[ed[:, 0]] - co[ed[:, 1]], axis=1)
    edge_len = float(np.median(el[el > 1e-6]))
    iters = int(np.clip((SMOOTH_RADIUS / max(edge_len, 1e-5)) ** 2, 4, 200))

    wgt = np.maximum(fa, 1e-3)
    acc = np.zeros((nv, 2), np.float32)
    cnt = np.zeros(nv, np.float32)
    for k in range(3):
        np.add.at(acc, tverts[:, k], np.stack([ft, fd], 1) * wgt[:, None])
        np.add.at(cnt, tverts[:, k], wgt)
    val = acc / np.maximum(cnt, 1e-6)[:, None]
    raw_tape = val[:, 0].copy()
    deg = np.bincount(ed.ravel(), minlength=nv).astype(np.float32)
    for _ in range(iters):
        nb = np.zeros_like(val)
        np.add.at(nb, ed[:, 0], val[ed[:, 1]])
        np.add.at(nb, ed[:, 1], val[ed[:, 0]])
        val = (val + nb) / (1 + deg)[:, None]
    dark_f = val[:, 1]

    # Tape: average the raw grey fraction laterally at the same height. Bands
    # run horizontally around a standing figure (sleeve bands nearly so), so
    # a horizontal box average (~5 cm) over a fine height grid (4 mm) evens
    # out the scan's ragged drips and gaps and gives straight band edges.
    # Separate grids per horizontal normal direction keep arm and body (and
    # front/back) from mixing.
    CELL, ZCELL, BOX = 0.01, 0.004, 9
    mn_ = co.min(0)
    ix = ((co[:, 0] - mn_[0]) / CELL).astype(int)
    iy = ((co[:, 1] - mn_[1]) / CELL).astype(int)
    iz = ((co[:, 2] - mn_[2]) / ZCELL).astype(int)
    ang = np.arctan2(nrm[:, 1], nrm[:, 0])
    nb_ = np.where(np.abs(nrm[:, 2]) > 0.85, 8, ((ang + np.pi) / (2 * np.pi) * 8).astype(int) % 8)
    shape = (9, ix.max() + 1, iy.max() + 1, iz.max() + 1)
    S_ = np.zeros(shape, np.float32)
    C_ = np.zeros(shape, np.float32)
    np.add.at(S_, (nb_, ix, iy, iz), raw_tape)
    np.add.at(C_, (nb_, ix, iy, iz), 1)
    def box(a, axis, k):
        c = np.cumsum(np.pad(a, [(k // 2 + 1, k // 2) if i == axis else (0, 0) for i in range(a.ndim)]), axis=axis)
        hi = np.take(c, range(k, c.shape[axis]), axis=axis)
        lo = np.take(c, range(0, c.shape[axis] - k), axis=axis)
        return hi - lo
    for ax in (1, 2):
        S_, C_ = box(S_, ax, BOX), box(C_, ax, BOX)
    S_, C_ = box(S_, 3, 3), box(C_, 3, 3)  # light vertical smoothing (12 mm)
    # Blend neighbouring normal directions (circular over the 8 side bins).
    side = slice(0, 8)
    S_[side] = (np.roll(S_[side], 1, 0) + 2 * S_[side] + np.roll(S_[side], -1, 0)) / 4
    C_[side] = (np.roll(C_[side], 1, 0) + 2 * C_[side] + np.roll(C_[side], -1, 0)) / 4
    grid = S_ / np.maximum(C_, 1e-6)
    # Clean-up along the height of each grid column: tape is ~5 cm tall, so
    # runs thinner than 2.4 cm are scan specks (opening), and gaps under
    # 2.4 cm inside a band are holes (closing).
    def zshift(a, k):
        out = np.zeros_like(a)
        if k > 0:
            out[..., k:] = a[..., :-k]
        elif k < 0:
            out[..., :k] = a[..., -k:]
        else:
            out[:] = a
        return out
    def zdil(a, r):
        out = a.copy()
        for k in range(1, r + 1):
            out |= zshift(a, k) | zshift(a, -k)
        return out
    def zero(a, r):
        return ~zdil(~a, r)
    def xyshift(a, ax, k):
        out = np.zeros_like(a)
        src = [slice(None)] * a.ndim
        dst = [slice(None)] * a.ndim
        if k > 0:
            dst[ax], src[ax] = slice(k, None), slice(None, -k)
        else:
            dst[ax], src[ax] = slice(None, k), slice(-k, None)
        out[tuple(dst)] = a[tuple(src)]
        return out
    def xydil(a, r):
        out = a.copy()
        for ax in (1, 2):
            cur = out.copy()
            for k in range(1, r + 1):
                cur |= xyshift(out, ax, k) | xyshift(out, ax, -k)
            out = cur
        return out
    on = grid > TAPE_T
    opened = zdil(zero(on, 3), 3)
    gate = zdil(opened, 2).astype(np.float32)
    closed = zero(zdil(opened, 3), 3)                    # vertical gaps < 2.4 cm
    closed = ~xydil(~xydil(closed, 3), 3) | closed     # lateral gaps < 6 cm
    holes = (closed & ~opened).astype(np.float32)
    t = grid_lookup(grid, mn_, co, nrm)
    sd = t - TAPE_T  # >0 = tape (per-vertex; per-pixel value comes from the grid)
    grids[obj.name] = (grid, gate, holes, mn_, co, nrm)
    vert_vals[obj.name] = (np.stack([sd, dark_f], 1), edge_len)
    print(f'{obj.name}: verts={nv} edge={edge_len * 1000:.1f}mm iters={iters}')

# Pass 2: rasterise. Dark: vertex field, linear. Tape: each pixel's own 3D
# point is looked up trilinearly in the smoothed height grid, so tape edges
# are smooth level lines (straight bands), independent of the scan's
# irregular triangles. Thresholds are applied per pixel (crisp edges).
S = OUT_SIZE
tape_px = np.zeros((S, S), np.float32)
dark_px = np.zeros((S, S), np.float32)
used_s = np.zeros((S, S), bool)
for obj, tverts, *_ in per_mesh:
    tris, _ = mesh_arrays(obj.data, (S, S))
    vv, edge_len = vert_vals[obj.name]
    grid, gate, holes, mn_, co, nrm = grids[obj.name]
    pix, pts, bins = [], [], []
    for tri, tv in zip(tris, tverts):
        res = tri_pixels(tri, S, S, 1.0)
        if res is None:
            continue
        sl, inside, bary = res
        if not inside.any():
            continue
        bc = np.clip(bary[inside], 0, 1)
        bc /= np.maximum(bc.sum(-1, keepdims=True), 1e-6)
        ys, xs = np.nonzero(inside)
        flat = (ys + sl[0].start) * S + (xs + sl[1].start)
        dark_px.flat[flat] = bc @ vv[tv, 1]
        used_s.flat[flat] = True
        pix.append(flat)
        pts.append(bc @ co[tv])
        bins.append(bc @ nrm[tv])  # interpolated normal per pixel
    pix, pts, pn = np.concatenate(pix), np.concatenate(pts), np.concatenate(bins)
    val = grid_lookup(grid, mn_, pts, pn)
    tv_ = np.clip((val - TAPE_T) / 0.04 + 0.5, 0, 1)
    tv_ *= grid_lookup(gate, mn_, pts, pn) > 0.5                       # specks -> 0
    tape_px.flat[pix] = np.maximum(tv_, grid_lookup(holes, mn_, pts, pn) > 0.5)  # holes -> 1
fill_px = smooth(0.38, 0.44, dark_px) * (1 - tape_px)

# Per-texel detail, box-downscaled to the output size.
f = w // S
def down(a):
    return a[:S * f, :S * f].reshape(S, f, S, f).mean((1, 3))
hue_s = down(hue_m)
dark_s = down(1 - smooth(0.06, 0.14, mx))  # only near-black details keep the photo

keep_dark = dark_s * (1 - fill_px)             # zips, seams, lettering
R = 1 - keep_dark  # tape is composited over in the shader, after the tint
B = np.maximum(fill_px, (1 - hue_s) * (1 - dark_s))
G = tape_px
channels = []
for c in (R, G, B):
    c = c * used_s
    for _ in range(3):  # bleed into unused atlas space against mip bleeding
        pad = np.pad(c, 1, mode='edge')
        nb = np.max([pad[1:-1, :-2], pad[1:-1, 2:], pad[:-2, 1:-1], pad[2:, 1:-1]], axis=0)
        c = np.where(used_s, c, np.maximum(c, nb))
    channels.append(c)

lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
lum = lin @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
ref = float(np.median(lum[used & (hue_m > 0.9)]))
tape_ref = float(np.median(lum[used & grey]))

outimg = bpy.data.images.new('fabric_mask', S, S, alpha=False)
outimg.colorspace_settings.name = 'Non-Color'
outpx = np.stack(channels + [np.ones((S, S), np.float32)], axis=2)
outimg.pixels.foreach_set(outpx.astype(np.float32).ravel())
outimg.filepath_raw = out
outimg.file_format = 'PNG'
outimg.save()
u = max(int(used_s.sum()), 1)
print(f'MASK {out} hue={h0 * 360:.0f}deg ref_luminance={ref:.4f} tape_luminance={tape_ref:.4f} '
      f'recolour={float((R * used_s > 0.5).sum()) / u:.1%} tape={float((G * used_s > 0.5).sum()) / u:.1%} '
      f'fill={float((fill_px * used_s > 0.5).sum()) / u:.1%}')
