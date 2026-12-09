"""Garment pipeline, step 2: author the zone map (no hand painting needed).

The scan wears the real products (Sioen QRUX / BEAQON for Strassenbau), so
its colours already say where tapes and navy panels are; what is wrong with
them is the edge: thresholds on a noisy photo leave ragged borders. Here
the decision is made on the clean garment shell instead of on texels:

  1. every shell vertex reads the first guess (<look>-guess.png, baked by
     build_garments.py): primary / tape / secondary / keep (photo);
  2. those labels are smoothed over the surface (graph diffusion along the
     mesh, about SIGMA wide), so a border follows the panel, not the noise;
  3. tapes are rebuilt as clean bands: each tape of the scan (closed over
     small gaps) gets a plane fitted to it and becomes the strip of the
     tape's measured width around that plane, so its edges are straight;
  4. product details the scan does not show are added as distance fields:
     navy cuffs (CUFF) and a navy hem band (HEM) on the jacket;
  5. the scores are baked onto PaintUV (Cycles, float) and the zone of each
     texel is the largest score: borders are straight inside a triangle,
     so they stay smooth at any zoom.

Keep-the-photo spots (prints, labels) are taken from the guess texel by
texel, minus specks. Writes <look>-zones.png (the previous one, if any, to <look>-zones-prev.png).
paint_zones.py can still touch it up by hand; build_web.py ships it.

    blender -b assets-src/strassenbau-v2/strassenbau.blend --python scripts/garments/author_zones.py -- strassenbau
"""
import os
import shutil
import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
LOOK = argv[0]
DIR = os.path.dirname(bpy.data.filepath)
GARMENTS = ('Worker_fabric_primary', 'Worker_trousers')
JACKET = 'Worker_fabric_primary'
TEX = 4096
SIGMA = 0.010        # m: smoothing of tape / panel borders
# per garment: smoothing of the secondary panels (m) and, for trousers, the
# yellow gap kept between the secondary panels and the top tape (m)
# 'front_panels_convex': secondary panels on the front (bigger than the area
# in m^2) become their convex outline seen from the front: QRUX's chest panel
# is a clean four-sided piece, the scan's border wanders by centimetres
GARMENT_RULES = {
    'Worker_fabric_primary': {'sigma': 0.018, 'front_panels_convex': 0.004},
    'Worker_trousers': {'sigma': 0.014, 'gap_above_tape': 0.03},
}
CUFF = 0.05          # m: navy cuff, measured up from the sleeve end
HEM = 0.022          # m: navy hem band, measured up from the jacket hem
CLEAR = 0.04         # m: above cuff and hem, the scan's navy is cleared this far
ARM_R = 0.07         # m: radius around the sleeve axis that counts as sleeve
EDGE = 0.003         # m: a field's score is 1 + distance / EDGE (1 at its edge)
CUT_EDGE = 0.02      # m: same for primary/secondary cuts (kept within +-1)
TAPE_CLOSE = 0.01    # m: gaps in a scan tape closed before fitting its band
TAPE_MAX_W = 0.065   # m: a fitted band wider than this is two tapes: split
TAPE_REACH = 0.08    # m: how far past the scan tape its band may run
TAPE_END = 0.025     # m: smoothing that rounds off where a band stops
TAPE_MIN = 0.0008    # m^2: smaller tape pieces are dropped (noise)
KEEP_OPEN = 1        # px: keep spots thinner than this are dropped
KEEP_ON = ('Worker_fabric_primary',)   # garments with prints / labels to keep


def mesh(o):
    me = o.data
    mw = np.array(o.matrix_world)
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32); me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get('vertices', tri)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers['PaintUV'].data.foreach_get('uv', uv)
    return co, tri.reshape(-1, 3), lv, uv.reshape(-1, 2)


def labels(lv, uv, n, img):
    """Per-vertex shares of (primary, tape, secondary, keep) from the guess."""
    H, W = img.shape[:2]
    x = np.clip((uv[:, 0] * W).astype(int), 0, W - 1)
    y = np.clip((uv[:, 1] * H).astype(int), 0, H - 1)
    rgb = img[y, x, :3]
    s = rgb.sum(1)
    hot = np.zeros((len(lv), 4), np.float32)
    hot[np.arange(len(lv)), np.argmax(rgb, 1)] = 1.0
    hot[s < 0.5] = (0, 0, 0, 1)
    out = np.zeros((n, 4), np.float32); cnt = np.zeros(n, np.float32)
    np.add.at(out, lv, hot); np.add.at(cnt, lv, 1.0)
    return out / np.maximum(cnt, 1)[:, None]


