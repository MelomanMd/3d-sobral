"""Fix z-fighting on the SOBRAL 3366 hoodie (hood lining, neck tape, cuffs).

Every fabric part of this model is a thin closed shell (two layers with
opposite normals, 1-3 mm apart). In the source several parts overlap on the
same surface, so in a contrast colour the renderer alternates between them:

* `3366__hood_inner` (lining, 1 mm shell) lies inside the 2.5 mm shell of
  `3366__hood_outer`. It is moved, both layers by the same amount, towards
  the hood cavity until it is 1 mm clear of the outer hood's inner layer.
* `3366__neck_rib` (neck tape, lining colour) runs through the body panels.
  It is moved towards the neck axis until it is 1.2 mm inside the body.
* The sleeve ends run under the rib cuffs on the same surface, so the cuff
  seam looks dashed. Sleeve vertices next to a cuff are moved towards the
  sleeve axis until they are 1.5 mm inside it.
* `3366__small_woven_label`, a 5 mm box on the right cuff that reads as a
  stray pixel in the configurator, is removed.

Shells are always moved as a whole (a vertex takes the largest shift found
within 4 mm, which includes its twin on the other layer), so no part changes
thickness or turns inside out. Topology, UVs, normals and materials of the
moved parts are kept.

Usage:
  blender --background --python scripts/fix_3366_hood_cuffs.py -- \
      public/models/sobral-3366.glb public/models/sobral-3366-v2.glb
"""
import bpy
import math
import sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, DST = argv[0], argv[1]

LINING_CLEAR = 0.001   # gap between lining and outer hood
NECK_GAP = 0.0012
CUFF_GAP = 0.0015
SHELL_R = 0.004        # radius that catches the twin vertex across a shell

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
O = {o.name: o for o in bpy.data.objects}


def world_verts(ob):
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


def world_normals(ob):
    m = ob.matrix_world.to_3x3().inverted().transposed()
    return [(m @ v.normal).normalized() for v in ob.data.vertices]


