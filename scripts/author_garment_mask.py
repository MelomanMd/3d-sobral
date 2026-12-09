"""Author the jacket/trousers recolour mask in the clean SobralUV layout.

Input is what scripts/unwrap_scan_garments.py wrote: the scan photo baked into
the SobralUV layout (-bake.png), the part-id map (-parts.png) and the layout
(-layout.json). In that layout every garment part is a cylinder unrolled
around the body, so the reflective bands are (nearly) horizontal strips.

Outputs (SobralUV / TEXCOORD_1):
  <out>.png        zone map, RGB = primary fabric, reflective tape, secondary
                   (contrast) panels; keep-the-photo = 1 - R - G - B (prints);
  <out>-shade.png  fold shading per zone, normalised to the zone's local mean
                   (grey, value = shade / 1.25).
The viewer colours each zone (primary / secondary from the palette, tape fixed
silver) and multiplies the shading map, so the photo's colours and lighting
never reach the recoloured surface.

Bands are not traced texel by texel. Per part, the row profile of grey texels
gives each band's height and width; per column block the band centre is
measured (longest run of tape rows), a robust local-linear curve is fitted
through those centres (no polynomial end swings, ends held), and the tape is
drawn as a strip of the band's median width around it, anti-aliased.
The output is a plain RGB PNG and can be retouched in any paint program.

    blender -b --python scripts/author_garment_mask.py -- \
        assets-src/strassenbau public/models/masks/strassenbau-garments.png
"""
import json
import os
import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
prefix, out = argv[0], argv[1]
HOOD_TAPE = True    # the hood has one band over the crown (vertical in the layout)
BLOCK = 24          # px per column block for band-centre measurements
BLEED = 16          # px of colour bleed past the part edges (mipmaps: thin seam lines otherwise)
GAP = 6             # px of non-grey rows bridged inside a band (tape pattern lines)
SUPPORT = 0.30      # share of photo tape in a strip column for the band to exist there
GAP_COLS = 80       # px (~8 cm) of missing band bridged along a part (blurry scan spots)
MIN_RUN = 30        # px: shorter band pieces are dropped
SEC_OPEN = 6        # px: opening radius: no crease lines and no narrow scan shards (<12 mm)
SEC_CLOSE = 4       # px: closing radius, fills notches along panel edges
SEC_MIN_AREA = 1500 # px (~14 cm2): smaller dark islands are not panels
SEC_HOLE = 600      # px: smaller light holes inside a panel are filled
SEC_EDGE = 8        # px: panels are extended this far past the part edges
TAPE_PATTERN = False #  fabric-coloured gaps inside the bands take the primary colour
TAPE_GAP = 6        # px: gap between a panel and a band that is closed
SEAM_BAND = 25      # px: a piece this close to a leg chart's side edge lies on the seam
PANEL_STRAIGHT = 31 # px: window of the panel edge straightening
SEC_RECT = 10       # px: square close/open that straightens panel edges (features < 2 cm go)
WAIST_MM = 0        # trouser top: no secondary (0: the trousers do have a navy waistband)
PAINT_CELL = 8       # px cells for the stray-sample filter
PAINT_MIN_NEAR = 6   # samples needed in the 3x3 cells around a sample
PIPING = False       # auto-detect thin navy piping (off: catches hood-lining specks; SYMC is painted)
PIPING_MIN_AREA = 150  # px: thin navy strips shorter than ~5 cm are noise
KEEP_PRINTS = True  # small white prints/labels keep the photo
KEEP_MAX_AREA = 4000
KEEP_MIN_AREA = 250  # px: smaller white dots are scan specks, not prints
WAISTBAND = True
WAISTBAND_H = 40     # px: waistband height below the top full-width row
WAISTBAND_FRAC = 0.4
WAISTBAND_RUN = 12   # px: smallest gap closed / run kept along the band
FREE_TAPES = True
FREE_TAPE_MIN = 300  # px (smaller grey pills are not tapes)...
FREE_TAPE_MIN_FRAG = 120  # px: ...unless they continue an accepted piece
FREE_TAPE_FRAG_GAP = 10   # px
FREE_TAPE_MAX_MX = 0.80
FREE_TAPE_MIN_SOLID = 0.25  # curved bands (shoulder arcs) pass with a lower box fill...
FREE_TAPE_CORE = 0.18       # ...when this share of them survives a 3 px erosion
FREE_TAPE_RING_DARK = 0.4   # piece with this share of navy around it = piping in a panel, not tape
PANEL_KEEP_THICK = 6       # px: panel parts at least 2x this thick survive straightening
SEC_GAP = 20               # px: gap between navy pieces (piping line) closed where the photo is not yellow
FREE_TAPE_SIDE = False     # free pieces glued along a fitted band's side (off: on this scan they are the real tape flaring over folds)
FREE_TAPE_SIDE_MIN = 15    # px: contact running along the band at least this long
FREE_TAPE_SIDE_MAX = 6000  # px: bigger pieces are tapes of their own
FREE_TAPE_SIDE_R = 40      # px: band direction measured this close to the contact
FREE_TAPE_LINE = True      # straight free tapes: long edges on fitted lines
FREE_TAPE_LINE_TOL = 3     # px: an edge point this close to the line is on it
FREE_TAPE_LINE_SHARE = 0.7  # share of edge points on the line for a straight band
FREE_TAPE_LINE_MIN = 60    # px: shorter pieces are left as they are
FREE_TAPE_ROUND = 6        # px: box radius that rounds the step where a band meets a free piece
FREE_TAPE_BRIDGE = 7        # px: crack between a band and its cut-off edge piece that is closed
NO_SECONDARY_PARTS = ()  # jacket charts without secondary (off: the QRUX jacket on sobral.ch has the navy chest pocket, collar lining, SYNQ strip)
POCKET_MAX_AREA = 0         # px: closed dark leg islands below this -> primary (off: the BEAQON thigh pocket has a navy flap)
POCKET_WAIST_GAP = 20       # px below the waistband rows: islands reaching higher belong to the waist
INSEAM = True               # the navy inner-leg strip (BEAQON on sobral.ch): crotch to the first tape, even width
INSEAM_FULL = 0.9           # crotch row: highest row where the leg chart is this share of its median width
INSEAM_CAP = 120            # px: wider runs from the chart edge are knee panels, not the strip
INSEAM_Q = 75               # percentile of the measured edge widths
INSEAM_SMOOTH = 30          # rows: running mean of the chart outline the strip follows
INSEAM_CLEAN = 30           # px past the strip where ragged scan navy is dropped
KNEE = True                 # BEAQON back knee panel: inseam strip to the panel's outer side, first tape up
KNEE_Q = 5                  # percentile of the scan blob's columns taken as its sides
KNEE_CLEAN = 6              # px: the scan blob is dropped with this margin before the panel goes in
PAINT_GROW = 10             # px: a painted secondary band grows into adjacent dark texels
SHADE_RADIUS = 40   # px (~4 cm) box radius of the local mean (3 passes ~ 12 cm): keeps the big folds
SHADE_PRIMARY = (0.72, 1.18)    # clamp of the normalised fold shading per zone
SHADE_TAPE = (0.75, 1.25)
SHADE_SECONDARY = (0.80, 1.15)
SHADE_SCALE = 1.25  # shade PNG stores shade / SHADE_SCALE