def smoother(co, tri):
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    e = np.unique(np.sort(e, 1), axis=0)
    ln = np.linalg.norm(co[e[:, 0]] - co[e[:, 1]], axis=1)
    w = 1.0 / np.maximum(ln, 1e-5)
    deg = np.zeros(len(co)); np.add.at(deg, e[:, 0], w); np.add.at(deg, e[:, 1], w)
    h2 = float((w * ln ** 2).sum() / w.sum())

    def run(f, sigma, mask=None):
        """Diffuse f (n x k) over the surface; mask (n,) weights the sources."""
        alpha = 0.5
        iters = max(1, int(round(sigma ** 2 / (alpha * h2 / 2))))
        m = np.ones(len(co)) if mask is None else mask.astype(np.float64)
        g = np.concatenate([f * m[:, None], m[:, None]], 1).astype(np.float64)
        n = len(co)
        for _ in range(iters):
            acc = np.stack([np.bincount(e[:, 0], g[e[:, 1], j] * w, n) + np.bincount(e[:, 1], g[e[:, 0], j] * w, n)
                            for j in range(g.shape[1])], 1)
            g = (1 - alpha) * g + alpha * acc / deg[:, None]
        return (g[:, :-1] / np.maximum(g[:, -1:], 1e-6)).astype(np.float32), iters
    return run, np.sqrt(h2)


def graph(co, tri):
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    e = np.unique(np.sort(e, 1), axis=0)
    ln = np.linalg.norm(co[e[:, 0]] - co[e[:, 1]], axis=1)
    return e, float(ln.mean())


def dilate(mask, e, hops):
    m = mask.copy()
    for _ in range(hops):
        a, b = m[e[:, 0]], m[e[:, 1]]
        m[e[a & ~b, 1]] = True
        m[e[b & ~a, 0]] = True
    return m


def components(mask, e):
    lab = np.where(mask, np.arange(len(mask)), -1)
    ee = e[mask[e[:, 0]] & mask[e[:, 1]]]
    while True:
        m = np.minimum(lab[ee[:, 0]], lab[ee[:, 1]])
        old = lab.copy()
        np.minimum.at(lab, ee[:, 0], m); np.minimum.at(lab, ee[:, 1], m)
        lab[mask] = lab[lab[mask]]
        if (lab == old).all():
            return lab


def near_components(co, mask, cell):
    """Components of the masked vertices by 3D nearness (cells of `cell` m,
    26-neighbours): the outer and inner side of the shell are one piece."""
    lab = np.full(len(co), -1)
    k = np.floor(co[mask] / cell).astype(np.int64)
    key = (k[:, 0] + 4096) * 8192 * 8192 + (k[:, 1] + 4096) * 8192 + (k[:, 2] + 4096)
    uk, inv = np.unique(key, return_inverse=True)
    cl = np.arange(len(uk))
    offs = [(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) if (a, b, c) != (0, 0, 0)]
    nb = []
    for a, b, c in offs:
        q = uk + a * 8192 * 8192 + b * 8192 + c
        j = np.searchsorted(uk, q); j[j >= len(uk)] = 0
        hit = uk[j] == q
        nb.append((np.where(hit)[0], j[hit]))
    while True:
        old = cl.copy()
        for i, j in nb:
            np.minimum.at(cl, i, cl[j])
        cl = cl[cl]
        if (cl == old).all():
            break
    lab[np.where(mask)[0]] = cl[inv]
    return lab


def vertex_area(co, tri):
    a = np.linalg.norm(np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]]), axis=1) / 2
    out = np.zeros(len(co)); np.add.at(out, tri.ravel(), np.repeat(a / 3, 3))
    return out


