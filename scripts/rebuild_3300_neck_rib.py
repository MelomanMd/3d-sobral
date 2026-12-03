"""Rebuild the neck rib of the SOBRAL 3300 T-shirt.

The original `3300__neck_rib` is a flat single-sided ribbon lying exactly on
the neckline of the body panels. The body shows through it (z-fighting) and
pokes out at the shoulder seams, so the collar looks torn and paper-thin.

This script replaces it with a rounded, folded band that wraps over the cut
edge of the body: an outer face 1.5 mm above the body surface, a rolled crest
over the edge and an inner face (neck tape) that goes down into the opening.
The band surface is the body height sampled with rays and low-passed around
the neck. The shoulder seams are sharp ridges in the body: the body faces
around the neck are subdivided and pressed below the band (fading out over
3 cm), so the band runs straight instead of kinking over them. The neck
topstitch, which only showed as broken pieces along the old ribbon, is
removed; the shoulder topstitch is pressed under the band.

Usage:
  blender --background --python scripts/rebuild_3300_neck_rib.py -- \
      public/models/sobral-3300.glb public/models/sobral-3300-v2.glb
"""
import bpy
import bmesh
import math
import sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, DST = argv[0], argv[1]

RINGS = 192          # samples around the neck
BAND = 0.0115        # radial width of the band on the shoulder (m)
OFFSET = 0.0015      # clearance of the outer face above the body (m)
CREST_R = 0.0024     # radius of the rolled top edge (m)
INNER_DEPTH = 0.014  # how far the inner face (neck tape) goes down into the neck (m)
OUTER_STEPS = 10
CREST_STEPS = 8
INNER_STEPS = 4

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
objs = {o.name: o for o in bpy.data.objects}
rib = objs['3300__neck_rib']
bodies = [objs['3300__front_body_0'], objs['3300__back_body_0']]

# BVH of both body panels in world space (Blender: Z up, -Y = front).
verts, polys = [], []
for ob in bodies:
    base = len(verts)
    verts += [ob.matrix_world @ v.co for v in ob.data.vertices]
    polys += [[base + i for i in p.vertices] for p in ob.data.polygons]
bvh = BVHTree.FromPolygons(verts, polys)

rib_pts = [rib.matrix_world @ v.co for v in rib.data.vertices]
cx = sum(p.x for p in rib_pts) / len(rib_pts)
cy = sum(p.y for p in rib_pts) / len(rib_pts)
z_ref = max(p.z for p in rib_pts)


def body_top(theta, s, z_expect):
    """Height of the body's upper surface at radius s near z_expect, or None."""
    o = Vector((cx + s * math.cos(theta), cy + s * math.sin(theta), z_expect + 0.02))
    hit = bvh.ray_cast(o, Vector((0, 0, -1)), 0.04)
    if hit[0] is None:
        return None
    return hit[0].z


def circ_smooth(vals, width):
    n = len(vals)
    out = []
    for i in range(n):
        acc = wsum = 0.0
        for k in range(-width, width + 1):
            w = math.cos(0.5 * math.pi * k / (width + 1)) ** 2
            acc += vals[(i + k) % n] * w
            wsum += w
        out.append(acc / wsum)
    return out


thetas = [2 * math.pi * i / RINGS for i in range(RINGS)]

# 1. Neckline edge and its height, taken from the old rib (inner edge = highest
#    and closest to the neck axis) and smoothed around the neck.
BINS = 40
bins = [[] for _ in range(BINS)]
for p in rib_pts:
    a = math.atan2(p.y - cy, p.x - cx) % (2 * math.pi)
    bins[int(a / (2 * math.pi) * BINS) % BINS].append(p)
bin_edge, bin_z, bin_slope = [], [], []
for pts in bins:
    rs = [(math.hypot(p.x - cx, p.y - cy), p.z) for p in pts]
    rmin = min(r for r, _ in rs)
    rmax = max(r for r, _ in rs)
    inner = [z for r, z in rs if r < rmin + 0.0015]
    outer = [z for r, z in rs if r > rmax - 0.0015]
    bin_edge.append(rmin)
    bin_z.append(max(inner))
    bin_slope.append((min(outer) - max(inner)) / max(rmax - rmin, 1e-4))
bin_edge = circ_smooth(bin_edge, 3)
bin_z = circ_smooth(bin_z, 3)
bin_slope = circ_smooth(bin_slope, 3)


def interp(arr, th):
    x = th / (2 * math.pi) * BINS - 0.5
    i0 = math.floor(x)
    f = x - i0
    return arr[i0 % BINS] * (1 - f) + arr[(i0 + 1) % BINS] * f