def load(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)  # rows bottom-up = v up


def save(path, rgb):
    h, w = rgb.shape[:2]
    img = bpy.data.images.new('mask', w, h, alpha=False)
    rgba = np.ones((h, w, 4), np.float32)
    rgba[:, :, :3] = rgb
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def shift_op(a, r, op, axis):
    outp = a.copy()
    for k in range(1, r + 1):
        outp = op(outp, np.roll(a, k, axis))
        outp = op(outp, np.roll(a, -k, axis))
    return outp


def dilate(a, r):
    return shift_op(shift_op(a, r, np.maximum, 0), r, np.maximum, 1)


def erode(a, r):
    return shift_op(shift_op(a, r, np.minimum, 0), r, np.minimum, 1)


def box(a, r):
    c = a
    for axis in (0, 1):
        c = shift_op(c, r, np.add, axis) / (2 * r + 1)
    return c


layout = json.load(open(prefix + '-layout.json'))
bake = load(prefix + '-bake.png')[:, :, :3]
pid = np.round(load(prefix + '-parts.png')[:, :, 0] * 255).astype(int)
S = bake.shape[0]
cover = pid > 0

mx, mn = bake.max(2), bake.min(2)
sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
grey = cover & (sat < 0.32) & (mx > 0.42) & (mx < 0.97)
dark = cover & (mx < 0.25)

# Dominant fabric hue -> off-hue specks.
r_, g_, b_ = bake[:, :, 0], bake[:, :, 1], bake[:, :, 2]
dl = np.maximum(mx - mn, 1e-6)
hue = np.select([mx == r_, mx == g_], [((g_ - b_) / dl) % 6, (b_ - r_) / dl + 2], (r_ - g_) / dl + 4) / 6
cand = cover & (sat > 0.45) & (mx > 0.25)
hist, edges = np.histogram(hue[cand], bins=72, range=(0, 1))
h0 = (edges[hist.argmax()] + edges[hist.argmax() + 1]) / 2
hd = np.abs(hue - h0)
hd = np.minimum(hd, 1 - hd)
fabric_hue = (hd < 0.07) & (sat > 0.3) & (mx > 0.2)

PX = 1.0 / (layout['scale'] * S)  # metres per texel


def runs_of(a):
    a = np.r_[False, a, False].astype(np.int8)
    d = np.diff(a)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def fill_gaps(on, max_gap):
    out = on.copy()
    rs = runs_of(on)
    for (s0, e0), (s1, e1) in zip(rs, rs[1:]):
        if s1 - e0 <= max_gap:
            out[e0:s1] = True
    return out


def drop_short(on, min_len):
    out = on.copy()
    for s0, e0 in runs_of(on):
        if e0 - s0 < min_len:
            out[s0:e0] = False
    return out


def local_fit(xs, cs, X, bandwidth, iters=4):
    """Robust local-linear smoother of band centres cs(xs), evaluated at X.

    Follows bands that are not straight (the chest band rises towards the
    zip on the front panels) without the end swings of a global polynomial;
    beyond the measured range the end value is held."""
    w_rob = np.ones_like(cs)
    for _ in range(iters):
        fit_x = np.empty_like(xs)
        for k, x0 in enumerate(xs):
            w = np.exp(-0.5 * ((xs - x0) / bandwidth) ** 2) * w_rob
            A = np.c_[np.ones_like(xs), xs - x0]
            coef = np.linalg.lstsq(A * w[:, None] ** 0.5, cs * w ** 0.5, rcond=None)[0]
            fit_x[k] = coef[0]
        res = np.abs(fit_x - cs)
        w_rob = 1 / (1 + (res / 3.0) ** 2)
    return np.interp(np.clip(X, xs.min(), xs.max()), xs, fit_x), res


