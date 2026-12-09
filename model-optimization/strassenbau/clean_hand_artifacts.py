"""Remove small detached scan fragments near the hands, not the hands themselves.

Always writes a new GLB/blend pair. Inspect the report and matched closeups.
Uses virtual seam connectivity from inspect_hand_artifacts; no global welding,
remeshing, decimation, hole filling or material reassignment is performed.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspect_hand_artifacts import components, describe


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean(source, output, max_triangles=300, padding=0.02):
    source = source.resolve()
    output = output.resolve()
    stem = source.stem + '-clean-hands'
    glb = output / f'{stem}.glb'
    blend = output / f'{stem}.blend'
    if glb.exists() or blend.exists() or source in (glb, blend):
        raise ValueError('Choose new output files; refusing to overwrite an input or prior result')
    before_hash = digest(source)
    output.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))
    bpy.context.view_layer.update()
    meshes = {o.name: o for o in bpy.context.scene.objects if o.type == 'MESH'}
    required = {'Worker_neutral_hands', 'Worker_torso', 'Worker_fabric_primary', 'Worker_trousers', 'Worker_neutral'}
    if not required.issubset(meshes):
        raise ValueError('Expected a region-repaired Strassenbau/QRUX scan, including separate Worker_torso')
    hands = meshes['Worker_neutral_hands']
    hand_components = [describe(hands, c) for c in components(hands)[:2]]
    if len(hand_components) != 2 or any(c['triangles'] < 1000 for c in hand_components):
        raise ValueError('Could not identify two substantial hand surfaces')
    bounds = [(Vector(c['min'])-Vector((padding,)*3), Vector(c['max'])+Vector((padding,)*3)) for c in hand_components]
    before = {name: sum(len(f.vertices)-2 for f in o.data.polygons) for name, o in meshes.items()}
    selected = {}
    # Main garment surfaces, hands, torso, helmet and boots are never candidates.
    for name in ['Worker_neutral', 'Worker_fabric_primary', 'Worker_trousers']:
        obj = meshes[name]
        candidates = []
        for rank, faces in enumerate(components(obj)):
            if rank == 0:
                continue
            row = describe(obj, faces)
            if row['triangles'] > max_triangles:
                continue
            points = [obj.matrix_world @ obj.data.vertices[i].co for f in faces for i in obj.data.polygons[f].vertices]
            # A whole fragment must be confined to one hand neighborhood.
            if not any(all(all(lo[i] <= p[i] <= hi[i] for i in range(3)) for p in points) for lo, hi in bounds):
                continue
            row['component_rank'] = rank
            candidates.append(row)
        selected[name] = candidates
        doomed = {i for row in candidates for i in row['face_indices']}
        if not doomed:
            continue
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        normal_layer = bm.loops.layers.float_vector.new('_cleanup_original_normal')
        for face in bm.faces:
            original = obj.data.polygons[face.index]
            normals = {obj.data.loops[i].vertex_index: obj.data.corner_normals[i].vector.copy() for i in original.loop_indices}
            for loop in face.loops:
                loop[normal_layer] = normals[loop.vert.index]
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in sorted(doomed)], context='FACES')
        # Remove vertices/edges made unused by face deletion; no surviving face changes.
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context='VERTS')
        bm.to_mesh(obj.data)
        bm.free()
        attribute = obj.data.attributes['_cleanup_original_normal']
        obj.data.normals_split_custom_set([tuple(v.vector) for v in attribute.data])
        obj.data.attributes.remove(attribute)
        obj.data.update()
    after = {name: sum(len(f.vertices)-2 for f in o.data.polygons) for name, o in meshes.items()}
    for name in meshes:
        removed = sum(c['triangles'] for c in selected.get(name, []))
        if before[name]-after[name] != removed:
            raise RuntimeError(f'Unexpected geometry change in {name}')
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format='GLB', use_selection=True,
        export_normals=True, export_tangents=True, export_attributes=True, export_extras=True,
        export_image_format='AUTO', export_draco_mesh_compression_enable=True,
        export_draco_position_quantization=14, export_draco_normal_quantization=12,
        export_draco_texcoord_quantization=16)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    if digest(source) != before_hash:
        raise RuntimeError('Original source hash changed')
    report = {'source': str(source), 'source_sha256': before_hash, 'source_unchanged': True,
        'glb': str(glb), 'blend': str(blend), 'before': before, 'after': after,
        'removed_triangles': sum(before.values())-sum(after.values()), 'removed_components': selected,
        'selection': {'max_component_triangles': max_triangles, 'hand_bounds_padding': padding},
        'limitations': 'Only disconnected scan fragments in the hand neighborhoods were removed; attached surface defects and baked-in texture marks are not repaired.'}
    (output/'cleanup-report.json').write_text(json.dumps(report, indent=2))
    print('CLEANUP', json.dumps({k:v for k,v in report.items() if k != 'removed_components'}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    clean(args.source, args.output)