def tape_bands(co, tri, tape, name, run):
    """Scores of the rebuilt tapes, (n, layers): 1 at a band edge, > 1 inside.

    Bands that come close to each other go to different layers (channels):
    the zone of a texel is the largest channel, and a long triangle that
    spans two bands would otherwise blend their scores and grow spikes."""
    e, h = graph(co, tri)
    area = vertex_area(co, tri)
    close = max(1, int(round(TAPE_CLOSE / h)))
    reach = max(1, int(round(TAPE_REACH / h)))
    grown = dilate(tape, e, close)
    lab = near_components(co, grown, 0.008)
    bands = []
    fn = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
    vn = np.zeros_like(co); np.add.at(vn, tri.ravel(), np.repeat(fn, 3, 0))
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    def fit(src, axes=((2, 0, 1), (0, 1, 2), (1, 0, 2))):
        """Band = strip around a plane: one coordinate (z for a level tape,
        x or y for one running up or over the shoulder) as a linear function
        of the other two, leaning to axis-aligned; the narrowest fit wins."""
        p = co[src]; w = area[src]
        m = (p * w[:, None]).sum(0) / w.sum()
        # the band's plane stands across the cloth: not along its normal
        # (both sides of the shell count, so the normal's sign is dropped)
        nrm = (np.abs(vn[src]) * w[:, None]).sum(0) / w.sum()
        best = None
        for t, u, v in axes:
            if len(axes) > 1 and nrm[t] > 0.6:
                continue
            X = np.stack([p[:, u] - m[u], p[:, v] - m[v], np.ones(len(p))], 1)
            A = (X * w[:, None]).T @ X + np.diag([1.0, 1.0, 0.0]) * w.sum() * 0.15 ** 2
            beta = np.linalg.solve(A, (X * w[:, None]).T @ p[:, t])
            r = p[:, t] - X @ beta
            hw = np.sqrt(3 * (w * r ** 2).sum() / w.sum())
            if best is None or hw < best[3]:
                Xa = np.stack([co[:, u] - m[u], co[:, v] - m[v], np.ones(len(co))], 1)
                best = ('xyz'[t], m, beta, hw, co[:, t] - Xa @ beta)
        return best

    todo = [(lab == k) & tape for k in np.unique(lab[lab >= 0])]
    done = []
    while todo:
        src = todo.pop()
        if area[src].sum() < TAPE_MIN:
            continue
        # tapes one above the other, closed into one piece: split at the gap
        _, _, _, hw, res = fit(src, ((2, 0, 1),))
        if 2 * hw > TAPE_MAX_W:
            r = np.sort(res[src])
            g = np.argmax(np.diff(r))
            if r[g + 1] - r[g] > 0.008:
                cut = (r[g] + r[g + 1]) / 2
                todo += [src & (res <= cut), src & (res > cut)]
                continue
            # no gap (a sleeve tape meeting a body tape): two-means on height,
            # kept if both halves are tape-wide
            cut = 0.0
            for _ in range(10):
                lo, hi = src & (res <= cut), src & (res > cut)
                if not lo.any() or not hi.any():
                    break
                cut = (res[lo].mean() + res[hi].mean()) / 2
            if lo.any() and hi.any() and all(2 * fit(h, ((2, 0, 1),))[3] <= TAPE_MAX_W for h in (lo, hi)):
                todo += [lo, hi]
                continue
        done.append(src)

    # pieces of one tape (both sides of a split, a tape broken by a fold):
    # same plane within 1.5 cm where they meet -> one band
    merged = True
    while merged:
        merged = False
        fits = [fit(s_) for s_ in done]
        for i in range(len(done)):
            for j in range(i + 1, len(done)):
                if fits[i][0] != fits[j][0]:
                    continue
                if not (dilate(done[i], e, close + 2) & done[j]).any():
                    continue
                both = done[i] | done[j]
                if 2 * fit(both)[3] <= max(2 * fits[i][3], 2 * fits[j][3]) + 0.008:
                    done[i] = both; del done[j]; merged = True
                    break
            if merged:
                break

    for src in done:
        axis, m, beta, hw, res = fit(src)
        # the band runs on along its own strip (a full ring on a leg); where
        # the scan tape stops, it stops too, on a smooth line (diffused
        # reach of the scan tape) a little past it
        # (5 cm of margin around the strip: a long triangle across the band
        # edge must have linear values at both ends, or its edge snaps to a
        # vertex)
        slab = np.abs(res) < hw + 0.05
        lab2 = components(slab, e)
        ids = np.unique(lab2[src & slab])
        strip = np.isin(lab2, ids[ids >= 0])
        ext = strip & dilate(src, e, reach)
        r, _ = run(ext[:, None].astype(np.float32), TAPE_END)
        # linear in the distance (no clamp): the 1-level, where the band
        # meets the smoothed primary/secondary, then cuts each triangle on a
        # straight line at the band edge; the end is the half-level of the
        # smoothed reach
        lin = 1.0 + (hw - np.abs(res)) / EDGE
        lin = np.minimum(lin, 1.0 + (r[:, 0] - 0.5) / (EDGE * 20))
        sc = np.where(strip, lin, np.minimum(lin, -5.0))    # never above the line
        dom = strip & (r[:, 0] > 0.05)
        bands.append((sc.astype(np.float32), dilate(dom & (lin > -25.0), e, 3)))
        print(f'  TAPE {name} across {axis} at {m.round(3)}, width {2 * hw * 1000:.0f} mm, slope {beta[0]:+.2f} {beta[1]:+.2f}, area {area[src].sum() * 1e4:.0f} cm2')

    layers = []          # [field, support]
    for sc, sup in sorted(bands, key=lambda b: -b[1].sum()):
        for L in layers:
            if not (L[1] & sup).any():
                L[0] = np.maximum(L[0], sc); L[1] |= sup
                break
        else:
            layers.append([sc, sup.copy()])
    print(f'  TAPE {name}: {len(bands)} bands in {len(layers)} layers')
    return np.stack([L[0] for L in layers], 1) if layers else np.full((len(co), 1), -1e3, np.float32)


