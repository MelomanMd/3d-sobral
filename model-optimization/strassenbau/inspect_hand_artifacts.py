"""Read-only component inventory and optional hand closeups for a static GLB.

Blender: --python model-optimization/strassenbau/inspect_hand_artifacts.py --
  --source INPUT.glb --output REPORT_DIRECTORY [--render]
Virtual seam welding is for analysis only; no geometry or source file is changed.
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import bpy
from mathutils import Vector


def components(obj, tolerance=1e-6):
    mesh = obj.data
    parent = list(range(len(mesh.vertices)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[b] = a
    positions = {}
    for vertex in mesh.vertices:
        key = tuple(round(x / tolerance) for x in vertex.co)
        if key in positions:
            union(vertex.index, positions[key])
        else:
            positions[key] = vertex.index
    for edge in mesh.edges:
        union(*edge.vertices)
    groups = defaultdict(list)
    for face in mesh.polygons:
        groups[find(face.vertices[0])].append(face.index)
    return sorted(groups.values(), key=len, reverse=True)


def describe(obj, faces):
    ids = {i for f in faces for i in obj.data.polygons[f].vertices}
    points = [obj.matrix_world @ obj.data.vertices[i].co for i in ids]
    minimum = Vector(tuple(min(v[i] for v in points) for i in range(3)))
    maximum = Vector(tuple(max(v[i] for v in points) for i in range(3)))
    return {'faces': len(faces), 'triangles': sum(len(obj.data.polygons[f].vertices)-2 for f in faces),
            'min': list(minimum), 'max': list(maximum), 'center': list((minimum+maximum)/2),
            'extent': list(maximum-minimum), 'face_indices': faces}


def render_hand(center, output, label, span=0.19):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.film_transparent = False
    scene.world = scene.world or bpy.data.worlds.new('Inspection world')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs[0].default_value = (0.16, 0.16, 0.16, 1)
    scene.world.node_tree.nodes['Background'].inputs[1].default_value = 0.8
    for view, offset in [('front', (0, -2, 0.2)), ('back', (0, 2, 0.2)), ('outer', (2 if center.x > 0 else -2, -0.4, 0.1))]:
        data = bpy.data.cameras.new('Hand inspection')
        camera = bpy.data.objects.new('Hand inspection', data)
        scene.collection.objects.link(camera)
        camera.location = center + Vector(offset)
        camera.rotation_euler = (center-camera.location).to_track_quat('-Z', 'Y').to_euler()
        data.type = 'ORTHO'; data.ortho_scale = span
        scene.camera = camera
        scene.render.filepath = str(output / f'{label}-{view}.png')
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(camera, do_unlink=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--render', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    args.output.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(args.source.resolve()))
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    hands = next(o for o in meshes if o.name == 'Worker_neutral_hands')
    hand_groups = [describe(hands, f) for f in components(hands)]
    centers = [Vector(g['center']) for g in hand_groups[:2]]
    report = {}
    for obj in meshes:
        rows = [describe(obj, f) for f in components(obj)]
        for row in rows:
            row['hand_center_distance'] = min((Vector(row['center'])-c).length for c in centers)
        report[obj.name] = {'component_count': len(rows), 'components': rows}
    (args.output/'components.json').write_text(json.dumps(report, indent=2))
    print('HAND COMPONENTS', [(g['triangles'], g['center'], g['extent']) for g in hand_groups[:10]], flush=True)
    for name, data in report.items():
        nearby = [(i, r['triangles'], r['center'], r['extent']) for i, r in enumerate(data['components']) if r['hand_center_distance'] < 0.14]
        print(name, data['component_count'], 'NEAR HANDS', nearby[:80], flush=True)
    if args.render:
        for i, center in enumerate(centers):
            render_hand(center, args.output, f'hand-{i}')


if __name__ == '__main__':
    main()
