"""Repair QRUX hand scan holes and inner helmet brim overhang on a new GLB copy.

Usage:
  blender --background --python model-optimization/qrux/fix_hands_and_helmet.py -- \
    --source public/models/sobral-scan-qrux-clean-hands.glb \
    --output model-sources/optimization-runs/qrux-geom-fix-1

Never overwrites the source GLB. Exports:
  - <stem>-geom-fix.glb (Draco-compressed full figure)
  - <stem>-geom-fix.blend
  - hands-after-raw.glb (uncompressed Worker_neutral_hands for Sculta verification)
  - report.json
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_boundary_edges(obj) -> int:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.edges.ensure_lookup_table()
    count = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    bm.free()
    return count


def sample_median_skin_color(obj):
    """Sample median baseColor RGB from the hand's UV-mapped albedo before remesh."""
    if not obj.data.materials or not obj.data.uv_layers:
        return (0.76, 0.58, 0.49, 1.0)
    mat = obj.data.materials[0]
    if not mat.use_nodes:
        return (0.76, 0.58, 0.49, 1.0)
    imgs = [n.image for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name == 'sRGB']
    if not imgs:
        return (0.76, 0.58, 0.49, 1.0)
    img = imgs[0]
    w, h = img.size
    if w == 0 or h == 0:
        return (0.76, 0.58, 0.49, 1.0)
    px = img.pixels[:]
    uv_data = obj.data.uv_layers.active.data
    rs, gs, bs = [], [], []
    polys = obj.data.polygons
    for idx in range(0, len(polys), 13):
        poly = polys[idx]
        u = sum(uv_data[li].uv.x for li in poly.loop_indices) / len(poly.loop_indices)
        v = sum(uv_data[li].uv.y for li in poly.loop_indices) / len(poly.loop_indices)
        x = min(w - 1, max(0, int((u % 1.0) * w)))
        y = min(h - 1, max(0, int((v % 1.0) * h)))
        off = (y * w + x) * 4
        r, g, b = px[off], px[off + 1], px[off + 2]
        if r > 0.15:
            rs.append(r); gs.append(g); bs.append(b)
    if not rs:
        return (0.76, 0.58, 0.49, 1.0)
    rs.sort(); gs.sort(); bs.sort()
    m = len(rs) // 2
    return (float(rs[m]), float(gs[m]), float(bs[m]), 1.0)


