"""Author simple JUSTUS side inserts on the intact pre-v3 Schreiner scans.

Run with Blender --background --python scripts/garments/build_schreiner_side_panels.py.
Sources are immutable. Outputs use new names, plus an ignored Blender scene/report.
Only the vest material partition changes: no vertex displacement, surface removal,
smoothing, remeshing, decimation, overlay shells, or changes to the hoodie.
Triangles crossing the straight panel/taper boundaries are split in-place; UVs and
corner normals are interpolated. This avoids both jagged edges and z-fighting.
"""
import hashlib
import json
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / 'public/models'
RUN = ROOT / 'model-sources/optimization-runs/schreiner-tapered-side-panels'
# Blender world metres: narrow side strips below the chest yoke, above the hem.
TOP = 0.52
BOTTOM = 0.10
SIDE_X = 0.145
TAPER = 0.04
# The lower third narrows toward the outside seam, making triangular tips
# on the front/back. Both rules are planar; no extra shell or surface movement.
TAPER_START = 0.27
TIP_SLOPE = 0.22
EPS = 1e-9


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def solid_material(name, srgb, role):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    # Blender node values are linear, while product color values are sRGB.
    linear = tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in srgb)
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*linear, 1)
    shader.inputs['Roughness'].default_value = 0.88
    shader.inputs['Metallic'].default_value = 0
    mat.diffuse_color = (*linear, 1)
    mat['sobralRole'] = role
    mat.use_backface_culling = False
    return mat


def interpolate(a, b, t):
    return tuple(x.lerp(y, t) for x, y in zip(a, b))


def split_polygon(poly, distance):
    ds = [distance(v[0]) for v in poly]
    if min(ds) >= -EPS or max(ds) <= EPS:
        return [poly]
    halves = []
    for sign in (1, -1):
        out = []
        for i, a in enumerate(poly):
            b = poly[(i + 1) % len(poly)]
            da, db = ds[i] * sign, ds[(i + 1) % len(poly)] * sign
            if da >= -EPS:
                out.append(a)
            if (da > EPS and db < -EPS) or (da < -EPS and db > EPS):
                out.append(interpolate(a, b, da / (da - db)))
        if len(out) >= 3:
            halves.append(out)
    return halves