# Bands are measured in the clean layout (v is height) per 24 px column
# block and drawn as strips of constant width around a smooth centre curve.
def draw_bands(pm, pg, name):
    """Bands of one part as anti-aliased strips (rows = height in the part)."""
    out = np.zeros(pm.shape, np.float32)
    nrow, ncol = pm.shape
    cnt = pm.sum(1)
    prof = np.where(cnt > 20, pg.sum(1) / np.maximum(cnt, 1), 0)
    prof = np.convolve(prof, np.ones(5) / 5, mode='same')
    # Bands: runs of the row profile above half its peak.
    on = prof > max(0.35, 0.5 * prof.max())
    runs = [(a, b) for a, b in runs_of(on) if b - a >= 12]  # at least ~12 mm
    for (a, b) in runs:
        centre0, width0 = 0.5 * (a + b), float(b - a)
        win = int(width0 * 1.6)  # bands may drift ~1.5 widths along the part
        xs, cs, ws = [], [], []
        for x0 in range(0, ncol, BLOCK // 2):
            blk_m = pm[:, x0:x0 + BLOCK]
            blk_g = pg[:, x0:x0 + BLOCK]
            lo, hi = int(max(centre0 - win, 0)), int(min(centre0 + win, nrow))
            cov = blk_m[lo:hi].sum(1)
            fr = np.where(cov > BLOCK // 3, blk_g[lo:hi].sum(1) / np.maximum(cov, 1), 0)
            onb = fr > 0.5
            # Longest run of tape rows in the window = the band in this block;
            # gaps up to GAP rows (the tape's own pattern lines) are bridged.
            best, best_end, start_, last = 0, 0, None, -10 ** 9
            for k, val in enumerate(np.r_[onb, np.zeros(GAP + 1, bool)]):
                if val:
                    if start_ is None or k - last > GAP + 1:
                        start_ = k
                    last = k
                    if last - start_ + 1 > best:
                        best, best_end = last - start_ + 1, last + 1
            if best < 0.7 * width0 or best > 1.5 * width0:
                continue
            y0, y1 = lo + best_end - best, lo + best_end
            xs.append(x0 + BLOCK / 2)
            cs.append(0.5 * (y0 + y1 - 1))
            ws.append(best)
        if len(xs) < 4:
            continue
        xs, cs, ws = map(np.asarray, (xs, cs, ws))
        width = float(np.median(ws))
        X = np.arange(ncol)
        cfit, res = local_fit(xs.astype(float), cs.astype(float), X, bandwidth=3 * BLOCK)
        yy = np.arange(nrow)[:, None]
        d = np.abs(yy - cfit[None, :]) - width / 2
        strip = 1 - smooth(-0.75, 0.75, d)
        # Where along the part does the band exist? Per column, the share of
        # photo tape inside the strip. Bands stop at seams (raglan sleeve seam,
        # armholes); faces the part split assigned wrongly get no band.
        inside = (d < 0) & pm
        n_in = inside.sum(0).astype(np.float32)
        n_tape = (inside & pg).sum(0).astype(np.float32)
        k = np.ones(9) / 9
        frac = np.convolve(n_tape, k, 'same') / np.maximum(np.convolve(n_in, k, 'same'), 1)
        known = np.convolve(n_in, k, 'same') > 0.3 * width
        col_on = known & (frac > SUPPORT)
        # unknown columns (no surface) and short gaps inherit from both sides
        col_on = fill_gaps(col_on | ~known, GAP_COLS) & fill_gaps(col_on, GAP_COLS)
        col_on = drop_short(col_on, MIN_RUN)
        soft = np.convolve(col_on.astype(np.float32), np.ones(3) / 3, 'same')
        out = np.maximum(out, strip * soft[None, :])
        report.append(f"{name}: band at {centre0 * PX * 1000:.0f} mm, width {width * PX * 1000:.0f} mm, "
                      f"drift {np.ptp(cfit) * PX * 1000:.0f} mm, fit rms {np.sqrt(np.mean(res ** 2)) * PX * 1000:.1f} mm "
                      f"({len(xs)} samples)")
    return out


# Bands are measured in the clean layout (v is height) per 24 px column
# block and drawn as strips of constant width around a smooth centre curve.
# The hood's band runs over the crown from front to back: vertical in the
# layout, so the hood is measured transposed.
tape = np.zeros((S, S), np.float32)
report = []
for part in layout['parts']:
    m = pid == part['id']
    rows = np.where(m.any(1))[0]
    cols = np.where(m.any(0))[0]
    if not len(rows):
        continue
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    pm, pg = m[r0:r1, c0:c1], grey[r0:r1, c0:c1]
    if part['name'] == 'hood':
        if not HOOD_TAPE:
            continue
        strip = draw_bands(pm.T, pg.T, 'hood (vertical)').T
    else:
        strip = draw_bands(pm, pg, part['name'])
    sub = tape[r0:r1, c0:c1]
    tape[r0:r1, c0:c1] = np.where(pm, np.maximum(sub, strip), sub)


# ---------------------------------------------------------------------------
# Zone map. Every texel belongs to one zone of the garment design:
#   primary   = main fabric (customer colour 1),
#   tape      = reflective bands (the fitted strips above, fixed silver),
#   secondary = contrast panels: the navy/black yokes, inner-leg and crotch
#               inserts, knee areas (customer colour 2),
#   keep      = small white prints and labels: the photo stays.
# Zones are written as RGB = (primary, tape, secondary); keep = 1 - R - G - B.

def label(m):
    """4-connected component labels (min-index propagation + pointer jumping)."""
    H, W = m.shape
    big = H * W
    lab = np.where(m, np.arange(big).reshape(H, W), big).astype(np.int64)
    while True:
        n = lab.copy()
        for ax in (0, 1):
            for sh in (1, -1):
                n = np.minimum(n, np.where(m, np.roll(lab, sh, ax), big))
        n = np.where(m, n, big)
        flat = n.ravel()
        idx = flat < big
        flat[idx] = np.minimum(flat[idx], flat[flat[idx]])
        n = flat.reshape(H, W)
        if (n == lab).all():
            return lab
        lab = n


def area_filter(m, amin, amax=None):
    lab = label(m)
    u, c = np.unique(lab[m], return_counts=True)
    sel = c >= amin if amax is None else (c >= amin) & (c <= amax)
    return np.isin(lab, u[sel]) & m


def masked_blur(v, w, r, passes=2):
    a, b = v * w, w.astype(np.float32)
    for _ in range(passes):
        a, b = box(a, r), box(b, r)
    return a / np.maximum(b, 1e-4), b


# Free tapes: short reflective pieces the band fit does not see (the angled
# tapes over the shoulders, band ends). Solid mid-grey pieces away from the
# fitted bands; the white print letters are brighter and fail the test.
piping = np.zeros((S, S), bool)  # grey seam lines inside navy panels (set by free_tapes)


def free_tapes(tape):
    g = grey & (dilate((tape > 0.5).astype(np.float32), 6) < 0.5)
    # close first: the tape's own pattern lines (fabric-coloured) split it up
    g = (erode(dilate(g.astype(np.float32), 3), 3) > 0.5) & cover
    g = dilate(erode(g.astype(np.float32), 2), 2) > 0.5
    lab = label(g)
    out = np.zeros_like(g)
    small = np.zeros_like(g)
    for i, n in zip(*np.unique(lab[g], return_counts=True)):
        if n < FREE_TAPE_MIN_FRAG:
            continue
        if n < FREE_TAPE_MIN:
            # too small alone; kept below if it continues an accepted piece
            if mx[lab == i].mean() <= FREE_TAPE_MAX_MX:
                small |= lab == i
            continue
        ys, xs = np.where(lab == i)
        P = np.c_[xs, ys].astype(np.float64); mu = P.mean(0)
        w, V = np.linalg.eigh(np.cov((P - mu).T))
        t, sv = (P - mu) @ V[:, 1], (P - mu) @ V[:, 0]
        L, Wd = np.ptp(t) + 1, np.ptp(sv) + 1
        solid = n / (L * Wd)
        # tape pieces are solid mid-grey; print letters are brighter and gappy.
        # Curved tapes (shoulder arcs) fill their PCA box poorly, so a band also
        # passes when a thick core survives a 3 px erosion (letter strokes don't).
        if mx[ys, xs].mean() > FREE_TAPE_MAX_MX:
            continue
        # piping / seam lines inside a navy panel: the ring around them is dark
        y0, y1, x0, x1 = max(ys.min() - 6, 0), ys.max() + 7, max(xs.min() - 6, 0), xs.max() + 7
        sub = (lab[y0:y1, x0:x1] == i).astype(np.float32)
        ring = (dilate(sub, 4) > 0.5) & (sub < 0.5) & cover[y0:y1, x0:x1]
        mxs = mx[y0:y1, x0:x1]
        dk = (mxs < 0.35) & ((b_[y0:y1, x0:x1] > np.maximum(r_, g_)[y0:y1, x0:x1] + 0.02) | (mxs < 0.12))
        if ring.any() and dk[ring].mean() > FREE_TAPE_RING_DARK:
            piping[lab == i] = True   # part of the navy panel, not tape
            continue
        if solid < 0.55:
            y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
            sub = np.pad((lab[y0:y1, x0:x1] == i).astype(np.float32), 4)
            core = (erode(sub, 3) > 0.5).sum() / n
            if solid < FREE_TAPE_MIN_SOLID or core < FREE_TAPE_CORE:
                continue
        out |= lab == i
    # fragments of a tape split by its pattern (shoulder arcs): small pieces
    # next to an accepted free piece belong to it
    if small.any() and out.any():
        near = dilate(out.astype(np.float32), FREE_TAPE_FRAG_GAP) > 0.5
        sl = label(small)
        for j in np.unique(sl[small & near]):
            out |= sl == j
    out = erode(dilate(out.astype(np.float32), 4), 4) > 0.5
    # pieces of one tape split by a thin, broken stretch of grey: join them
    # where the photo is grey-ish
    greyish = dilate(grey.astype(np.float32), 2) > 0.5
    joined = (erode(dilate(out.astype(np.float32), FREE_TAPE_FRAG_GAP), FREE_TAPE_FRAG_GAP) > 0.5) & greyish & cover
    out = out | joined
    out = (box(box(out.astype(np.float32), 3), 3) > 0.5) & cover
    report.append(f'free tapes: {int(out.sum())} px')
    return out


def _line_fit(x, y):
    """Robust line y = a x + b: least squares, then again on the points
    within FREE_TAPE_LINE_TOL of the first fit. Returns (a, b, inlier share)."""
    a, b = np.polyfit(x, y, 1)
    for _ in range(2):
        inl = np.abs(y - (a * x + b)) <= FREE_TAPE_LINE_TOL
        if inl.sum() < 3:
            break
        a, b = np.polyfit(x[inl], y[inl], 1)
    inl = np.abs(y - (a * x + b)) <= FREE_TAPE_LINE_TOL
    return a, b, float(inl.mean())


def straight_free_tapes(ft):
    """A free tape that is a straight band in the layout (most of its long
    edges lie on a line) gets both long edges put on those lines: the scan's
    smears past the edge (washed-out grey blobs, e.g. at the end of the chest
    tape) are trimmed and dents filled. Curved pieces fail the test and stay."""
    out = ft.copy()
    lab = label(ft)
    n = 0
    for i in np.unique(lab[ft]):
        piece = lab == i
        ys, xs = np.where(piece)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        sub = piece[y0:y1, x0:x1]
        tr = sub.shape[0] > sub.shape[1]
        if tr:
            sub = sub.T
        if sub.shape[1] < FREE_TAPE_LINE_MIN:
            continue
        cols = np.where(sub.any(0))[0]
        top = np.array([np.argmax(sub[:, c]) for c in cols], float)
        bot = np.array([sub.shape[0] - 1 - np.argmax(sub[::-1, c]) for c in cols], float)
        at, bt, st = _line_fit(cols.astype(float), top)
        ab, bb, sb = _line_fit(cols.astype(float), bot)
        width = np.median(bot - top)
        if min(st, sb) < FREE_TAPE_LINE_SHARE or width < 4:
            continue
        rr = np.arange(sub.shape[0])[:, None]
        cc = np.arange(sub.shape[1])[None, :]
        band = (rr >= at * cc + bt - 0.5) & (rr <= ab * cc + bb + 0.5)
        span = np.zeros(sub.shape[1], bool); span[cols.min():cols.max() + 1] = True
        new = band & span[None, :]
        if tr:
            new = new.T
        reg = out[y0:y1, x0:x1]
        removed = (reg & piece[y0:y1, x0:x1]) & ~new
        reg[removed] = False
        reg |= new & cover[y0:y1, x0:x1]
        n += 1
    report.append(f'free tapes straightened: {n}')
    return out


def drop_side_bulges(ft, bands):
    """Fitted bands have a constant width. A free piece glued to a band along
    its long side (not continuing it past its end) is a smear in the photo
    (a washed-out patch next to the chest tape): it is dropped."""
    out = ft.copy()
    bandb = bands > 0.5
    lab = label(ft)
    near_band = dilate(bandb.astype(np.float32), FREE_TAPE_BRIDGE + 3) > 0.5  # bridging would glue it on
    n = 0
    for i in np.unique(lab[ft]):
        piece = lab == i
        contact = piece & near_band
        if contact.sum() < FREE_TAPE_SIDE_MIN or piece.sum() > FREE_TAPE_SIDE_MAX:
            continue
        cy, cx = np.where(contact)
        c = np.array([cx.mean(), cy.mean()])
        r = FREE_TAPE_SIDE_R
        y0, y1 = int(max(c[1] - r, 0)), int(min(c[1] + r, S))
        x0, x1 = int(max(c[0] - r, 0)), int(min(c[0] + r, S))
        by, bx = np.where(bandb[y0:y1, x0:x1])
        if len(bx) < 50:
            continue
        P = np.c_[bx + x0, by + y0].astype(np.float64)
        w, V = np.linalg.eigh(np.cov((P - P.mean(0)).T))
        axis = V[:, 1]  # band direction near the contact
        Q = np.c_[cx, cy].astype(np.float64)
        if len(Q) < 3:
            continue
        wq, Vq = np.linalg.eigh(np.cov((Q - Q.mean(0)).T))
        along = abs(float(Vq[:, 1] @ axis))
        span = float(np.ptp((Q - Q.mean(0)) @ axis))
        if along > 0.7 and span >= FREE_TAPE_SIDE_MIN:
            out[piece] = False
            n += 1
    report.append(f'free tape side bulges dropped: {n}')
    return out


if FREE_TAPES:
    ft = free_tapes(tape)
    if FREE_TAPE_SIDE:
        ft = drop_side_bulges(ft, tape)
    # a free piece that is the cut-off edge of a band: close the crack between them
    tb0 = (tape > 0.5).astype(np.float32)
    near_b = dilate(tb0, FREE_TAPE_BRIDGE) > 0.5
    near_f = dilate(ft.astype(np.float32), FREE_TAPE_BRIDGE) > 0.5
    closed_ = erode(dilate(np.maximum(tb0, ft.astype(np.float32)), FREE_TAPE_BRIDGE), FREE_TAPE_BRIDGE) > 0.5
    bridge = closed_ & near_b & near_f & (tb0 < 0.5) & ~ft & cover
    report.append(f'free tape bridges: {int(bridge.sum())} px')
    ft = ft | bridge
    # where a band meets a free piece the union has a square step (the band is
    # fitted straight, the photo tape bends): round it off there
    if FREE_TAPE_ROUND:
        un = ((tape > 0.5) | ft).astype(np.float32)
        sm = box(box(un, FREE_TAPE_ROUND), FREE_TAPE_ROUND) > 0.5
        near_ft = dilate(ft.astype(np.float32), 2 * FREE_TAPE_ROUND) > 0.5
        ft = ft | (sm & near_ft & cover)
        ft &= ~(near_ft & ~sm & (tape < 0.5))
    if FREE_TAPE_LINE:
        ft = straight_free_tapes(ft)
    tape = np.maximum(tape, np.clip(box(ft.astype(np.float32), 1), 0, 1)).astype(np.float32)


def _med(a, w):
    pad = np.pad(a, w // 2, mode='edge')
    return np.array([np.median(pad[i:i + w]) for i in range(len(a))])


def _straighten(m, w):
    """Rows of a piece that are one run: smooth its left/right ends along the
    rows (median, then mean), so the edge is a straight or gently curving line
    instead of the scan's wobble or a staircase."""
    out = m.copy()
    rows = np.where(m.any(1))[0]
    if len(rows) < w:
        return out
    lo = np.full(len(rows), -1.0); hi = lo.copy()
    for k, y in enumerate(rows):
        xs = np.where(m[y])[0]
        if len(xs) and xs[-1] - xs[0] + 1 == len(xs):  # a single run
            lo[k], hi[k] = xs[0], xs[-1]
    ok = lo >= 0
    if ok.sum() < w:
        return out
    idx = np.arange(len(rows))
    lo_s = np.convolve(_med(np.interp(idx, idx[ok], lo[ok]), w), np.ones(9) / 9, 'same')
    hi_s = np.convolve(_med(np.interp(idx, idx[ok], hi[ok]), w), np.ones(9) / 9, 'same')
    lo_s[:4], lo_s[-4:] = lo[ok][0] if ok[0] else lo_s[4], lo_s[-5]
    hi_s[:4], hi_s[-4:] = hi[ok][0] if ok[0] else hi_s[4], hi_s[-5]
    xs = np.arange(m.shape[1])
    for k, y in enumerate(rows):
        if ok[k]:
            out[y] = (xs >= np.round(lo_s[k])) & (xs <= np.round(hi_s[k]))
    return out


def regularise_panels(m, w=PANEL_STRAIGHT):
    out = np.zeros_like(m)
    lab = label(m)
    for i in np.unique(lab[m]):
        piece = lab == i
        ys, xs = np.where(piece)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        sub = piece[y0:y1, x0:x1]
        sub = _straighten(sub, w)            # left/right edges
        sub = _straighten(sub.T, w).T        # top/bottom edges
        out[y0:y1, x0:x1] |= sub
    return out


tapeb = tape > 0.5
# Secondary: large dark panels that are navy or black (not shadowed yellow).
navyish = (b_ > np.maximum(r_, g_) + 0.04) | (mx < 0.12)
darkp = cover & (mx < 0.30) & navyish & ~tapeb
# Panels continue past the part edges (the seam): extend the dark texels
# into the empty border first, so the opening does not eat the panel along
# the seam (yellow slivers on the inner leg).
coverx = dilate(cover.astype(np.float32), SEC_EDGE) > 0.5
darkx = darkp | (coverx & ~cover & (dilate(darkp.astype(np.float32), SEC_EDGE) > 0.5))
sec = dilate(erode(darkx.astype(np.float32), SEC_OPEN), SEC_OPEN) > 0.5   # no crease lines
sec = area_filter(sec, SEC_MIN_AREA)                                      # no dark islands
sec = erode(dilate(sec.astype(np.float32), SEC_CLOSE), SEC_CLOSE) > 0.5   # close notches
sec = (sec | (cover & ~area_filter(cover & ~sec, SEC_HOLE))) & coverx     # fill holes
sec |= (dilate(piping.astype(np.float32), 2) > 0.5) & coverx & ~(tape > 0.5)  # piping belongs to its panel
# A piping line splits a panel in two (the opening above cuts along it):
# a gap between navy pieces is navy unless the photo is hi-vis fabric there.
if SEC_GAP:
    yel_ = cover & (r_ > 0.50) & (g_ > 0.50) & (b_ < 0.45)
    yel_ = dilate(erode(yel_.astype(np.float32), 3), 3) > 0.5   # thin yellow piping is not fabric
    closed_ = erode(dilate(sec.astype(np.float32), SEC_GAP), SEC_GAP) > 0.5
    gap_ = closed_ & ~sec & ~yel_ & (mx < 0.35) & cover & ~(tape > 0.5)
    report.append(f'panel gaps closed: {int(gap_.sum())} px')
    sec |= gap_
# Clean outline: garment panels are cut pieces with straight edges, and in
# the layout u/v follow the body's width and height. A close + open with a
# square element straightens the scan's wobbly panel edges into
# straight runs and square corners.
secf = sec.astype(np.float32)
secf = erode(dilate(secf, SEC_RECT), SEC_RECT)
secf = dilate(erode(secf, SEC_RECT), SEC_RECT)
sec = (secf > 0.5) & coverx
sec_pre = sec.copy()
sec = regularise_panels(sec) & coverx
# Straightening works on row/column edges and cuts notches into non-convex
# panels (J/L shapes): thick parts of the panel it removed come back; thin
# edge wobbles stay straightened.
thick = dilate(erode(sec_pre.astype(np.float32), PANEL_KEEP_THICK), PANEL_KEEP_THICK) > 0.5
restored = sec_pre & ~sec & thick
report.append(f'panel straightening: {int(restored.sum())} px of thick panel restored')
sec |= restored
# Panels cut by the unwrap seam: one panel at the back of the leg is two
# pieces in the layout, one at each side edge of the leg's chart. Faces along
# the seam alternate between the two sides, so if the pieces end at different
# heights the edge turns into a saw. Give both pieces a common bottom and top.
def align_seam_panels(sec):
    out = sec.copy()
    for part in layout['parts']:
        if not part['name'].startswith('leg'):
            continue
        m = pid == part['id']
        cols = np.where(m.any(0))[0]
        cx0, cx1 = cols.min(), cols.max()
        lab = label(sec & m)
        side = {0: [], 1: []}
        for i in np.unique(lab[sec & m]):
            pc = lab == i
            xs = np.where(pc.any(0))[0]
            if xs.min() <= cx0 + SEAM_BAND:
                side[0].append(pc)
            elif xs.max() >= cx1 - SEAM_BAND:
                side[1].append(pc)
        if not side[0] or not side[1]:
            continue
        L = np.logical_or.reduce(side[0]); R = np.logical_or.reduce(side[1])
        if True:
            lr, rr = np.where(L.any(1))[0], np.where(R.any(1))[0]
            lo, hi = int(round((lr.min() + rr.min()) / 2)), int(round((lr.max() + rr.max()) / 2))
            for P in (L, R):
                rows = np.where(P.any(1))[0]
                # extend: copy the end row outward; trim: clear past the common end
                if rows.min() > lo:
                    out[lo:rows.min(), :] |= P[rows.min()][None, :] & m[lo:rows.min(), :]
                else:
                    out[:lo, :] &= ~P[:lo, :]
                if rows.max() < hi:
                    out[rows.max() + 1:hi + 1, :] |= P[rows.max()][None, :] & m[rows.max() + 1:hi + 1, :]
                else:
                    out[hi + 1:, :] &= ~P[hi + 1:, :]
        report.append(f"seam panels {part['name']}: rows {lr.min()}-{lr.max()} / {rr.min()}-{rr.max()} -> {lo}-{hi}")
    return out


sec = align_seam_panels(sec)
# Trouser waistband: a navy band along the top of each leg chart, too narrow
# for the panel clean-up above. Rows near the top where most texels are dark
# navy become waistband across the whole row: a straight, even band.
def waistband(sec):
    out = sec.copy()
    for part in layout['parts']:
        if not part['name'].startswith('leg'):
            continue
        m = pid == part['id']
        n_row = m.sum(1)
        full = np.where(n_row > 0.5 * n_row.max())[0]
        top = full.max()                               # first full-width row under the waist
        y0, y1 = top - WAISTBAND_H + 1, top + 1
        band = m[y0:y1]
        dk = (darkp[y0:y1] & band).sum(0) / np.maximum(band.sum(0), 1)
        col = dk > WAISTBAND_FRAC
        # straight runs along the band: close small gaps, drop short bits
        col = erode(dilate(col[None].astype(np.float32), WAISTBAND_RUN), WAISTBAND_RUN)[0] > 0.5
        col = dilate(erode(col[None].astype(np.float32), WAISTBAND_RUN), WAISTBAND_RUN)[0] > 0.5
        rows = slice(y0, min(y1 + SEC_EDGE, S))
        out[rows] |= col[None, :] & coverx[rows] & (dilate(m.astype(np.float32), SEC_EDGE)[rows] > 0.5)
        report.append(f"waistband {part['name']}: rows {y0}-{y1 - 1}, navy over {int(col[m.any(0)].sum())}/{int(m.any(0).sum())} columns")
    return out


if WAISTBAND:
    sec = waistband(sec)
# Inner-leg strip: the BEAQON has a navy strip along the inseam from the
# crotch down to the first reflective band. The leg charts are cut along the
# inseam, so it lies along both chart edges. The scan gives it ragged and too
# narrow (the crotch is in shadow): it is redrawn at an even width per edge,
# measured from the scan and shared by the mirrored edges of both legs.
if INSEAM:
    legs = [pt for pt in layout['parts'] if pt['name'].startswith('leg')]
    spans, widths = {}, {}
    for pt in legs:
        m = pid == pt['id']
        n_row = m.sum(1)
        med = np.median(n_row[n_row > 0])
        crotch = np.where(n_row >= INSEAM_FULL * med)[0].max()
        trow = np.where((tapeb & m).sum(1) > 0.5 * np.maximum(n_row, 1))[0]
        trow = trow[trow < crotch]
        top_tape = trow.max() if len(trow) else np.where(n_row > 0)[0].min()
        ys = np.arange(top_tape + 1, crotch + 1)
        wl, wr = [], []
        for y in ys:
            cs = np.where(m[y])[0]
            l, r = cs.min(), cs.max()
            a_ = np.argmin(np.r_[sec[y, l:r + 1], False]); b_ = np.argmin(np.r_[sec[y, l:r + 1][::-1], False])
            if 0 < a_ < INSEAM_CAP: wl.append(a_)
            if 0 < b_ < INSEAM_CAP: wr.append(b_)
        spans[pt['name']] = (ys, m)
        widths[pt['name']] = (np.percentile(wl, INSEAM_Q) if wl else 0, np.percentile(wr, INSEAM_Q) if wr else 0)
    # mirrored edges: leg_L left <-> leg_R right, leg_L right <-> leg_R left
    if 'leg_L' in widths and 'leg_R' in widths:
        a_w = max(widths['leg_L'][0], widths['leg_R'][1]); b_w = max(widths['leg_L'][1], widths['leg_R'][0])
        widths = {'leg_L': (a_w, b_w), 'leg_R': (b_w, a_w)}
    knees = {}
    for name, (ys, m) in spans.items():
        wl, wr = (int(round(w)) for w in widths[name])
        # The chart outline is ragged (scan triangles); the strip's inner edge
        # follows a smoothed outline so it runs straight.
        L = np.array([np.where(m[y])[0].min() for y in ys]); R = np.array([np.where(m[y])[0].max() for y in ys])
        k = np.ones(2 * INSEAM_SMOOTH + 1) / (2 * INSEAM_SMOOTH + 1)
        Ls = np.convolve(np.pad(L, INSEAM_SMOOTH, mode='edge'), k, 'valid'); Rs = np.convolve(np.pad(R, INSEAM_SMOOTH, mode='edge'), k, 'valid')
        strip = np.zeros_like(sec); band = np.zeros_like(sec)
        for i, y in enumerate(ys):
            li, ri = int(round(Ls[i])), int(round(Rs[i]))
            if wl:
                strip[y, max(min(L[i], li) - SEC_EDGE, 0):li + wl] = True
                band[y, li + wl:li + wl + INSEAM_CLEAN] = True
            if wr:
                strip[y, ri - wr + 1:min(max(R[i], ri) + SEC_EDGE + 1, S)] = True
                band[y, max(ri - wr + 1 - INSEAM_CLEAN, 0):ri - wr + 1] = True
        strip &= coverx & ~tapeb
        # Knee panel (BEAQON back): the scan's navy blob between the strip and
        # the first tape, measured here before the band clean-up removes its
        # inner end; redrawn below as a clean panel.
        if KNEE:
            inner = np.zeros_like(sec)
            for i, y in enumerate(ys):
                inner[y, int(Ls[i]) + wl + INSEAM_CLEAN:int(Rs[i]) - wr - INSEAM_CLEAN + 1] = True
            cand = sec & m & inner
            lab = label(cand)
            ids, cnt = np.unique(lab[cand], return_counts=True)
            if len(ids):
                blob = lab == ids[np.argmax(cnt)]
                yy, xx = np.where(blob)
                cl, cr = np.percentile(xx, KNEE_Q), np.percentile(xx, 100 - KNEE_Q)
                tops = [yy[xx == x].max() for x in range(int(cl), int(cr) + 1) if (xx == x).any()]
                top = int(np.median(tops))
                mid = len(ys) // 2
                left_side = (cl + cr) / 2 - Ls[mid] < Rs[mid] - (cl + cr) / 2   # nearer the left (inseam) edge
                reach = (cr - Ls[mid]) if left_side else (Rs[mid] - cl)        # inseam edge to the panel's outer side
                knees[name] = dict(left=left_side, reach=reach, height=top - ys.min(), area=int(blob.sum()), blob=blob, Ls=Ls, Rs=Rs)
        sec &= ~(band & m)
        sec |= strip
        report.append(f"inseam {name}: rows {ys.min()}-{ys.max()}, width {wl}/{wr} px")
    if KNEE and len(knees) == 2:
        reach = int(round(np.mean([v['reach'] for v in knees.values()])))
        height = int(round(np.mean([v['height'] for v in knees.values()])))
        for name, kv in knees.items():
            ys, m = spans[name]
            y0 = ys.min()
            panel = np.zeros_like(sec)
            for y in range(y0, min(y0 + height, ys.max()) + 1):
                cs = np.where(m[y])[0]
                if not len(cs): continue
                l, r = cs.min(), cs.max()
                ls_, rs_ = int(round(kv['Ls'][y - y0])), int(round(kv['Rs'][y - y0]))   # smoothed outline: a straight outer side
                if kv['left']: panel[y, max(min(l, ls_) - SEC_EDGE, 0):ls_ + reach + 1] = True
                else: panel[y, rs_ - reach:min(max(r, rs_) + SEC_EDGE + 1, S)] = True
            # the old blob goes, the panel replaces it
            sec &= ~(dilate(kv['blob'].astype(np.float32), KNEE_CLEAN) > 0.5) | panel
            panel &= coverx & ~tapeb
            sec |= panel
            report.append(f"knee {name}: rows {y0}-{y0 + height}, reach {reach} px from the {'left' if kv['left'] else 'right'} edge (scan blob {kv['area']} px)")
# Thin navy piping (zip edges, armhole seams): strictly navy hue, a lighter
# opening; black crease lines are not navy and stay out.
piping = cover & (mx < 0.30) & (b_ > np.maximum(r_, g_) + 0.06) & ~tapeb
piping = dilate(erode(piping.astype(np.float32), 1), 1) > 0.5
piping = area_filter(piping, PIPING_MIN_AREA) & PIPING
sec = (sec | piping) & ~tapeb
# Trouser waist: dark texels there are the jacket hem's shadow, not a panel.
for part in layout['parts']:
    if part['name'].startswith('leg'):
        m = pid == part['id']
        top = np.where(m.any(1))[0].max()
        sec[m & (np.arange(S)[:, None] > top - WAIST_MM / (PX * 1000))] = False

def fit_bands(mask, step=4):
    """Replace each painted piece by a clean band of constant width: centre
    line (quadratic along the piece's main axis) and median width."""
    out = np.zeros_like(mask)
    lab = label(mask)
    ids, cnt = np.unique(lab[mask], return_counts=True)
    for i, n in zip(ids, cnt):
        if n < 200:
            continue
        ys, xs = np.where(lab == i)
        P = np.c_[xs, ys].astype(np.float64)
        mu = P.mean(0)
        w, V = np.linalg.eigh(np.cov((P - mu).T))
        a, b = V[:, 1], V[:, 0]             # main and minor axis
        t, sv = (P - mu) @ a, (P - mu) @ b
        bins = np.arange(t.min(), t.max() + step, step)
        tc, cc, ww = [], [], []
        for b0 in bins:
            m = (t >= b0) & (t < b0 + step)
            if m.sum() < 3:
                continue
            lo, hi = np.percentile(sv[m], [5, 95])
            tc.append(b0 + step / 2); cc.append((lo + hi) / 2); ww.append(hi - lo)
        if len(tc) < 4:
            continue
        coef = np.polyfit(tc, cc, 2)
        width = float(np.median(ww))
        x0, x1 = max(xs.min() - 20, 0), min(xs.max() + 21, S)
        y0, y1 = max(ys.min() - 20, 0), min(ys.max() + 21, S)
        gy, gx = np.mgrid[y0:y1, x0:x1]
        Q = np.c_[gx.ravel(), gy.ravel()] - mu
        tq, sq = Q @ a, Q @ b
        inside = (tq >= t.min()) & (tq <= t.max()) & (np.abs(sq - np.polyval(coef, tq)) <= width / 2)
        out[y0:y1, x0:x1] |= inside.reshape(gy.shape)
    return out


# Hand paint (<prefix>-paint.json): uv1 samples (glTF orientation, v down)
# projected from screen polygons in the viewer, one disc per sample, closed into solid areas.
# Painted zones win over the detection; keep_white keeps white print texels
# (labels) inside a painted area.
paint_keep = np.zeros((S, S), bool)
try:
    paint = json.load(open(prefix + '-paint.json'))
except FileNotFoundError:
    paint = {'strokes': []}
try:  # outlines of face-painted regions, written by unwrap_scan_garments.py
    paint['strokes'] += json.load(open(prefix + '-outline.json'))['strokes']
except FileNotFoundError:
    pass
rad = int(paint.get('radius_px', 6))
yy_, xx_ = np.mgrid[-rad:rad + 1, -rad:rad + 1]
disc = (xx_ ** 2 + yy_ ** 2) <= rad * rad
for st in paint['strokes']:
    pm_ = np.zeros((S, S), bool)
    # Drop isolated samples: a ray that hit a thin seam face gets that face's
    # uv1, which can lie far from the painted area (a stray spot elsewhere).
    uv_ = np.asarray(st['uv'], np.float64).reshape(-1, 2)
    cell = np.floor(np.c_[uv_[:, 0], 1 - uv_[:, 1]] * S / PAINT_CELL).astype(int)
    key = (cell[:, 0] * 100000 + cell[:, 1]).tolist()
    lut = {}
    for k in key:
        lut[k] = lut.get(k, 0) + 1
    near = np.array([sum(lut.get(k + dx * 100000 + dy, 0) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
                     for k in key])
    keep_s = near >= PAINT_MIN_NEAR
    for u, v in uv_[keep_s]:
        x, y = int(u * S), int((1 - v) * S)  # glTF uv (v down) -> rows (v up)
        if rad <= x < S - rad and rad <= y < S - rad:
            pm_[y - rad:y + rad + 1, x - rad:x + rad + 1] |= disc
    pm_ = (erode(dilate(pm_.astype(np.float32), 2), 2) > 0.5) & cover
    if st.get('shape') == 'band':
        pm_ = fit_bands(pm_) & coverx
    if st['zone'] == 'secondary':
        if st.get('shape') == 'band' and PAINT_GROW:
            # the band is fitted from screen samples; the real strip is the dark
            # texels around it (the hand polygon rarely covers all of it)
            # dark = not hi-vis fabric (its blurred edge is mid-grey, not navy)
            dk_ = cover & ((r_ + g_) * 0.5 < 0.45) & ~tapeb
            grow = (dilate(pm_.astype(np.float32), PAINT_GROW) > 0.5) & dk_
            grow = dilate(erode(grow.astype(np.float32), 1), 1) > 0.5
            pm_ = pm_ | grow
            pm_ = (erode(dilate(pm_.astype(np.float32), 3), 3) > 0.5) & coverx
        # inside a painted strip, grey texels (print letters) are not tape
        tape = np.where(pm_, 0.0, tape).astype(np.float32); tapeb = tape > 0.5
        sec |= pm_
    elif st['zone'] == 'primary':
        sec &= ~pm_
    if st.get('keep_white'):
        paint_keep |= pm_ & cover & (mx > 0.6) & (sat < 0.25)
    report.append(f"paint {st['zone']}: {st['name']} ({pm_.sum()} px, {int((~keep_s).sum())} stray samples dropped)")
# Panels end at the reflective bands: close the ragged gap between a panel
# and an adjacent band (yoke hem above the chest band, knee panels).
near_sec = dilate(sec.astype(np.float32), TAPE_GAP) > 0.5
near_tape = dilate(tape, TAPE_GAP) > 0.5
closed = erode(dilate((sec | tapeb).astype(np.float32), TAPE_GAP), TAPE_GAP) > 0.5
sec |= closed & near_sec & near_tape & ~tapeb & cover
# Tape pattern: the bands are segmented, with fabric-coloured gaps between
# the reflective blocks. Those gap texels take the customer colour (R)
# instead of a flat grey band.
if TAPE_PATTERN:
    gap = tapeb & fabric_hue & (mx > 0.30)
    gap = dilate(erode(gap.astype(np.float32), 1), 1) > 0.5
    gap = area_filter(gap, 12)
    tape = np.where(gap, 0.0, tape).astype(np.float32)
    report.append(f'tape pattern: {int(gap.sum())} px of fabric gaps inside bands')
# Keep: small near-white prints and labels away from the bands.
white = cover & (mx > 0.80) & (sat < 0.18) & (dilate(tape, 4) < 0.5)
keep = area_filter(white, KEEP_MIN_AREA, KEEP_MAX_AREA) if KEEP_PRINTS else np.zeros_like(white)
keep = ((dilate(keep.astype(np.float32), 1) > 0.5) & ~sec & ~tapeb) | paint_keep

# Jacket charts: no secondary (collar lining, chest yoke and the SYMC
# shoulder strip take the primary colour). The bleed ring around them too.
if NO_SECONDARY_PARTS:
    jm = np.isin(pid, [pt['id'] for pt in layout['parts'] if pt['name'] in NO_SECONDARY_PARTS])
    jm = dilate(jm.astype(np.float32), SEC_EDGE + 2) > 0.5
    report.append(f'no secondary on the jacket: {int((sec & jm).sum())} px -> primary')
    sec &= ~jm
# Pockets: a small closed navy island on a leg (the dark opening of a thigh
# pocket in the scan) is not a contrast panel. Islands at the waist stay.
if POCKET_MAX_AREA:
    lab_ = label(sec)
    for part in layout['parts']:
        if not part['name'].startswith('leg'):
            continue
        m = pid == part['id']
        n_row = m.sum(1)
        top = np.where(n_row > 0.5 * n_row.max())[0].max()
        waist_row = top - WAISTBAND_H - POCKET_WAIST_GAP
        ids, cnt = np.unique(lab_[sec & m], return_counts=True)
        for i, n in zip(ids, cnt):
            isl = lab_ == i
            if (isl.sum() < POCKET_MAX_AREA and np.where(isl.any(1))[0].max() < waist_row
                    and not (isl & ~(dilate(m.astype(np.float32), SEC_EDGE + 2) > 0.5)).any()):
                sec &= ~isl
                report.append(f"pocket on {part['name']}: {int(isl.sum())} px -> primary")
# Anti-aliased zone weights (1.5 px edges), tape stays as drawn.
Bw = np.clip(box(box(sec.astype(np.float32), 1), 1), 0, 1) * (1 - tape)
Bw = Bw * (1 - paint_keep)
Kw = np.clip(box(keep.astype(np.float32), 1), 0, 1) * (1 - tape) * (1 - Bw)
Rw = np.clip(1 - tape - Bw - Kw, 0, 1)
zones = np.stack([Rw, tape, Bw], -1).astype(np.float32)

# ---------------------------------------------------------------------------
# Shading map: the scan's folds, per zone, normalised to the zone's local mean
# so the photo's baked lighting and its colour drop out; three.js lights the
# garment. Crease lines and specks are filled from their neighbours first.
lum = 0.2126 * r_ + 0.7152 * g_ + 0.0722 * b_
zone_id = np.argmax(np.stack([Rw, tape, Bw, Kw], -1), -1)
shade = np.ones((S, S), np.float32)
for z, ((lo, hi), clean) in enumerate([
        (SHADE_PRIMARY, cover & fabric_hue & (mx > 0.30)),
        (SHADE_TAPE, cover & grey),
        (SHADE_SECONDARY, cover & (mx < 0.30) & navyish)]):
    zm = (zone_id == z) & cover
    w = (zm & clean).astype(np.float32)
    filled, _ = masked_blur(lum, w, 3, 2)              # inpaint creases/specks
    l = np.where(w > 0, lum, filled)
    mean, _ = masked_blur(l, zm.astype(np.float32), SHADE_RADIUS, 3)
    sz = np.clip(l / np.maximum(mean, 1e-3), lo, hi)
    if z == 2:  # navy texels are dark and grainy in the scan: smooth more
        sz, _ = masked_blur(sz, zm.astype(np.float32), 2, 2)
    shade = np.where(zm, sz, shade)
sh_b, _ = masked_blur(shade, cover.astype(np.float32), 1, 1)
shade = np.where(zone_id == 1, shade, sh_b)  # tape keeps its fine line pattern sharp
report.append(f'paint keep (white print in painted strokes): {int(paint_keep.sum())} px')
shade = np.where(cover, shade, 1.0)


def bleed(img, cover_, n):
    img = img.copy()
    filled = cover_.astype(np.float32)
    for _ in range(n):
        nb = dilate(filled, 1)
        acc = np.zeros_like(img)
        cnt = np.zeros((S, S), np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                cnt += np.roll(np.roll(filled, dy, 0), dx, 1)
                acc += np.roll(np.roll(img * filled[..., None], dy, 0), dx, 1)
        grow = (nb > 0) & (filled == 0)
        img[grow] = acc[grow] / np.maximum(cnt[grow], 1)[:, None]
        filled = np.maximum(filled, grow.astype(np.float32))
    return img, filled > 0


zones, filled = bleed(zones, cover, BLEED)
# In the bleed ring the secondary panels keep their extended shape.
# Past SEC_EDGE the ring keeps the plain bled colour (else navy chart edges
# end in a primary line once mipmaps average the ring in).
ring = filled & ~cover & coverx
zones[ring, 2] = Bw[ring]
zones[ring, 0] = np.clip(1 - zones[ring, 1] - zones[ring, 2], 0, 1)
# Spots in the free top strip: inside faces (lining spot) get the primary
# colour with flat shading: in the scan many of them are doubled outer layers
# that show through, and a dark spot there reads as a hole. Faces painted
# secondary (face paint) map to the secondary spot.
zones[~filled] = (1, 0, 0)
sx, sy = (np.array(layout.get('sec_uv', (0.97, 0.99))) * S).astype(int)
zones[sy - 6:sy + 7, sx - 6:sx + 7] = (0, 0, 1)
sh3, _ = bleed(np.repeat(shade[..., None], 3, -1), cover, BLEED)
sh3[~filled] = 1.0

save(out, zones)
save(out.replace('.png', '-shade.png'), np.repeat(np.clip(sh3[..., :1] / SHADE_SCALE, 0, 1), 3, -1))
for line in report:
    print('BAND', line)
cv = max(cover.sum(), 1)
print(f'ZONES primary={(zone_id == 0)[cover].sum() / cv * 100:.1f}% tape={tapeb.sum() / cv * 100:.1f}% '
      f'secondary={sec.sum() / cv * 100:.1f}% keep={keep.sum() / cv * 100:.2f}% '
      f'shade p5/p50/p95={np.percentile(shade[cover], [5, 50, 95]).round(3).tolist()}')
