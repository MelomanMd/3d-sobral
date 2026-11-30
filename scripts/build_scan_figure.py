"""Split a single-texture figure scan into the worker mannequin's mesh roles.

Run with:
    blender --background --python scripts/build_scan_figure.py -- <preset> <source.glb> <out_dir>

Same approach as the original sobral-worker.glb (Antigravity session 2026-11-05,
export_worker_flawless): faces are assigned by position to

    Worker_helmet          material "helmet"          (recoloured)
    Worker_fabric_primary  material "fabric_primary"  (recoloured)
    Worker_trousers        material "trousers"        (recoloured)
    Worker_boots           material "boots"           (recoloured)
    Worker_neutral         material "neutral"         (face, hands, hair: texture kept)

The viewer drops the base-colour texture of recoloured roles and keeps normal and
roughness maps, so folds stay while the colour is clean.

Additions to the original height rules:
- exposed skin is detected from the texel under each face, so hands and neck stay
  neutral wherever they are;
- the jacket/trouser border inside the waist band follows the strongest crease
  (the jacket hem fold) instead of a fixed height.

Outputs <name>.glb and <name>-mobile.glb (decimated, textures halved).
Coordinates are Blender's (Z up, front = -Y), metres; scans are ~1.9 m tall and
centred on the origin.
"""

import heapq
import sys
from pathlib import Path

import bpy
import numpy as np

SKIN = [(245, 190, 167), (223, 162, 139), (164, 126, 103), (120, 85, 70), (169, 142, 124), (220, 180, 160),
        (120, 95, 80), (200, 150, 125), (140, 105, 85),
        # beard and hair
        (55, 45, 40), (80, 60, 50), (40, 32, 28), (100, 80, 65)]

