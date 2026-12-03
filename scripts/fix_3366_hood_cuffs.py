"""Fix z-fighting on the SOBRAL 3366 hoodie (hood lining, neck tape, cuffs).

In the source model several parts lie on the same surface, so in a contrast
colour the renderer alternates between them in a staircase pattern:

* `3366__hood_inner` (lining) is within +-1 mm of `3366__hood_outer`, often
  outside it. The lining is moved to a constant 2.5 mm inside the outer hood.
* `3366__neck_rib` (neck tape, lining colour) runs through the body panels.
  It is moved towards the neck axis until it is 1.2 mm inside the body.
* The sleeve ends run under the rib cuffs on the same surface, so the cuff
  seam looks dashed. Sleeve vertices under a cuff are pulled 1.5 mm inside it.

Only vertex positions change; topology, UVs, normals and materials are kept.

Usage:
  blender --background --python scripts/fix_3366_hood_cuffs.py -- \
      public/models/sobral-3366.glb public/models/sobral-3366-v2.glb
"""
import bpy
import math
import sys
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, DST = argv[0], argv[1]

LINING_GAP = 0.0025
NECK_GAP = 0.0012
CUFF_GAP = 0.0015

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
O = {o.name: o for o in bpy.data.objects}


def world_verts(ob):
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


def bvh_of(obs):
    verts, polys = [], []
    for ob in obs:
        base = len(verts)
        verts += world_verts(ob)
        polys += [[base + i for i in p.vertices] for p in ob.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


def set_world(ob, idx, p):
    ob.data.vertices[idx].co = ob.matrix_world.inverted() @ p


# --- 1. Hood lining --------------------------------------------------------
outer = bvh_of([O['3366__hood_outer']])
neck = O['3366__neck_rib']
neck_pts = world_verts(neck)
cx = sum(p.x for p in neck_pts) / len(neck_pts)
cy = sum(p.y for p in neck_pts) / len(neck_pts)

lining = O['3366__hood_inner']
lpts = world_verts(lining)
nmat = lining.matrix_world.to_3x3().inverted().transposed()
lnorm = [(nmat @ v.normal).normalized() for v in lining.data.vertices]
# The lining's own (consistently wound) normals give a stable "inside"
# direction; pick their global sign on the hood crown, where "towards the
# head" is unambiguous.
vote = 0
for p, n in zip(lpts, lnorm):
    if p.z > 0.76:
        a = Vector((cx, cy + 0.02, 0.78))
        vote += 1 if n.dot(a - p) > 0 else -1
sign = 1 if vote >= 0 else -1
moved = 0
for i, (p, n) in enumerate(zip(lpts, lnorm)):
    n = n * sign
    # the outer layer straight behind the lining, along its normal (the
    # nearest point can jump between layers where the hood is folded)
    hit = outer.ray_cast(p + n * 0.006, -n, 0.012)
    if hit[0] is None:
        continue
    s = (p - hit[0]).dot(n)  # > 0 when the lining is already inside
    if s < LINING_GAP:
        set_world(lining, i, p + n * (LINING_GAP - s))
        moved += 1
lining.data.update()
print('hood lining vertices moved', moved, 'of', len(lining.data.vertices))

# --- 2. Neck tape ----------------------------------------------------------
body = bvh_of([O['3366__back_body_0'], O['3366__front_body_0'], O['3366__front_body_1']])
# shift per (angle, height) cell so the band keeps its thickness
cells = {}
for i, p in enumerate(neck_pts):
    th = math.atan2(p.y - cy, p.x - cx)
    key = (round(math.degrees(th) / 3), round(p.z / 0.002))
    cells.setdefault(key, []).append(i)
shift = {}
for key, idx in cells.items():
    th = math.radians(key[0] * 3)
    z = key[1] * 0.002
    d = Vector((math.cos(th), math.sin(th), 0))
    hit = body.ray_cast(Vector((cx, cy, z)), d, 0.2)
    if hit[0] is None:
        continue
    r_body = math.hypot(hit[0].x - cx, hit[0].y - cy)
    r_max = max(math.hypot(neck_pts[k].x - cx, neck_pts[k].y - cy) for k in idx)
    s = r_max - (r_body - NECK_GAP)
    if s > 0:
        shift[key] = s
# smooth the shift field so the tape does not get dents
smooth = {}
for key in cells:
    acc = wsum = 0.0
    for da in range(-3, 4):
        for dz in range(-2, 3):
            k2 = (key[0] + da, key[1] + dz)
            if k2 in cells:
                w = 1.0 / (1 + abs(da) + abs(dz))
                acc += shift.get(k2, 0.0) * w
                wsum += w
    smooth[key] = max(shift.get(key, 0.0), acc / wsum if wsum else 0.0)
moved = 0
for key, idx in cells.items():
    s = smooth[key]
    if s <= 0:
        continue
    for k in idx:
        p = neck_pts[k]
        r = math.hypot(p.x - cx, p.y - cy)
        f = max(0.0, r - s) / r
        set_world(neck, k, Vector((cx + (p.x - cx) * f, cy + (p.y - cy) * f, p.z)))
        moved += 1
neck.data.update()
print('neck tape vertices moved', moved, 'of', len(neck.data.vertices))


# --- 3. Sleeve ends under the cuffs ----------------------------------------
def principal_axis(pts):
    c = sum(pts, Vector()) / len(pts)
    m = Matrix(((0, 0, 0), (0, 0, 0), (0, 0, 0)))
    for p in pts:
        d = p - c
        for r in range(3):
            for k in range(3):
                m[r][k] += d[r] * d[k]
    v = Vector((0.3, 0.2, 1.0)).normalized()
    for _ in range(50):  # power iteration
        v = (m @ v).normalized()
    return c, v


for cuff_name, sleeve_name in (('3366__cuff', '3366__right_sleeve'),
                               ('3366__cuff.001', '3366__left_sleeve')):
    cuff = O[cuff_name]
    sleeve = O[sleeve_name]
    cpts = world_verts(cuff)
    c, ax = principal_axis(cpts)
    ts = [(p - c).dot(ax) for p in cpts]
    t_lo, t_hi = min(ts), max(ts)
    cbvh = bvh_of([cuff])
    moved = 0
    for i, p in enumerate(world_verts(sleeve)):
        t = (p - c).dot(ax)
        if not (t_lo - 0.002 <= t <= t_hi + 0.002):
            continue
        foot = c + ax * t
        radial = p - foot
        r = radial.length
        if r < 1e-6:
            continue
        d = radial / r
        hit = cbvh.ray_cast(foot, d, 0.2)  # first hit = inner side of the cuff
        if hit[0] is None:
            continue
        r_cuff = (hit[0] - foot).length
        if r > r_cuff - CUFF_GAP:
            set_world(sleeve, i, foot + d * (r_cuff - CUFF_GAP))
            moved += 1
    sleeve.data.update()
    print(sleeve_name, 'vertices pulled under the cuff', moved)

bpy.ops.export_scene.gltf(
    filepath=DST,
    export_format='GLB',
    export_extras=True,
    export_image_format='AUTO',
    export_apply=False,
    export_yup=True,
)