def hull2d(p):
    """Convex hull (counter-clockwise) of 2D points, monotone chain."""
    p = np.unique(p.round(5), axis=0)
    p = p[np.lexsort((p[:, 1], p[:, 0]))]

    def half(pts):
        h = []
        for q in pts:
            while len(h) >= 2 and np.cross(h[-1] - h[-2], q - h[-2]) <= 0:
                h.pop()
            h.append(q)
        return h
    lo, hi = half(p), half(p[::-1])
    return np.array(lo[:-1] + hi[:-1])


def convex_front_panels(co, tri, rb, min_area, name):
    """Secondary panels on the front -> their convex outline (x, z)."""
    e, h = graph(co, tri)
    area = vertex_area(co, tri)
    front = co[:, 1] < -0.03
    sec = (rb[:, 1] > rb[:, 0]) & front
    lab = components(sec, e)
    for k in np.unique(lab[lab >= 0]):
        comp = lab == k
        if area[comp].sum() < min_area:
            continue
        P = co[:, [0, 2]]
        H = hull2d(P[comp])
        # signed distance to the hull, > 0 inside (min over its edges)
        a, b = H, np.roll(H, -1, 0)
        d = b - a; nrm = np.stack([-d[:, 1], d[:, 0]], 1) / np.linalg.norm(d, axis=1)[:, None]
        sd = ((P[:, None, :] - a[None]) * nrm[None]).sum(2).min(1)
        dom = front & (sd > -0.03) & (co[:, 1] < co[comp, 1].max() + 0.02)
        margin = np.clip(sd / CUT_EDGE, -1.0, 1.0)
        rb[dom, 1] = 0.5 + margin[dom] / 2
        rb[dom, 0] = 0.5 - margin[dom] / 2
        print(f'  SECONDARY {name}: front panel {area[comp].sum() * 1e4:.0f} cm2 -> convex, {len(H)} corners')


def jacket_fields(co):
    """Signed distances (m, > 0 inside) of the navy cuffs and hem band, and
    the height above the line under which the scan's own navy is cleared
    (CLEAR above the cuff / hem), so only the clean bands stay there."""
    cuff = np.full(len(co), -1.0, np.float32)
    clear = np.full(len(co), 1.0, np.float32)
    arm = np.zeros(len(co), bool)
    for s in (-1, 1):
        low = (co[:, 2] < 0.0) & (s * co[:, 0] > 0.215)
        c = co[low, :2].mean(0)
        for _ in range(3):
            near = (co[:, 2] < 0.03) & (np.linalg.norm(co[:, :2] - c, axis=1) < 0.08)
            c = co[near, :2].mean(0)
        a = (np.linalg.norm(co[:, :2] - c, axis=1) < ARM_R) & (co[:, 2] < 0.12)
        z_end = np.percentile(co[a, 2], 0.5)
        cuff[a] = (z_end + CUFF) - co[a, 2]
        clear[a] = co[a, 2] - (z_end + CUFF + CLEAR)
        arm |= a
        print(f'SLEEVE {"right" if s < 0 else "left"}: axis ({c[0]:+.3f}, {c[1]:+.3f}), end z {z_end:+.3f}')
    torso = ~arm
    yc = co[torso, 1].mean()
    th = np.arctan2(co[:, 0], -(co[:, 1] - yc))
    nb = 72
    b = ((th + np.pi) / (2 * np.pi) * nb).astype(int) % nb
    hem_z = np.array([np.percentile(co[torso & (b == i), 2], 1) if (torso & (b == i)).sum() > 20 else np.nan for i in range(nb)])
    ok = ~np.isnan(hem_z)
    hem_z = np.interp(np.arange(nb), np.arange(nb)[ok], hem_z[ok], period=nb)
    k = np.array([1, 2, 3, 2, 1], float); k /= k.sum()
    hem_z = np.convolve(np.concatenate([hem_z[-2:], hem_z, hem_z[:2]]), k, 'valid')
    # continuous in angle: interpolate between bin centres
    pos = (th + np.pi) / (2 * np.pi) * nb - 0.5
    hz = np.interp(pos, np.arange(nb), hem_z, period=nb)
    hem = np.where(torso, (hz + HEM) - co[:, 2], -1.0).astype(np.float32)
    clear = np.where(torso, co[:, 2] - (hz + HEM + CLEAR), clear).astype(np.float32)
    print(f'HEM z {hem_z.min():+.3f} .. {hem_z.max():+.3f}')
    return cuff, hem, clear