edge = [interp(bin_edge, th) for th in thetas]

# 2. Body height along the band, smoothed around the neck but never below the body.
S_SAMPLES = [i / OUTER_STEPS for i in range(OUTER_STEPS + 1)]
raw = []
for th, e in zip(thetas, edge):
    z0, k = interp(bin_z, th), interp(bin_slope, th)
    row = []
    for f in S_SAMPLES:
        s = e + 0.0004 + f * BAND
        z_exp = z0 + k * (s - e)
        # envelope: highest body point in a small neighbourhood, so fabric
        # wrinkles between samples cannot poke through the band
        best = None
        for dth in (-0.012, 0.0, 0.012):
            for ds in (-0.0008, 0.0, 0.0008):
                z = body_top(th + dth, s + ds, z_exp)
                if z is not None and abs(z - z_exp) <= 0.008:
                    best = z if best is None else max(best, z)
        row.append(z_exp if best is None else best)
    raw.append(row)
# Smooth band surface: low-pass the body height around the neck. The shoulder
# seams are sharp ridges; instead of letting the band climb over them (which
# shows as a kink), the body under the band is pressed down below.
CLEAR = 0.0008  # body stays at least this far below the band surface


def circ_median(vals, width):
    n = len(vals)
    return [sorted(vals[(i + k) % n] for k in range(-width, width + 1))[width]
            for i in range(n)]


h_band = []
for j in range(len(S_SAMPLES)):
    col = [raw[i][j] for i in range(RINGS)]
    # a median removes the narrow seam ridges but keeps the neckline's
    # real rise from the front to the shoulders
    h_band.append(circ_smooth(circ_median(col, 12), 3))
for i in range(RINGS):  # and across the band
    col = [h_band[j][i] for j in range(len(S_SAMPLES))]
    for j in range(1, len(col) - 1):
        h_band[j][i] = (col[j - 1] + 2 * col[j] + col[j + 1]) / 4


def press_amount(excess):
    # only where the body really sticks up; elsewhere leave it alone
    if excess <= 0:
        return 0.0
    return excess + CLEAR * smoothstep(excess / 0.0015)


def smoothstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


D = [[press_amount(raw[i][j] - h_band[j][i]) for j in range(len(S_SAMPLES))]
     for i in range(RINGS)]
for j in range(len(S_SAMPLES)):
    col = [D[i][j] for i in range(RINGS)]
    sm = circ_smooth(col, 3)
    for i in range(RINGS):
        D[i][j] = max(col[i], sm[i])

edge_by_ring = edge
FALL_OUT = 0.03   # the press fades out over 3 cm beyond the band
FALL_IN = 0.006   # and over 6 mm inside the neck opening


def press_at(p):
    """Downward displacement for a body point p (world)."""
    th = math.atan2(p.y - cy, p.x - cx) % (2 * math.pi)
    fi = th / (2 * math.pi) * RINGS
    i0 = int(math.floor(fi)) % RINGS
    i1 = (i0 + 1) % RINGS
    ft = fi - math.floor(fi)
    e = edge_by_ring[i0] * (1 - ft) + edge_by_ring[i1] * ft
    r = math.hypot(p.x - cx, p.y - cy)
    jf = (r - e - 0.0004) / BAND * OUTER_STEPS
    w = 1.0
    if jf < 0:
        w = 1 - smoothstep((e + 0.0004 - r) / FALL_IN)
        jf = 0
    elif jf > OUTER_STEPS:
        w = 1 - smoothstep((r - (e + 0.0004 + BAND)) / FALL_OUT)
        jf = OUTER_STEPS
    if w <= 0:
        return 0.0, None
    j0 = min(int(jf), OUTER_STEPS - 1)
    fj = jf - j0
    d = ((D[i0][j0] * (1 - fj) + D[i0][j0 + 1] * fj) * (1 - ft) +
         (D[i1][j0] * (1 - fj) + D[i1][j0 + 1] * fj) * ft)
    hb = ((h_band[j0][i0] * (1 - fj) + h_band[j0 + 1][i0] * fj) * (1 - ft) +
          (h_band[j0][i1] * (1 - fj) + h_band[j0 + 1][i1] * fj) * ft)
    # only the shoulder area around the band, not the whole panel
    if p.z < hb - 0.03 or p.z > hb + 0.02:
        return 0.0, None
    # the seam ridge runs diagonally between the samples: also press each
    # vertex by its own excess over the band surface
    d = max(d, p.z - (hb - CLEAR))
    return d * w, (r - e) / BAND