def repair_hands(obj) -> dict:
    before_tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    before_boundary = count_boundary_edges(obj)
    skin_rgba = sample_median_skin_color(obj)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    # Separate left/right hands into independent objects before solidify+remesh
    # so the remesher never bridges between the two hands.
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.mesh.separate(type='LOOSE')
    parts = list(bpy.context.selected_objects)

    # Keep only the two largest hand shells (drop detached scan crumbs).
    parts.sort(key=lambda o: len(o.data.polygons), reverse=True)
    keep = parts[:2]
    removed_crumbs = sum(len(extra.data.polygons) for extra in parts[2:])
    for extra in parts[2:]:
        bpy.data.objects.remove(extra, do_unlink=True)

    for p in keep:
        bpy.ops.object.select_all(action='DESELECT')
        p.select_set(True)
        bpy.context.view_layer.objects.active = p

        # 3mm inward thickness turns the open scan shell into a closed wall so
        # voxel remesh never collapses or staircases across palm/wrist holes.
        sol = p.modifiers.new(name='SolidifyHand', type='SOLIDIFY')
        sol.thickness = 0.003
        sol.offset = -1.0
        bpy.ops.object.modifier_apply(modifier=sol.name)

        rem = p.modifiers.new(name='VoxelHand', type='REMESH')
        rem.mode = 'VOXEL'
        rem.voxel_size = 0.0018
        rem.use_smooth_shade = True
        bpy.ops.object.modifier_apply(modifier=rem.name)

        sm = p.modifiers.new(name='SmoothHand', type='SMOOTH')
        sm.factor = 0.5
        sm.iterations = 4
        bpy.ops.object.modifier_apply(modifier=sm.name)

        dec = p.modifiers.new(name='DecimateHand', type='DECIMATE')
        dec.ratio = 0.30
        bpy.ops.object.modifier_apply(modifier=dec.name)

        for poly in p.data.polygons:
            poly.use_smooth = True
        p.data.update()

    bpy.ops.object.select_all(action='DESELECT')
    for p in keep:
        p.select_set(True)
    bpy.context.view_layer.objects.active = keep[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = 'Worker_neutral_hands'

    # Clean matte skin material with preserved median skin color (remesh drops UVs).
    mat = bpy.data.materials.new(name='neutral_hands')
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = skin_rgba
    bsdf.inputs['Roughness'].default_value = 0.85
    bsdf.inputs['Metallic'].default_value = 0.0
    joined.data.materials.clear()
    joined.data.materials.append(mat)
    joined.data.update()

    after_tris = sum(len(p.vertices) - 2 for p in joined.data.polygons)
    after_boundary = count_boundary_edges(joined)
    return {
        'before_tris': before_tris,
        'after_tris': after_tris,
        'before_boundary_edges': before_boundary,
        'after_boundary_edges': after_boundary,
        'removed_crumb_faces': removed_crumbs,
        'skin_rgba_linear': [round(c, 4) for c in skin_rgba],
        'method': 'separate_loose+solidify(3mm)+voxel_remesh(1.8mm)+smooth(4)+decimate(0.30)',
    }


def trim_helmet_inner_overhang(obj) -> dict:
    before_tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()

    mw = obj.matrix_world
    doomed = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        r = math.hypot(c.x, c.y)
        # Front forehead inner lip (outer brim sits at r >= 0.118).
        front_inner = c.y < -0.04 and abs(c.x) < 0.065 and c.z < 0.8265 and r < 0.106
        # Side/temple inner lip dipping over sideburns/chinstrap (outer rim sits at r >= 0.102).
        side_inner = -0.04 <= c.y < 0.02 and abs(c.x) > 0.055 and c.z < 0.8295 and r < 0.097
        if front_inner or side_inner:
            doomed.append(f)

    if doomed:
        bmesh.ops.delete(bm, geom=doomed, context='FACES')
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context='VERTS')

    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    after_tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    return {
        'before_tris': before_tris,
        'after_tris': after_tris,
        'removed_inner_faces': len(doomed),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])

    source = args.source.resolve()
    output = args.output.resolve()
    out_glb = output / f'{source.stem}-geom-fix.glb'
    out_blend = output / f'{source.stem}-geom-fix.blend'
    out_hands_raw = output / 'hands-after-raw.glb'
    if output.exists() and (out_glb.exists() or out_blend.exists()):
        raise ValueError(f'Refusing to overwrite existing output in {output}')
    if source in (out_glb, out_blend, out_hands_raw):
        raise ValueError('Refusing to overwrite source asset')

    before_sha = digest(source)
    output.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))
    bpy.context.view_layer.update()

    hands = bpy.data.objects['Worker_neutral_hands']
    helmet = bpy.data.objects['Worker_helmet']

    hands_report = repair_hands(hands)
    hands = bpy.data.objects['Worker_neutral_hands']
    helmet_report = trim_helmet_inner_overhang(helmet)

    # Export uncompressed hands only for fast Sculta topology/quad verification.
    bpy.ops.object.select_all(action='DESELECT')
    hands.select_set(True)
    bpy.context.view_layer.objects.active = hands
    bpy.ops.export_scene.gltf(
        filepath=str(out_hands_raw),
        export_format='GLB',
        use_selection=True,
        export_draco_mesh_compression_enable=False,
    )

    # Export full Draco-compressed figure candidate.
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format='GLB',
        use_selection=True,
        export_normals=True,
        export_tangents=True,
        export_attributes=True,
        export_extras=True,
        export_image_format='AUTO',
        export_draco_mesh_compression_enable=True,
        export_draco_position_quantization=14,
        export_draco_normal_quantization=12,
        export_draco_texcoord_quantization=16,
    )
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    if digest(source) != before_sha:
        raise RuntimeError('Source GLB hash changed unexpectedly!')

    report = {
        'source': str(source),
        'source_sha256': before_sha,
        'source_unchanged': True,
        'output_glb': str(out_glb),
        'output_hands_raw': str(out_hands_raw),
        'hands': hands_report,
        'helmet': helmet_report,
    }
    (output / 'report.json').write_text(json.dumps(report, indent=2))
    print('REPORT', json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