guess_img = bpy.data.images.load(os.path.join(DIR, f'{LOOK}-guess.png'), check_existing=True)
GW, GH = guess_img.size
guess = np.empty(GW * GH * 4, np.float32); guess_img.pixels.foreach_get(guess)
guess = guess.reshape(GH, GW, 4)

scores = {}
for name in GARMENTS:
    o = bpy.data.objects[name]
    co, tri, lv, uv = mesh(o)
    lab = labels(lv, uv, len(co), guess)
    run, h = smoother(co, tri)
    keep_src = lab[:, 3]
    # primary vs secondary: smoothed, tape and keep spots don't vote
    rule = GARMENT_RULES.get(name, {})
    rb, it = run(lab[:, [0, 2]], rule.get('sigma', SIGMA), mask=(lab[:, 1] < 0.5) & (keep_src < 0.5))
    rb /= np.maximum(rb.sum(1, keepdims=True), 1e-6)
    t_s, _ = run(lab[:, 1:2], SIGMA * 0.6)
    tape = tape_bands(co, tri, t_s[:, 0] > 0.5, name, run)
    if 'front_panels_convex' in rule:
        convex_front_panels(co, tri, rb, rule['front_panels_convex'], name)
    if 'gap_above_tape' in rule:
        # BEAQON: the navy panels stop a little above the upper tape of each
        # leg (a level edge), the yellow shows between them
        for sgn in (-1, 1):
            leg = sgn * co[:, 0] > 0.02
            on_tape = leg & (tape.max(1) > 1.0)
            if not on_tape.any():
                continue
            z_cut = co[on_tape, 2].max() + rule['gap_above_tape']
            margin = np.clip(np.minimum(rb[:, 1] - rb[:, 0], (co[:, 2] - z_cut) / CUT_EDGE), -1.0, 1.0)
            rb[leg, 1] = 0.5 + margin[leg] / 2
            rb[leg, 0] = 0.5 - margin[leg] / 2
            print(f'  SECONDARY {name}: {"right" if sgn < 0 else "left"} leg stops at z {z_cut:+.3f}')
    if name == JACKET:
        cuff, hem, clear = jacket_fields(co)
        margin = np.clip(np.minimum(rb[:, 1] - rb[:, 0], clear / CUT_EDGE), -1.0, 1.0)
        rb[:, 1] = 0.5 + margin / 2; rb[:, 0] = 0.5 - margin / 2
    # channels: primary, secondary, tape layers
    ch = np.concatenate([rb[:, :1], rb[:, 1:2], tape], 1)
    if name == JACKET:
        for f in (cuff, hem):
            ch[:, 1] = np.maximum(ch[:, 1], 1.0 + f / EDGE)
            # the tape and the primary give way inside the field
            ch[:, 0] = np.minimum(ch[:, 0], 1.0 - f / EDGE)
            ch[:, 2:] = np.minimum(ch[:, 2:], (1.0 - f / EDGE)[:, None])
    win = np.minimum(np.argmax(ch, 1), 2)
    share = np.bincount(win, minlength=3)[[0, 2, 1]] / len(ch)
    print(f'ZONES {name}: edge {h * 1000:.1f} mm, {it} smoothing passes, primary {share[0]:.2f} tape {share[1]:.2f} secondary {share[2]:.2f}')
    scores[name] = ch
    if os.environ.get('ZONES_DEBUG'):
        np.savez(os.path.join(os.environ['ZONES_DEBUG'], f'{name}.npz'), co=co, tri=tri, ch=ch, lab=lab)