def in_press_zone(p):
    th = math.atan2(p.y - cy, p.x - cx) % (2 * math.pi)
    e = interp(bin_edge, th)
    r = math.hypot(p.x - cx, p.y - cy)
    return e - FALL_IN < r < e + BAND + FALL_OUT and p.z > z_ref - 0.11


def refine_body(ob):
    """Subdivide the coarse body faces around the neck so the press is smooth;
    the shoulder seam is spanned by a few large triangles otherwise."""
    bm_ = bmesh.new()
    bm_.from_mesh(ob.data)
    mw = ob.matrix_world
    for _ in range(2):
        faces = [f for f in bm_.faces
                 if any(in_press_zone(mw @ v.co) for v in f.verts)]
        edges = list({e for f in faces for e in f.edges})
        bmesh.ops.subdivide_edges(bm_, edges=edges, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm_, faces=[f for f in bm_.faces if len(f.verts) > 4])
    bm_.to_mesh(ob.data)
    bm_.free()


def deform(ob, extra_under_band=0.0, skip=None, recompute_normals=False):
    me = ob.data
    mw, mwi = ob.matrix_world, ob.matrix_world.inverted()
    old_normals = None if recompute_normals else [n.vector.copy() for n in me.corner_normals]
    moved = set()
    for v in me.vertices:
        if skip and v.index in skip:
            continue
        p = mw @ v.co
        d, rel = press_at(p)
        if rel is not None and extra_under_band and -0.3 < rel < 1.08:
            d += extra_under_band
        if d > 1e-6:
            p.z -= d
            v.co = mwi @ p
            moved.add(v.index)
    if recompute_normals:
        # the imported custom normals equal the smooth normals within ~1 deg
        with bpy.context.temp_override(object=ob, active_object=ob):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        for poly in me.polygons:
            poly.use_smooth = True
    elif moved:
        me.normals_split_custom_set([(0, 0, 0)] * len(me.loops))
        fresh = [n.vector.copy() for n in me.corner_normals]
        out = [fresh[l.index] if l.vertex_index in moved else old_normals[l.index]
               for l in me.loops]
        me.normals_split_custom_set(out)
    return len(moved)


# Neck stitch ring and shoulder stitches live in the seams mesh.
seams = objs['3300__seams_and_small_details']
sbm = bmesh.new()
sbm.from_mesh(seams.data)
sbm.verts.ensure_lookup_table()
seen, neck_ring = set(), set()
for v in sbm.verts:
    if v.index in seen:
        continue
    stack, comp = [v], []
    seen.add(v.index)
    while stack:
        a = stack.pop()
        comp.append(a.index)
        for ed in a.link_edges:
            b = ed.other_vert(a)
            if b.index not in seen:
                seen.add(b.index)
                stack.append(b)
    pts = [seams.matrix_world @ sbm.verts[k].co for k in comp]
    rs = [math.hypot(q.x - cx, q.y - cy) for q in pts]
    if max(q.z for q in pts) > z_ref - 0.07 and max(rs) < 0.12 and max(rs) - min(rs) < 0.02:
        neck_ring.update(comp)
sbm.free()

for ob in bodies:
    refine_body(ob)
n_moved = [deform(ob, recompute_normals=True) for ob in bodies]
n_moved.append(deform(seams, extra_under_band=0.001, skip=neck_ring))
print('pressed vertices', n_moved)

verts, polys = [], []
for ob in bodies:
    base = len(verts)
    verts += [ob.matrix_world @ v.co for v in ob.data.vertices]
    polys += [[base + i for i in p.vertices] for p in ob.data.polygons]
bvh = BVHTree.FromPolygons(verts, polys)

# The neck topstitch ran under the old ribbon and only showed as broken
# pieces along its edge; the new band covers that area, so drop it.
sbm = bmesh.new()
sbm.from_mesh(seams.data)
sbm.verts.ensure_lookup_table()
bmesh.ops.delete(sbm, geom=[sbm.verts[k] for k in neck_ring], context='VERTS')
sbm.to_mesh(seams.data)
sbm.free()
seams.data.update()

# Band height: the smooth surface, lifted wherever the pressed body still
# reaches it (should be nowhere).
heights = [row[:] for row in h_band]
for i, (th, e) in enumerate(zip(thetas, edge)):
    for j, f in enumerate(S_SAMPLES):
        s_ = e + 0.0004 + f * BAND
        z = body_top(th, s_, h_band[j][i])
        if z is not None and abs(z - h_band[j][i]) < 0.008:
            heights[j][i] = max(heights[j][i], z + CLEAR * 0.5)