PRESETS = {
    "gaertner": {
        "name": "sobral-scan-gaertner",
        "fabric": [(86, 103, 84), (89, 106, 88), (78, 95, 78), (65, 77, 67), (43, 60, 55), (32, 45, 40)],
        "other": [(20, 21, 19), (10, 10, 10), (235, 235, 235), (235, 120, 60)],
        # Colours that still count as jacket above head_z (hood).
        "head_fabric": [(86, 103, 84), (89, 106, 88), (78, 95, 78), (43, 60, 55), (32, 45, 40)],
        "head_z": 0.64,
        # Jacket hem height at the front and back (the rib hangs lower at the back).
        "hem": {"front": 0.0, "back": -0.03, "below": 0.03, "above": 0.05},
        # Sleeve cuffs reach below the hem beside the hips.
        "sleeve": {"min_abs_x": 0.222, "min_z": -0.09},
        "boots_z": -0.83,
        "helmet_z": 0.76,  # beanie: recoloured like the helmet
        # Black T-shirt visible in the open jacket front keeps its texture.
        "inner_shirt": {"open_abs_x": 0.055, "max_abs_x": 0.13, "z": (-0.02, 0.6)},
        # "HH workwear" print on the back of the hood (texture pixels of the 4096 map,
        # x0, y0, x1, y1 from the top-left; faces above min_z). Kept as a transparent
        # overlay so the jacket colour changes underneath.
        "logo": {"px": (1224, 3380, 1503, 3643), "min_z": 0.5},
    },
    "strassenbau": {
        "name": "sobral-scan-strassenbau",
        "fabric": [(228, 253, 24), (206, 229, 23), (223, 240, 69), (157, 163, 41), (15, 16, 23), (171, 179, 175)],
        "other": [(248, 108, 64), (240, 240, 240), (5, 5, 5)],
        "head_fabric": [(228, 253, 24), (206, 229, 23), (223, 240, 69), (157, 163, 41)],
        "head_z": 0.62,
        "hem": {"front": -0.055, "back": -0.085, "below": 0.02, "above": 0.04},
        "sleeve": {"min_abs_x": 0.245, "min_z": -0.12},
        "boots_z": -0.86,
        "helmet_z": 0.80,
        "inner_shirt": None,
        "logo": None,
    },
    "sanitaer": {
        "name": "sobral-scan-sanitaer",
        # Navy jacket and trousers, black knee pads/trims, yellow-green accents.
        "fabric": [(12, 18, 35), (9, 15, 27), (7, 11, 11), (8, 9, 11), (5, 7, 6), (12, 14, 18),
                   (237, 245, 107), (32, 36, 13), (39, 46, 56)],
        # Grey hoodie under the jacket (stays neutral), white prints.
        "other": [(161, 166, 165), (170, 171, 172), (148, 149, 152), (198, 197, 197), (240, 240, 240)],
        "head_fabric": [(12, 18, 35), (9, 15, 27), (16, 21, 33), (11, 12, 15), (7, 11, 11)],
        "head_z": 0.66,
        "hem": {"front": 0.0, "back": -0.04, "below": 0.025, "above": 0.05},
        "sleeve": {"min_abs_x": 0.235, "min_z": -0.02},
        "boots_z": -0.86,
        "helmet_z": 0.80,  # cap: recoloured like the helmet
        # The grey mesh at the back of the cap matches hair tones: inside the cap only
        # skin in front of this y (forehead, hair above the ears) stays neutral.
        "helmet_skin_max_y": 0.04,
        # Dark hair on the neck matches the navy hood; the hood ends below this.
        "head_fabric_max_z": 0.75,
        "inner_shirt": {"open_abs_x": 0.05, "max_abs_x": 0.16, "z": (-0.01, 0.66)},
        "logo": None,
    },
    "schreiner": {
        "name": "sobral-scan-schreiner",
        # Black vest front/yoke, trousers, boots, cap; beige hoodie sleeves and back panel.
        "fabric": [
            (5, 5, 5), (8, 8, 8), (12, 12, 12), (15, 15, 15), (20, 20, 20), (25, 25, 25),
            (227, 201, 173), (210, 180, 150), (182, 146, 116), (136, 117, 95), (105, 85, 68), (60, 50, 42)
        ],
        "other": [(240, 240, 240), (200, 200, 200)],
        "head_fabric": [
            (5, 5, 5), (8, 8, 8), (12, 12, 12), (15, 15, 15),
            (227, 201, 173), (210, 180, 150), (182, 146, 116)
        ],
        "head_z": 0.66,
        "hem": {"front": 0.00, "back": -0.035, "below": 0.03, "above": 0.04},
        "sleeve": {"min_abs_x": 0.222, "min_z": -0.05},
        "boots_z": -0.85,
        "helmet_z": 0.795,  # cap: recoloured like the helmet
        "helmet_skin_max_y": 0.04,
        "head_fabric_max_z": 0.76,
        "inner_shirt": None,
        "logo": None,
    },
    "elektriker": {
        "name": "sobral-scan-elektriker",
        # Dark softshell jacket, grey trouser accents, reflective stripes.
        "fabric": [
            (15, 19, 20), (10, 12, 13), (18, 22, 24), (25, 29, 32), (35, 40, 45), (8, 10, 11),
            (120, 122, 126), (100, 105, 110), (135, 138, 142), (170, 175, 180), (200, 205, 210)
        ],
        "other": [(240, 240, 240), (220, 220, 220)],
        "head_fabric": [(15, 19, 20), (10, 12, 13), (18, 22, 24), (25, 29, 32)],
        "head_z": 0.68,
        "hem": {"front": -0.035, "back": -0.08, "below": 0.025, "above": 0.04},
        "sleeve": {"min_abs_x": 0.225, "min_z": -0.05},
        "boots_z": -0.85,
        "helmet_z": None,  # helmet is a standalone mesh "Helm"
        "head_fabric_max_z": 0.76,
        "inner_shirt": None,
        "logo": None,
    },
}

ROLES = {
    "Worker_helmet": "helmet",
    "Worker_fabric_primary": "fabric_primary",
    "Worker_trousers": "trousers",
    "Worker_boots": "boots",
    "Worker_neutral": "neutral",
}
NEUTRAL, JACKET, TROUSERS, HELMET, BOOTS = 0, 1, 2, 3, 4
REGION_MESH = {NEUTRAL: "Worker_neutral", JACKET: "Worker_fabric_primary", TROUSERS: "Worker_trousers",
               HELMET: "Worker_helmet", BOOTS: "Worker_boots"}


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_lab(rgb):
    lin = srgb_to_linear(rgb)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], dtype=np.float32)
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def base_color_pixels(material):
    for node in material.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            image = node.inputs["Base Color"].links[0].from_node.image
            w, h = image.size
            buf = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(buf)
            return buf.reshape(h, w, 4)[..., :3]  # rows bottom-up, like UV v
    raise RuntimeError("No base colour texture")


def face_data(obj):
    me = obj.data
    n = len(me.polygons)
    centers = np.empty(n * 3, np.float32)
    me.polygons.foreach_get("center", centers)
    normals = np.empty(n * 3, np.float32)
    me.polygons.foreach_get("normal", normals)
    starts = np.empty(n, np.int32)
    totals = np.empty(n, np.int32)
    me.polygons.foreach_get("loop_start", starts)
    me.polygons.foreach_get("loop_total", totals)
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    return centers.reshape(n, 3), normals.reshape(n, 3), starts, totals, uv.reshape(-1, 2)