def bake(channel_fn, label):
    img = bpy.data.images.new(f'ZScore_{label}', TEX, TEX, alpha=False, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    for name in GARMENTS:
        o = bpy.data.objects[name]; me = o.data
        attr = me.attributes.get('ZScore') or me.attributes.new('ZScore', 'FLOAT_COLOR', 'POINT')
        v = channel_fn(name)
        col = np.concatenate([v, np.ones((len(v), 1), np.float32)], 1)
        attr.data.foreach_set('color', col.ravel())
        mat = bpy.data.materials.get(f'ZScoreBake_{name}') or bpy.data.materials.new(f'ZScoreBake_{name}')
        mat.use_nodes = True
        nt = mat.node_tree; nt.nodes.clear()
        at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_name = 'ZScore'; at.attribute_type = 'GEOMETRY'
        em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(at.outputs['Color'], em.inputs['Color'])
        out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs['Surface'])
        tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = img; nt.nodes.active = tn
        me.materials.clear(); me.materials.append(mat)
        me.uv_layers.active = me.uv_layers['PaintUV']
        o.hide_render = False; o.hide_set(False)
    for x in bpy.context.selected_objects:
        x.select_set(False)
    for name in GARMENTS:
        bpy.data.objects[name].select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects[GARMENTS[0]]
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 1; sc.cycles.device = 'CPU'
    sc.render.bake.use_selected_to_active = False
    sc.render.bake.margin = 16
    sc.render.bake.target = 'IMAGE_TEXTURES'
    sc.render.bake.use_clear = True
    bpy.ops.object.bake(type='EMIT')
    px = np.empty(TEX * TEX * 4, np.float32); img.pixels.foreach_get(px)
    print(f'BAKED {label}')
    return px.reshape(TEX, TEX, 4)


NZ = max(c.shape[1] for c in scores.values())       # zone channels
NCH = NZ + 1 + (-(NZ + 1)) % 3                         # + "keep allowed" (garment)


def group(n, g):
    c = scores[n]
    allow = np.full((len(c), 1), 1.0 if n in KEEP_ON else 0.0, np.float32)
    c = np.concatenate([c, np.full((len(c), NZ - c.shape[1]), -1e3, np.float32), allow,
                        np.full((len(c), NCH - NZ - 1), -1e3, np.float32)], 1)
    return c[:, 3 * g:3 * g + 3]


S = np.concatenate([bake(lambda n: group(n, g), f'ch{g}')[..., :3] for g in range(NCH // 3)], 2)
allow_keep = S[..., NZ] > 0.5
S = S[..., :NZ]


def opened(m, r):
    def shift_all(a, op):
        out = a.copy()
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                out = op(out, np.roll(np.roll(a, dy, 0), dx, 1))
        return out
    return shift_all(shift_all(m, np.logical_and), np.logical_or)


gk = guess[..., :3].sum(2) < 0.5
if (GW, GH) != (TEX, TEX):
    gk = gk[(np.arange(TEX) * GH // TEX)][:, (np.arange(TEX) * GW // TEX)]
inside = np.abs(S).max(2) > 1e-6                     # baked texels (islands + margin)
K = opened(gk, KEEP_OPEN) & inside & allow_keep
print(f'KEEP {K.mean() * 100:.2f}% of the map')
cls = np.argmax(S, 2)                                 # 0 primary, 1 secondary, 2+ tape
zones = np.zeros((TEX, TEX, 4), np.float32); zones[..., 3] = 1.0
zones[cls == 0, 0] = 1.0
zones[cls >= 2, 1] = 1.0
zones[cls == 1, 2] = 1.0
zones[~inside] = (1, 0, 0, 1)                         # outside the islands: primary
zones[K] = (0, 0, 0, 1)

path = os.path.join(DIR, f'{LOOK}-zones.png')
if os.path.exists(path):
    shutil.copyfile(path, os.path.join(DIR, f'{LOOK}-zones-prev.png'))
out = bpy.data.images.new(f'{LOOK}-zones-authored', TEX, TEX, alpha=False)
out.colorspace_settings.name = 'Non-Color'
out.pixels.foreach_set(zones.ravel())
out.filepath_raw = path; out.file_format = 'PNG'; out.save()
print('WROTE', path)