def bvh_of(obs):
    verts, polys = [], []
    for ob in obs:
        base = len(verts)
        verts += world_verts(ob)
        polys += [[base + i for i in p.vertices] for p in ob.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


def kd_of(pts):
    kd = KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    return kd


def shell_max(pts, values):
    """Each vertex takes the largest value within SHELL_R, so both layers of
    a shell get the same shift."""
    kd = kd_of(pts)
    return [max(values[j] for _, j, _ in kd.find_range(p, SHELL_R)) for p in pts]


def apply_shift(ob, pts, dirs, amounts):
    inv = ob.matrix_world.inverted()
    n = 0
    for i, (p, d, a) in enumerate(zip(pts, dirs, amounts)):
        if a > 1e-6:
            ob.data.vertices[i].co = inv @ (p + d * a)
            n += 1
    ob.data.update()
    return n


neck = O['3366__neck_rib']
neck_pts = world_verts(neck)
cx = sum(p.x for p in neck_pts) / len(neck_pts)
cy = sum(p.y for p in neck_pts) / len(neck_pts)

# --- 1. Hood lining --------------------------------------------------------
outer = bvh_of([O['3366__hood_outer']])
lining = O['3366__hood_inner']
lpts = world_verts(lining)
lnrm = world_normals(lining)

# Cavity direction: the lining normal flipped to face the head.
# Both layers of the lining shell get the same direction this way. It is
# smoothed over 1 cm so that near-tangent spots follow their neighbours.
# One point inside the hood (where the head would be): the hood bag reaches
# down into the jacket and its bottom crosses the neck axis, so "towards the
# axis at the same height" is undefined there.
HEAD = Vector((cx, cy + 0.02, 0.78))
raw_dir = []
for p, n in zip(lpts, lnrm):
    raw_dir.append(n if n.dot(HEAD - p) > 0 else -n)
kd = kd_of(lpts)
cav = []
for i, p in enumerate(lpts):
    acc = Vector()
    for _, j, _ in kd.find_range(p, 0.01):
        acc += raw_dir[j] if raw_dir[j].dot(raw_dir[i]) > 0 else -raw_dir[j]
    cav.append(acc.normalized())
# make the sign of the smoothed field coherent: majority of neighbours
for _ in range(3):
    new = []
    for i, p in enumerate(lpts):
        vote = sum(1 if cav[j].dot(cav[i]) > 0 else -1 for _, j, _ in kd.find_range(p, 0.01))
        new.append(cav[i] if vote >= 0 else -cav[i])
    cav = new


def outer_inner_layer(p, c):
    """Distance along -c from p to the first outer-hood layer met when going
    outwards; positive when that layer lies outside of p."""
    hit = outer.ray_cast(p + c * 0.008, -c, 0.02)
    if hit[0] is None:
        return None
    return (p - hit[0]).dot(c)


need, known = [], []
for p, c in zip(lpts, cav):
    s = outer_inner_layer(p, c)
    known.append(s is not None)
    need.append(0.0 if s is None else max(0.0, LINING_CLEAR - s))
# where no outer layer was found (rim, hood tip) follow the neighbours
for i, p in enumerate(lpts):
    if not known[i]:
        near = [need[j] for _, j, _ in kd.find_range(p, 0.012) if known[j]]
        need[i] = max(near) if near else 0.0
need = shell_max(lpts, need)
# The hood lying on the back is a flat bag; at its tip the wall against the
# jacket shows, whose cavity side is the other way. Never let a shift make
# the lining visible from behind where the outer hood covered it before.
BACK = Vector((0, 1, 0))
reverted = 0
for i, (p, c) in enumerate(zip(lpts, cav)):
    if need[i] <= 0 or p.y < cy + 0.06:
        continue
    q = p + c * need[i]
    was_covered = outer.ray_cast(p + BACK * 0.0003, BACK, 0.1)[0] is not None
    now_covered = outer.ray_cast(q + BACK * 0.0003, BACK, 0.1)[0] is not None
    if was_covered and not now_covered:
        need[i] = 0.0
        reverted += 1
print('hood lining shifts reverted at the back', reverted)
print('hood lining vertices moved', apply_shift(lining, lpts, cav, need),
      'of', len(lpts), '| max shift mm', round(max(need) * 1000, 2))

# --- 2. Neck tape ----------------------------------------------------------
body = bvh_of([O['3366__back_body_0'], O['3366__front_body_0'], O['3366__front_body_1']])
need, dirs = [], []
for p in neck_pts:
    d = Vector((p.x - cx, p.y - cy, 0))
    r = d.length
    d.normalize()
    dirs.append(-d)
    hit = body.ray_cast(Vector((cx, cy, p.z)), d, 0.2)
    if hit[0] is None:
        need.append(0.0)
        continue
    r_body = math.hypot(hit[0].x - cx, hit[0].y - cy)
    need.append(max(0.0, r - (r_body - NECK_GAP)))
need = shell_max(neck_pts, need)
print('neck tape vertices moved', apply_shift(neck, neck_pts, dirs, need),
      'of', len(neck_pts), '| max shift mm', round(max(need) * 1000, 2))


# --- 3. Sleeve ends under the cuffs ----------------------------------------
def tube_axis(pts):
    """Centre and axis of a short wide tube: the axis is the direction of
    the *smallest* spread of the points (a cuff is wider than it is long)."""
    a = np.array([tuple(p) for p in pts])
    c = a.mean(axis=0)
    w, v = np.linalg.eigh(np.cov((a - c).T))
    return Vector(c), Vector(v[:, 0]).normalized()


for cuff_name, sleeve_name in (('3366__cuff', '3366__right_sleeve'),
                               ('3366__cuff.001', '3366__left_sleeve')):
    cuff, sleeve = O[cuff_name], O[sleeve_name]
    cpts = world_verts(cuff)
    c, ax = tube_axis(cpts)
    ts = [(p - c).dot(ax) for p in cpts]
    t_lo, t_hi = min(ts), max(ts)
    r_cuff_max = max(((p - c) - ax * (p - c).dot(ax)).length for p in cpts)
    cbvh = bvh_of([cuff])
    spts = world_verts(sleeve)
    need, dirs = [], []
    for p in spts:
        t = (p - c).dot(ax)
        foot = c + ax * t
        radial = p - foot
        r = radial.length
        dirs.append(-radial.normalized() if r > 1e-6 else Vector())
        if not (t_lo - 0.001 <= t <= t_hi + 0.001) or r > r_cuff_max + 0.01 or r < 1e-6:
            need.append(0.0)
            continue
        hit = cbvh.ray_cast(foot, radial / r, r_cuff_max + 0.02)  # cuff's inner layer
        if hit[0] is None:
            need.append(0.0)
            continue
        r_cuff = (hit[0] - foot).length
        need.append(max(0.0, r - (r_cuff - CUFF_GAP)))
    need = shell_max(spts, need)
    print(sleeve_name, 'axis', tuple(round(x, 2) for x in ax), 'length mm', round((t_hi - t_lo) * 1000),
          '| vertices moved', apply_shift(sleeve, spts, dirs, need),
          '| max shift mm', round(max(need) * 1000, 2))

# --- 4. Stray label on the cuff --------------------------------------------
label = O.get('3366__small_woven_label')
if label:
    bpy.data.objects.remove(label, do_unlink=True)
    print('removed 3366__small_woven_label')

bpy.ops.export_scene.gltf(
    filepath=DST,
    export_format='GLB',
    export_extras=True,
    export_image_format='AUTO',
    export_apply=False,
    export_yup=True,
)