def face_texel_class(pixels, starts, totals, loop_uv, preset):
    """Per face: skin vote over corners and centre, fabric flag and centre lightness."""
    h, w = pixels.shape[:2]
    head_fabric = {tuple(p) for p in preset["head_fabric"]}
    protos = ([(p, 0) for p in SKIN] + [(p, 3 if p in head_fabric else 1) for p in preset["fabric"]]
              + [(p, 2) for p in preset["other"]])
    plab = to_lab(np.array([p for p, _ in protos], np.float32) / 255)
    plabel = np.array([c for _, c in protos])

    def sample(uv):
        x = np.clip((uv[:, 0] % 1.0) * w, 0, w - 1).astype(int)
        y = np.clip((uv[:, 1] % 1.0) * h, 0, h - 1).astype(int)
        lab = to_lab(pixels[y, x])
        return plabel[((lab[:, None, :] - plab) ** 2).sum(-1).argmin(1)], lab[:, 0]

    centre = np.add.reduceat(loop_uv, starts) / totals[:, None]
    labels, lightness = sample(centre)
    votes = (labels == 0).astype(np.int32)
    for k in range(3):  # scans are triangulated
        corner_labels, _ = sample(loop_uv[starts + np.minimum(k, totals - 1)])
        votes += corner_labels == 0
    return votes >= 3, (labels == 1) | (labels == 3), labels == 3


def face_adjacency(me):
    n = len(me.polygons)
    totals = np.empty(n, np.int32)
    me.polygons.foreach_get("loop_total", totals)
    loop_edges = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("edge_index", loop_edges)
    face_of_loop = np.repeat(np.arange(n), totals)
    order = np.argsort(loop_edges, kind="stable")
    e, f = loop_edges[order], face_of_loop[order]
    same = e[1:] == e[:-1]
    return f[:-1][same], f[1:][same]


def split_border(me, z, normals, region, border_z, upper, lower, below, above):
    """Minimax watershed in a height band between two garments: each band face
    joins the seed (above or below the band) it reaches over the smallest maximum
    dihedral angle, so the border settles on the strongest crease, e.g. the
    jacket hem folding over the waistband or the trouser hem over the shoe."""
    region[z >= border_z] = np.where(region[z >= border_z] == lower, upper, region[z >= border_z])
    region[z < border_z] = np.where(region[z < border_z] == upper, lower, region[z < border_z])
    band = (z > border_z - below) & (z < border_z + above) & np.isin(region, (upper, lower))
    a, b = face_adjacency(me)
    keep = band[a] | band[b]
    a, b = a[keep], b[keep]
    crease = np.arccos(np.clip((normals[a] * normals[b]).sum(1), -1, 1))
    neighbours = {}
    for i, j, c in zip(a.tolist(), b.tolist(), crease.tolist()):
        neighbours.setdefault(i, []).append((j, c))
        neighbours.setdefault(j, []).append((i, c))
    label = np.where(band, -1, region).astype(np.int8)
    heap = [(0.0, f, int(label[f])) for f in neighbours if not band[f] and label[f] in (upper, lower)]
    heapq.heapify(heap)
    while heap:
        cost, f, lab = heapq.heappop(heap)
        if band[f] and label[f] != -1:
            continue
        if band[f]:
            label[f] = lab
        for g, c in neighbours.get(f, ()):
            if band[g] and label[g] == -1:
                heapq.heappush(heap, (max(cost, c), g, lab))
    unreached = band & (label == -1)
    label[unreached] = region[unreached]
    region[band] = label[band]


def clean_islands(me, region, min_faces=300):
    """Merge tiny same-region islands (stray texel votes) into their neighbours."""
    a, b = face_adjacency(me)
    same = region[a] == region[b]
    parent = np.arange(len(region))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in zip(a[same].tolist(), b[same].tolist()):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[ri] = rj
    roots = np.array([find(i) for i in range(len(region))])
    small = np.bincount(roots, minlength=len(region))[roots] < min_faces
    for _ in range(30):
        if not small.any():
            break
        changed = False
        for i, j in ((a, b), (b, a)):
            m = small[i] & ~small[j]
            region[i[m]] = region[j[m]]
            small[i[m]] = False
            changed |= bool(m.any())
        if not changed:
            break
    return region


