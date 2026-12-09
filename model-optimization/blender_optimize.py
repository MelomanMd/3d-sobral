"""Blender worker for a single explicit job; invoked by pipeline.py, not the app."""
import fnmatch
import json
import sys
from collections import Counter
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from glb import source_budget_ratio


def active(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.hide_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def run(job):
    source = Path(job['source'])
    out = Path(job['directory'])
    config = job['config']
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))
    scene = bpy.context.scene
    originals = list(scene.objects)
    meshes = [o for o in originals if o.type == 'MESH']
    if any(o.type not in ('MESH', 'EMPTY') for o in originals):
        raise ValueError('Only static meshes and transform empties are supported')
    names = {o: o.name for o in originals}
    ratios = {}
    for obj in meshes:
        ratio = job['ratio'] if any(fnmatch.fnmatchcase(obj.name, p) for p in config['reduce_nodes']) else 1.0
        for pattern, override in config.get('node_ratios', {}).items():
            if fnmatch.fnmatchcase(obj.name, pattern):
                ratio = override
        ratios[obj] = ratio
    if not any(any(fnmatch.fnmatchcase(o.name, p) for o in meshes) for p in config['reduce_nodes']):
        raise ValueError('No reduce_nodes patterns matched; fix the model profile')
    users = Counter(m for obj in meshes for m in set(obj.data.materials) if m)
    for obj in meshes:
        if ratios[obj] < 1 and (not obj.data.uv_layers or not obj.data.materials):
            raise ValueError(f'{obj.name}: normal transfer requires UVs and materials')
        if ratios[obj] < 1 and any(users[m] != 1 for m in obj.data.materials if m):
            raise ValueError(f'{obj.name}: shared materials across nodes need an explicit atlas/splitting strategy')
    # Rename reference datablocks, then copy the entire node tree and material set.
    # High materials retain their original shader normal chains throughout baking.
    original_materials = {m for o in meshes for m in o.data.materials if m}
    material_names = {m: m.name for m in original_materials}
    mesh_names = {o: o.data.name for o in meshes}
    for obj in originals:
        obj.name = '__HIGH__' + names[obj]
    for obj in meshes:
        obj.data.name = '__HIGH__' + mesh_names[obj]
    for mat in original_materials:
        mat.name = '__HIGH__' + material_names[mat]
    materials = {}
    for mat in original_materials:
        copy = mat.copy()
        copy.name = material_names[mat]
        materials[mat] = copy
    copies = {}
    for obj in originals:
        low = obj.copy()
        if obj.type == 'MESH':
            low.data = obj.data.copy()
            low.data.name = mesh_names[obj]
            for i, mat in enumerate(obj.data.materials):
                low.data.materials[i] = materials[mat] if mat else None
        scene.collection.objects.link(low)
        low.name = names[obj]
        copies[obj] = low
    for high, low in copies.items():
        low.parent = copies.get(high.parent)
    corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    extent = max(max(v[i] for v in corners) - min(v[i] for v in corners) for i in range(3))
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    bake = scene.render.bake
    bake.use_selected_to_active = True
    bake.use_clear = False
    bake.normal_space = 'TANGENT'
    bake.normal_r, bake.normal_g, bake.normal_b = 'POS_X', 'POS_Y', 'POS_Z'
    bake.cage_extrusion = extent * config['cage_fraction']
    bake.max_ray_distance = extent * config['ray_fraction']
    bake.margin = max(2, config['normal_size'] // 512)
    bake.margin_type = 'EXTEND'
    stats = []
    for high in meshes:
        low = copies[high]
        before = sum(len(p.vertices) - 2 for p in high.data.polygons)
        row = {'node': low.name, 'source_triangles': before, 'requested_ratio': ratios[high], 'bakes': []}
        if ratios[high] < 1:
            active(low)
            weld_distance = config.get('node_weld_distances', {}).get(low.name, config.get('weld_distance', 0))
            if weld_distance:
                bm = bmesh.new()
                bm.from_mesh(low.data)
                bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=weld_distance)
                bm.to_mesh(low.data)
                bm.free()
                low.data.update()
            after_weld = sum(len(p.vertices) - 2 for p in low.data.polygons)
            mod = low.modifiers.new('Optimization reduction', 'DECIMATE')
            mod.ratio = source_budget_ratio(before, after_weld, ratios[high]) if weld_distance else ratios[high]
            row.update(weld_distance=weld_distance, post_weld_triangles=after_weld, modifier_ratio=mod.ratio)
            mod.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=mod.name)
            mod = low.modifiers.new('Stable bake triangles', 'TRIANGULATE')
            bpy.ops.object.modifier_apply(modifier=mod.name)
            targets = []
            seen_materials = set()
            for slot, mat in enumerate(low.data.materials):
                if mat in seen_materials:
                    continue
                seen_materials.add(mat)
                if not mat or not mat.use_nodes:
                    raise ValueError(f'{low.name}: unsupported material')
                bsdfs = [n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED']
                if len(bsdfs) != 1:
                    raise ValueError(f'{mat.name}: expected one Principled shader')
                image = bpy.data.images.new(f'optimization-normal-{low.name}-{slot}', width=config['normal_size'], height=config['normal_size'], alpha=False)
                image.colorspace_settings.name = 'Non-Color'
                neutral = np.tile(np.array([0.5, 0.5, 1.0, 1.0], dtype=np.float32), config['normal_size'] ** 2)
                image.pixels.foreach_set(neutral)
                node = mat.node_tree.nodes.new('ShaderNodeTexImage')
                node.image = image
                mat.node_tree.nodes.active = node
                targets.append((slot, mat, bsdfs[0], image, node))
            for obj in originals + list(copies.values()):
                obj.hide_render = obj not in (high, low)
            active(low)
            high.hide_set(False)
            high.select_set(True)
            high.hide_render = low.hide_render = False
            print('BAKE', low.name, flush=True)
            bpy.ops.object.bake(type='NORMAL')
            for slot, mat, bsdf, image, node in targets:
                pixels = np.empty(config['normal_size'] ** 2 * 4, dtype=np.float32)
                image.pixels.foreach_get(pixels)
                pixels = pixels.reshape(-1, 4)
                missed = int(np.count_nonzero(np.max(pixels[:, :3], axis=1) < 0.01))
                negative_z = int(np.count_nonzero(pixels[:, 2] < 0.5))
                fraction = missed / len(pixels)
                if fraction > config.get('max_missed_fraction', 0.01):
                    raise ValueError(f'{low.name}: {fraction:.2%} black/missed atlas samples; inspect cage before continuing')
                name = f'normal-{names[high]}-{slot}.png'
                image.filepath_raw = str(out / name)
                image.file_format = 'PNG'
                image.save()
                normal = mat.node_tree.nodes.new('ShaderNodeNormalMap')
                normal.space = 'TANGENT'
                normal.uv_map = low.data.uv_layers.active.name
                uv = mat.node_tree.nodes.new('ShaderNodeUVMap')
                uv.uv_map = low.data.uv_layers.active.name
                mat.node_tree.links.new(uv.outputs['UV'], node.inputs['Vector'])
                mat.node_tree.links.new(node.outputs['Color'], normal.inputs['Color'])
                mat.node_tree.links.new(normal.outputs['Normal'], bsdf.inputs['Normal'])
                row['bakes'].append({'material': mat.name, 'image': name, 'black_texels': missed,
                                     'negative_z_texels': negative_z, 'atlas_texels': len(pixels),
                                     'fallback_texels': 0})
        row['triangles'] = sum(len(p.vertices) - 2 for p in low.data.polygons)
        stats.append(row)
    # Delete reference objects, not source files; preserve the duplicate hierarchy.
    for obj in originals:
        bpy.data.objects.remove(obj, do_unlink=True)
    for obj in copies.values():
        obj.hide_render = False
        obj.hide_set(False)
    bpy.ops.object.select_all(action='DESELECT')
    for obj in copies.values():
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(out / 'plain.glb'), export_format='GLB', use_selection=True,
                              export_normals=True, export_tangents=True, export_texcoords=True,
                              export_attributes=True, export_extras=True, export_image_format='AUTO',
                              export_draco_mesh_compression_enable=False)
    # External maps stay lossless. Optional resize is explicit and reported.
    for key, src in job['maps'].items():
        dst = out / 'maps' / Path(src).name
        dst.parent.mkdir(exist_ok=True)
        if not config.get('map_size'):
            import shutil
            shutil.copyfile(src, dst)
        else:
            image = bpy.data.images.load(src, check_existing=False)
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            scale = min(1, config['map_size'] / max(w, h))
            if scale < 1:
                image.scale(max(1, round(w * scale)), max(1, round(h * scale)))
            image.filepath_raw = str(dst)
            image.file_format = 'PNG'
            image.save()
    (out / 'bake-report.json').write_text(json.dumps({'source_kind': config['source_kind'], 'extent': extent,
        'cage_extrusion': bake.cage_extrusion, 'max_ray_distance': bake.max_ray_distance,
        'meshes': stats, 'warning': 'Visual review required; negative-Z counts are diagnostic, not automatic failures. UV overlap within a material requires manual review.'}, indent=2))


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:]
    if len(args) != 1:
        raise SystemExit('Expected job.json after --')
    run(json.loads(Path(args[0]).read_text()))
