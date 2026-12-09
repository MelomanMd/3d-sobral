"""Dependency-free GLB inventory and preservation checks (no geometry decoding)."""
import hashlib
import json
import math
import struct
from pathlib import Path


def source_budget_ratio(source_triangles, current_triangles, retention):
    """Keep a source-relative floor even if seam welding removed degenerate faces."""
    if source_triangles <= 0 or current_triangles <= 0 or not 0 < retention <= 1:
        raise ValueError('Positive triangle counts and retention in (0, 1] required')
    target = math.ceil(source_triangles * retention)
    if current_triangles < target:
        raise ValueError('Topology preprocessing already fell below the requested budget')
    # Closed-manifold collapses commonly remove two triangles at a time.
    return min(1.0, (target + 2) / current_triangles)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_glb(path):
    data = Path(path).read_bytes()
    if len(data) < 20 or data[:4] != b'glTF' or struct.unpack_from('<I', data, 4)[0] != 2:
        raise ValueError(f'Not a glTF 2 GLB: {path}')
    if struct.unpack_from('<I', data, 8)[0] != len(data):
        raise ValueError('GLB length does not match header')
    size, kind = struct.unpack_from('<II', data, 12)
    if kind != 0x4E4F534A:
        raise ValueError('First GLB chunk must be JSON')
    doc = json.loads(data[20:20 + size])
    offset = 20 + size
    binary = b''
    if offset < len(data):
        size, kind = struct.unpack_from('<II', data, offset)
        if kind != 0x004E4942 or offset + 8 + size != len(data):
            raise ValueError('Invalid BIN chunk')
        binary = data[offset + 8:offset + 8 + size]
    return doc, binary


def image_size(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return struct.unpack_from('>II', data, 16)
    if data.startswith(b'\xff\xd8'):
        offset = 2
        while offset + 4 <= len(data):
            if data[offset] != 255:
                offset += 1
                continue
            marker = data[offset + 1]
            offset += 2
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                continue
            size = struct.unpack_from('>H', data, offset)[0]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack_from('>HH', data, offset + 3)
                return w, h
            if size < 2:
                break
            offset += size
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        kind = data[12:16]
        if kind == b'VP8X':
            return (1 + int.from_bytes(data[24:27], 'little'), 1 + int.from_bytes(data[27:30], 'little'))
        if kind == b'VP8 ' and data[23:26] == b'\x9d\x01\x2a':
            return tuple(x & 0x3FFF for x in struct.unpack_from('<HH', data, 26))
        if kind == b'VP8L' and data[20] == 0x2F:
            bits = int.from_bytes(data[21:25], 'little')
            return (1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF))
    return None