def assign_regions(obj, preset):
    me = obj.data
    centers, normals, starts, totals, loop_uv = face_data(obj)
    mw = np.array(obj.matrix_world, np.float32)
    centers = centers @ mw[:3, :3].T + mw[:3, 3]
    x, y, z = centers.T
    skin, fabric, head_fabric = face_texel_class(base_color_pixels(me.materials[0]), starts, totals, loop_uv, preset)

    region = np.full(len(z), TROUSERS, np.int8)
    hem = preset["hem"]
    back = np.clip((y + 0.05) / 0.10, 0, 1)  # Blender front is -Y
    hem_z = hem["front"] * (1 - back) + hem["back"] * back
    split_border(me, z, normals, region, hem_z, JACKET, TROUSERS, below=hem["below"], above=hem["above"])
    sleeve = preset["sleeve"]
    region[(region == TROUSERS) & (np.abs(x) > sleeve["min_abs_x"]) & (z > sleeve["min_z"])] = JACKET
    split_border(me, z, normals, region, preset["boots_z"], TROUSERS, BOOTS, below=0.05, above=0.03)
    region[(z > preset["head_z"]) & (~head_fabric | (z > preset.get("head_fabric_max_z", np.inf)))] = NEUTRAL
    if preset["helmet_z"] is not None:
        region[z > preset["helmet_z"]] = HELMET
    # Skin only exists at the neck/head and the hands; skin-coloured texels on the
    # torso are logos or labels and stay part of the garment.
    exposed = (z > preset["head_z"] - 0.1) | (z < preset["hem"]["front"] + 0.05)
    # Includes the forehead under the helmet brim.
    keep = (region != BOOTS) & ((region != HELMET) | (y < preset.get("helmet_skin_max_y", np.inf)))
    region[skin & exposed & keep] = NEUTRAL
    shirt = preset["inner_shirt"]
    if shirt:
        torso_front = (region == JACKET) & (y < 0) & (z > shirt["z"][0]) & (z < shirt["z"][1])
        region[torso_front & ((np.abs(x) < shirt["open_abs_x"]) | (~fabric & (np.abs(x) < shirt["max_abs_x"])))] = NEUTRAL
    return clean_islands(me, region)


def split_by_region(obj, region):
    me = obj.data
    base = me.materials[0]
    present = sorted(set(region.tolist()))
    for rid in present:
        mat = base.copy()
        mat.name = ROLES[REGION_MESH[rid]]
        me.materials.append(mat)
    slot = {rid: i + 1 for i, rid in enumerate(present)}
    me.polygons.foreach_set("material_index", np.array([slot[r] for r in region.tolist()], np.int32))
    me.update()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="MATERIAL")
    bpy.ops.object.mode_set(mode="OBJECT")
    by_role = {v: k for k, v in ROLES.items()}
    parts = {}
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o.data.materials]:
        used = {p.material_index for p in o.data.polygons}
        if len(used) != 1:
            continue
        mat = o.data.materials[used.pop()]
        if mat is None or mat.name not in by_role:
            continue
        o.data.materials.clear()
        o.data.materials.append(mat)
        o.name = by_role[mat.name]
        parts[o.name] = o
    return parts


def add_logo_overlay(jacket, spec):
    """Copy the jacket faces under a printed logo into Worker_neutral_logo: offset 1.5 mm
    outwards, UVs remapped to a cropped RGBA texture whose alpha keeps only the print."""
    import bmesh
    pixels = base_color_pixels(jacket.data.materials[0])
    h, w = pixels.shape[:2]
    x0, y0, x1, y1 = spec["px"]
    u0, u1, v0, v1 = x0 / w, x1 / w, 1 - y1 / h, 1 - y0 / h

    me = jacket.data.copy()
    bm = bmesh.new()
    bm.from_mesh(me)
    uv_layer = bm.loops.layers.uv.active
    drop = []
    for f in bm.faces:
        c = sum((l[uv_layer].uv for l in f.loops), f.loops[0][uv_layer].uv * 0) / len(f.loops)
        if not (u0 <= c.x <= u1 and v0 <= c.y <= v1 and f.calc_center_median().z > spec["min_z"]):
            drop.append(f)
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * 0.0015
    for f in bm.faces:
        for l in f.loops:
            uv = l[uv_layer].uv
            l[uv_layer].uv = ((uv.x - u0) / (u1 - u0), (uv.y - v0) / (v1 - v0))
    bm.to_mesh(me)
    bm.free()

    crop = pixels[h - y1:h - y0, x0:x1]  # rows bottom-up
    r, g, b = crop[..., 0], crop[..., 1], crop[..., 2]
    value, chroma = crop.max(-1), crop.max(-1) - crop.min(-1)
    grey = np.clip((value - 0.42) / 0.12, 0, 1) * np.clip((0.16 - chroma) / 0.06, 0, 1)
    red = np.clip((r - 0.45) / 0.1, 0, 1) * (g < 0.3) * (b < 0.3)
    alpha = np.maximum(grey, red)
    # Flat colour under transparent pixels keeps the PNG small.
    rgb = np.where(alpha[..., None] > 0.01, crop, 0.75)
    rgba = np.dstack([rgb, alpha]).astype(np.float32)
    img = bpy.data.images.new("hh_logo", x1 - x0, y1 - y0, alpha=True)
    img.pixels.foreach_set(rgba.ravel())
    img.scale((x1 - x0) * 2, (y1 - y0) * 2)
    img.file_format = "PNG"

    mat = bpy.data.materials.new("neutral_logo")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    mat.node_tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.85
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    me.materials.clear()
    me.materials.append(mat)
    obj = bpy.data.objects.new("Worker_neutral_logo", me)
    obj.matrix_world = jacket.matrix_world
    bpy.context.scene.collection.objects.link(obj)
    print("Logo overlay faces:", len(me.polygons))
    return obj