# 3. Profile per ring, in (radius, z): inner face -> crest -> outer face.
profiles = []
for i, (th, e) in enumerate(zip(thetas, edge)):
    z_edge = heights[0][i] + OFFSET
    pts = []
    # crest centre sits just inside the cut edge
    c_s, c_z = e + CREST_R * 0.35, z_edge - CREST_R + 0.0012
    inner_s = c_s - CREST_R
    for k in range(INNER_STEPS):
        t = k / INNER_STEPS
        pts.append((inner_s + 0.0006 * t, c_z - INNER_DEPTH * (1 - t)))
    # crest: from pointing inward (180 deg) over the top to the outward slope
    s1 = e + 0.0004 + S_SAMPLES[1] * BAND
    slope = math.atan2(heights[1][i] - heights[0][i], s1 - (e + 0.0004))
    a_end = slope + math.pi / 2
    for k in range(CREST_STEPS + 1):
        a = math.pi + (a_end - math.pi) * k / CREST_STEPS
        pts.append((c_s + CREST_R * math.cos(a), c_z + CREST_R * math.sin(a)))
    # outer face follows the body; the band edge tucks onto the fabric
    start_s = pts[-1][0]
    for j, f in enumerate(S_SAMPLES):
        s = e + 0.0004 + f * BAND
        if s <= start_s + 0.0008:
            continue
        pts.append((s, heights[j][i] + OFFSET))
    # thin lip: the band edge comes down close to the fabric
    last_s = e + 0.0004 + BAND
    pts.append((last_s + 0.0004, heights[-1][i] + 0.0008))
    profiles.append(pts)

# Every ring needs the same number of points.
n_prof = min(len(p) for p in profiles)
profiles = [p[:n_prof - 1] + [p[-1]] if len(p) > n_prof else p for p in profiles]

# 4. Mesh + UVs (u around the neck in 5 repeats as before, v across the profile).
bm = bmesh.new()
uv_layer = bm.loops.layers.uv.new('UVMap')
grid = []
prof_len = []
for i, th in enumerate(thetas):
    ring = []
    d = Vector((math.cos(th), math.sin(th), 0))
    for s, z in profiles[i]:
        ring.append(bm.verts.new(Vector((cx, cy, 0)) + d * s + Vector((0, 0, z))))
    grid.append(ring)
    acc = [0.0]
    for a, b in zip(profiles[i], profiles[i][1:]):
        acc.append(acc[-1] + math.dist(a, b))
    prof_len.append(acc)
V_PER_M = 5.0 / 0.016  # same texture density across the band as the old rib
for i in range(RINGS):
    i2 = (i + 1) % RINGS
    u0 = 5.0 * i / RINGS
    u1 = 5.0 * (i + 1) / RINGS
    for j in range(n_prof - 1):
        f = bm.faces.new((grid[i][j], grid[i2][j], grid[i2][j + 1], grid[i][j + 1]))
        uvs = ((u0, prof_len[i][j]), (u1, prof_len[i2][j]),
               (u1, prof_len[i2][j + 1]), (u0, prof_len[i][j + 1]))
        for loop, (u, v) in zip(f.loops, uvs):
            loop[uv_layer].uv = (u, v * V_PER_M)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
# Outer side must face away from the neck axis / upward.
bm.faces.ensure_lookup_table()
f0 = bm.faces[n_prof - 2]  # last strip of the outer face on ring 0
if f0.normal.z < 0:
    bmesh.ops.reverse_faces(bm, faces=bm.faces)

new_me = bpy.data.meshes.new('3300__neck_rib')
bm.to_mesh(new_me)
bm.free()
for p in new_me.polygons:
    p.use_smooth = True
new_me.materials.append(rib.data.materials[0])
old_me = rib.data
rib.data = new_me
rib.matrix_world = rib.matrix_world  # keep transform
# vertices were built in world space; cancel the object transform
rib.data.transform(rib.matrix_world.inverted())
bpy.data.meshes.remove(old_me)
new_me.name = '3300__neck_rib'

print('rib rings', RINGS, 'profile points', n_prof, 'verts', len(new_me.vertices))

bpy.ops.export_scene.gltf(
    filepath=DST,
    export_format='GLB',
    export_extras=True,
    export_image_format='AUTO',
    export_apply=False,
    export_yup=True,
)