def partition(vest):
    old = vest.data
    uv_count = len(old.uv_layers)
    old.calc_loop_triangles()
    corners = old.corner_normals
    mw = vest.matrix_world
    # Distances operate in the object's local space, evaluated in world metres.
    world = lambda p: mw @ p
    planes = [lambda p: world(p).z - TOP, lambda p: world(p).z - BOTTOM]
    for side in (1, -1):
        planes.append(lambda p, s=side: s * world(p).x - SIDE_X - TAPER * (TOP - world(p).z))
        planes.append(lambda p, s=side: s * world(p).x - SIDE_X - TAPER * (TOP - world(p).z)
                      - TIP_SLOPE * (TAPER_START - world(p).z))
    vertices, faces, face_materials, loop_data = [], [], [], []
    lookup = {}
    source_area = sum(t.area for t in old.loop_triangles)
    for tri in old.loop_triangles:
        poly = []
        for li in tri.loops:
            loop = old.loops[li]
            poly.append((old.vertices[loop.vertex_index].co.copy(), corners[li].vector.copy(),
                         *(layer.data[li].uv.copy() for layer in old.uv_layers)))
        pieces = [poly]
        for plane in planes:
            pieces = [part for piece in pieces for part in split_polygon(piece, plane)]
        for piece in pieces:
            center = sum((world(v[0]) for v in piece), Vector()) / len(piece)
            inner_edge = SIDE_X + TAPER * (TOP - center.z)
            tip_edge = inner_edge + TIP_SLOPE * (TAPER_START - center.z)
            accent = BOTTOM + EPS < center.z < TOP - EPS and abs(center.x) > max(inner_edge, tip_edge)
            for i in range(1, len(piece) - 1):
                triangle = [piece[0], piece[i], piece[i + 1]]
                if (triangle[1][0] - triangle[0][0]).cross(triangle[2][0] - triangle[0][0]).length < 1e-14:
                    continue
                indices = []
                for data in triangle:
                    key = tuple(round(v, 10) for v in data[0])
                    if key not in lookup:
                        lookup[key] = len(vertices)
                        vertices.append(tuple(data[0]))
                    indices.append(lookup[key])
                faces.append(indices)
                face_materials.append(1 if accent else 0)
                loop_data.extend(triangle)
    mesh = bpy.data.meshes.new('Schreiner_intact_vest_simple_panels')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for material in old.materials:
        if material.name == 'fabric_primary':
            material.name = 'original_vest_material_unused'
    mesh.materials.append(solid_material('vest_body_fixed_black', (0.075, 0.075, 0.075), 'vest_body_fixed'))
    mesh.materials.append(solid_material('fabric_primary', (0.722, 0.608, 0.447), 'fabric_primary'))
    for face, material in zip(mesh.polygons, face_materials):
        face.material_index = material
        face.use_smooth = True
    for i in range(uv_count):
        layer = mesh.uv_layers.new(name=old.uv_layers[i].name)
        layer.data.foreach_set('uv', [c for data in loop_data for c in data[2 + i]])
    mesh.normals_split_custom_set([tuple(data[1].normalized()) for data in loop_data])
    mesh.calc_loop_triangles()
    area = sum(t.area for t in mesh.loop_triangles)
    assert abs(area - source_area) / source_area < 1e-6, 'Surface area changed'
    vest.data = mesh
    # glTF splits material regions into primitives. Keep decal projection across
    # this one continuous surface rather than clipping prints at a color seam.
    vest['sobralDecalSurface'] = 'schreiner_vest'
    return {'source_triangles': len(old.loop_triangles), 'output_triangles': len(mesh.loop_triangles),
            'accent_triangles': sum(face_materials), 'source_area': source_area, 'output_area': area,
            'uv_layers': uv_count}


def main():
    RUN.mkdir(parents=True, exist_ok=True)
    report = {'panel_definition': {'top': TOP, 'bottom': BOTTOM, 'side_x': SIDE_X, 'taper': TAPER,
                                   'taper_start': TAPER_START, 'tip_slope': TIP_SLOPE}, 'variants': []}
    for mobile in (False, True):
        suffix = '-mobile' if mobile else ''
        source = MODELS / f'sobral-scan-schreiner{suffix}.glb'
        output = MODELS / f'sobral-scan-schreiner-tapered-panels{suffix}.glb'
        source_hash = digest(source)
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False)
        # Remove orphan datablocks so imported material names stay exact.
        for material in list(bpy.data.materials):
            bpy.data.materials.remove(material)
        bpy.ops.import_scene.gltf(filepath=str(source))
        vest = bpy.data.objects['Worker_fabric_primary']
        untouched = {o.name: (len(o.data.vertices), len(o.data.polygons))
                     for o in bpy.context.scene.objects if o.type == 'MESH' and o != vest}
        stats = partition(vest)
        for name, counts in untouched.items():
            obj = bpy.data.objects[name]
            assert counts == (len(obj.data.vertices), len(obj.data.polygons))
        bpy.ops.wm.save_as_mainfile(filepath=str(RUN / f'schreiner-tapered-panels{suffix}.blend'))
        bpy.ops.export_scene.gltf(filepath=str(output), export_format='GLB', export_extras=True,
                                 export_yup=True, export_normals=True, export_texcoords=True,
                                 export_image_format='AUTO', export_draco_mesh_compression_enable=True,
                                 export_draco_position_quantization=18, export_draco_normal_quantization=12,
                                 export_draco_texcoord_quantization=16)
        assert digest(source) == source_hash
        report['variants'].append({'source': str(source.relative_to(ROOT)), 'source_sha256': source_hash,
                                   'output': str(output.relative_to(ROOT)), 'output_bytes': output.stat().st_size,
                                   'untouched_meshes': untouched, **stats})
    (RUN / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