def join(target, objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()
    return target


def tri_count(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def export(path):
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", export_image_format="AUTO", export_jpeg_quality=88,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
        export_draco_position_quantization=14, export_draco_normal_quantization=10,
        export_draco_texcoord_quantization=12, export_yup=True, export_apply=True, export_extras=True,
    )


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    preset = PRESETS[args[0]]
    source, out_dir = Path(args[1]).resolve(), Path(args[2]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    body = max(meshes, key=tri_count)
    extras = [o for o in meshes if o is not body]
    parts = split_by_region(body, assign_regions(body, preset))

    # Separate source meshes: shoes join the boots (recoloured, texture dropped);
    # hands join the neutral mesh with their own untouched material.
    for o in extras:
        if o.name.lower().startswith(("schuh", "shoe", "boot")):
            if "Worker_boots" in parts:
                o.data.materials[0] = parts["Worker_boots"].data.materials[0]
                join(parts["Worker_boots"], [o])
            else:
                o.name = "Worker_boots"
                o.data.materials[0].name = "boots"
                parts["Worker_boots"] = o
        elif o.name.lower().startswith(("aermel", "ärmel", "cuff")):
            # Untextured sleeve cuffs: own mesh, recoloured with the jacket via the
            # sobralRole extra (two glTF materials cannot share the name).
            if "Worker_fabric_primary_cuffs" in parts:
                join(parts["Worker_fabric_primary_cuffs"], [o])
                continue
            o.name = "Worker_fabric_primary_cuffs"
            o.data.materials[0].name = "fabric_primary_cuffs"
            o.data.materials[0]["sobralRole"] = "fabric_primary"
            parts["Worker_fabric_primary_cuffs"] = o
        elif o.name.lower().startswith(("helm", "headwear", "hat")):
            # Standalone helmet mesh (e.g. Elektriker KASK helmet)
            if "Worker_helmet" in parts:
                o.data.materials[0] = parts["Worker_helmet"].data.materials[0]
                join(parts["Worker_helmet"], [o])
            else:
                o.name = "Worker_helmet"
                o.data.materials[0].name = "helmet"
                parts["Worker_helmet"] = o
        else:
            # Own mesh: joining would make Worker_neutral multi-material, which
            # GLTFLoader splits into unnamed children. The viewer skips every
            # Worker_neutral* mesh for decals and never recolours "neutral*".
            o.name = "Worker_neutral_hands"
            o.data.materials[0].name = "neutral_hands"

    if preset.get("logo") and "Worker_fabric_primary" in parts:
        add_logo_overlay(parts["Worker_fabric_primary"], preset["logo"])

    print("Desktop triangles:", {n: tri_count(o) for n, o in parts.items()})
    export(out_dir / f"{preset['name']}.glb")

    ratios = {"Worker_fabric_primary": 0.35, "Worker_trousers": 0.35, "Worker_boots": 0.5,
              "Worker_helmet": 0.5, "Worker_neutral": 0.6, "Worker_fabric_primary_cuffs": 1.0}
    for name, o in parts.items():
        o.modifiers.new("Mobile LOD", "DECIMATE").ratio = ratios[name]
    for img in bpy.data.images:
        if img.size[0] >= 1024:
            img.scale(img.size[0] // 2, img.size[1] // 2)
    print("Mobile triangles:", {n: int(tri_count(o) * ratios[n]) for n, o in parts.items()})
    export(out_dir / f"{preset['name']}-mobile.glb")


if __name__ == "__main__":
    main()