def texture_info(data):
    size = image_size(data)
    result = {'bytes': len(data), 'dimensions': size}
    if size:
        w, h = size
        total = 0
        while True:
            total += w * h * 4
            if w == h == 1:
                break
            w, h = max(1, w // 2), max(1, h // 2)
        result['estimated_rgba8_mip_bytes'] = total
    return result


def inventory(path):
    doc, binary = read_glb(path)
    accessors = doc.get('accessors', [])
    meshes = []
    for mesh in doc.get('meshes', []):
        primitives = []
        for p in mesh['primitives']:
            if p.get('mode', 4) != 4:
                raise ValueError('Only triangle primitives are supported')
            vertices = accessors[p['attributes']['POSITION']]['count']
            count = accessors[p['indices']]['count'] if 'indices' in p else vertices
            primitives.append({'triangles': count // 3, 'vertices': vertices,
                               'attributes': sorted(p['attributes']),
                               'material': doc.get('materials', [])[p['material']].get('name') if 'material' in p else None})
        meshes.append({'name': mesh.get('name'), 'primitives': primitives})
    images = []
    for image in doc.get('images', []):
        if 'uri' in image:
            raise ValueError('External/URI images in GLBs are not supported; package them first')
        v = doc['bufferViews'][image['bufferView']]
        start = v.get('byteOffset', 0)
        images.append({'name': image.get('name'), 'mime': image.get('mimeType'),
                       **texture_info(binary[start:start + v['byteLength']])})
    return {'file': str(Path(path).resolve()), 'sha256': sha256(path), 'bytes': Path(path).stat().st_size,
            'triangles': sum(p['triangles'] for m in meshes for p in m['primitives']),
            'vertices': sum(p['vertices'] for m in meshes for p in m['primitives']),
            'primitive_count': sum(len(m['primitives']) for m in meshes),
            'meshes': meshes, 'nodes': doc.get('nodes', []),
            'materials': [{'name': m.get('name'), 'extras': m.get('extras', {})} for m in doc.get('materials', [])],
            'images': images, 'extensions': doc.get('extensionsRequired', [])}


def repair_zero_tangents(path):
    """Localized, reported fallback on the generated plain copy only."""
    doc, _ = read_glb(path)
    blob = bytearray(Path(path).read_bytes())
    base = 28 + struct.unpack_from('<I', blob, 12)[0]
    seen = set()
    count = total = 0
    for mesh in doc.get('meshes', []):
        for p in mesh['primitives']:
            key = p['attributes'].get('TANGENT')
            if key is None or key in seen:
                continue
            seen.add(key)
            a = doc['accessors'][key]
            n = doc['accessors'][p['attributes']['NORMAL']]
            if a['componentType'] != 5126 or n['componentType'] != 5126 or 'sparse' in a or 'sparse' in n:
                raise ValueError('Tangent repair requires ordinary float accessors')
            av, nv = (doc['bufferViews'][x['bufferView']] for x in (a, n))
            for i in range(a['count']):
                total += 1
                offset = base + av.get('byteOffset', 0) + a.get('byteOffset', 0) + i * av.get('byteStride', 16)
                t = struct.unpack_from('<4f', blob, offset)
                if sum(x*x for x in t[:3]) > 1e-16:
                    continue
                normal = struct.unpack_from('<3f', blob, base + nv.get('byteOffset', 0) + n.get('byteOffset', 0) + i * nv.get('byteStride', 12))
                axis = min(range(3), key=lambda k: abs(normal[k]))
                unit = [int(k == axis) for k in range(3)]
                cross = [normal[1]*unit[2]-normal[2]*unit[1], normal[2]*unit[0]-normal[0]*unit[2], normal[0]*unit[1]-normal[1]*unit[0]]
                length = sum(x*x for x in cross) ** 0.5
                if length < 1e-8:
                    raise ValueError('Invalid normal prevents zero-tangent repair')
                struct.pack_into('<4f', blob, offset, *(x / length for x in cross), 1)
                count += 1
    if count > max(4, total * 0.001):
        raise ValueError('Widespread zero tangents require UV/geometry repair, not fallback')
    if count:
        Path(path).write_bytes(blob)
    return count


def preflight(path):
    doc, _ = read_glb(path)
    inventory(path)
    if doc.get('animations') or doc.get('skins') or any('targets' in p for m in doc.get('meshes', []) for p in m['primitives']):
        raise ValueError('Animation, skinning and morph targets require a separate preservation method')
    instances = [n['mesh'] for n in doc.get('nodes', []) if 'mesh' in n]
    if len(set(instances)) != len(instances):
        raise ValueError('Instanced meshes need a dedicated shared-geometry preservation policy')
    names = [n.get('name') for n in doc.get('nodes', [])]
    if any(not n for n in names) or len(set(names)) != len(names):
        raise ValueError('Pipeline requires unique, nonempty node names')
    mats = [m.get('name') for m in doc.get('materials', [])]
    if any(not n for n in mats) or len(set(mats)) != len(mats):
        raise ValueError('Pipeline requires unique, nonempty material names')
    allowed = {'KHR_draco_mesh_compression', 'EXT_texture_webp'}
    unsupported = set(doc.get('extensionsRequired', [])) - allowed
    if unsupported:
        raise ValueError(f'Unsupported required extensions: {sorted(unsupported)}')
    return doc


def signature(doc):
    parents = {child: doc['nodes'][i]['name'] for i, node in enumerate(doc.get('nodes', [])) for child in node.get('children', [])}
    materials = doc.get('materials', [])
    result = {}
    for i, node in enumerate(doc.get('nodes', [])):
        primitives = doc['meshes'][node['mesh']]['primitives'] if 'mesh' in node else []
        result[node['name']] = {
            'parent': parents.get(i),
            'attributes': [sorted(a for a in p['attributes'] if a != 'TANGENT') for p in primitives],
            'materials': [materials[p['material']]['name'] if 'material' in p else None for p in primitives],
        }
    return result


def local_matrix(node):
    if 'matrix' in node:
        return node['matrix']
    x, y, z, w = node.get('rotation', [0, 0, 0, 1])
    sx, sy, sz = node.get('scale', [1, 1, 1])
    tx, ty, tz = node.get('translation', [0, 0, 0])
    return [(1-2*y*y-2*z*z)*sx, (2*x*y+2*z*w)*sx, (2*x*z-2*y*w)*sx, 0,
            (2*x*y-2*z*w)*sy, (1-2*x*x-2*z*z)*sy, (2*y*z+2*x*w)*sy, 0,
            (2*x*z+2*y*w)*sz, (2*y*z-2*x*w)*sz, (1-2*x*x-2*y*y)*sz, 0,
            tx, ty, tz, 1]


def assert_preserved(source, target):
    before, _ = read_glb(source)
    after, _ = read_glb(target)
    if len(before.get('nodes', [])) != len(after.get('nodes', [])) or signature(before) != signature(after):
        raise ValueError(f'Node hierarchy, material bindings or vertex attributes changed: {target}')
    before_nodes = {n['name']: n for n in before.get('nodes', [])}
    for node in after.get('nodes', []):
        if any(abs(a-b) > 1e-5 * max(1, abs(a), abs(b)) for a, b in zip(local_matrix(before_nodes[node['name']]), local_matrix(node))):
            raise ValueError(f'Node transform changed: {node["name"]}')
    def material_properties(doc):
        return {m['name']: {'role': m.get('extras', {}).get('sobralRole'),
                            'alphaMode': m.get('alphaMode', 'OPAQUE'),
                            'alphaCutoff': m.get('alphaCutoff', 0.5),
                            'doubleSided': m.get('doubleSided', False)} for m in doc.get('materials', [])}
    if material_properties(before) != material_properties(after):
        raise ValueError(f'Material roles/alpha/double-sided properties changed: {target}')
