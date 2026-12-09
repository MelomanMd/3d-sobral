"""Repack converted images while retaining every original Draco/attribute byte.

Usage: python3 pack_compressed_textures.py SOURCE CONVERTED_GLB TROUSER_WEBP NEW_OUTPUT
SOURCE is already Draco-compressed. CONVERTED_GLB is its JPEG90->WebP90 image
conversion, without resizing. Only images are substituted; do not re-encode or
simplify geometry. The current corrected trouser texture is embedded unchanged.
"""
import copy
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from glb import read_glb, inventory, assert_preserved


def pack(source, converted, trousers, output):
    if output.exists():
        raise ValueError('Use a new output; refusing to overwrite a previous asset')
    doc, binary = read_glb(source)
    images, converted_binary = read_glb(converted)
    if len(doc['buffers']) != 1:
        raise ValueError('Only single-buffer GLBs supported')
    replacements = {}
    converted_images = {i['name']: i for i in images['images']}
    for image in doc['images']:
        replacement = converted_images[image['name']]
        view = images['bufferViews'][replacement['bufferView']]
        start = view.get('byteOffset', 0)
        replacements[image['bufferView']] = converted_binary[start:start + view['byteLength']]
        image['mimeType'] = replacement['mimeType']
    webp = {i for i, image in enumerate(doc['images']) if image['mimeType'] == 'image/webp'}
    for texture in doc['textures']:
        if texture.get('source') in webp:
            texture.setdefault('extensions', {})['EXT_texture_webp'] = {'source': texture.pop('source')}
    body = bytearray()
    for index, view in enumerate(doc['bufferViews']):
        start = view.get('byteOffset', 0)
        original = binary[start:start + view['byteLength']]
        data = replacements.get(index, original)
        body.extend(b'\0' * (-len(body) % 4))
        view.update(byteOffset=len(body), byteLength=len(data))
        body.extend(data)
        if index not in replacements:
            assert data == original
    image_bytes = trousers.read_bytes()
    body.extend(b'\0' * (-len(body) % 4))
    view_index = len(doc['bufferViews'])
    doc['bufferViews'].append({'buffer': 0, 'byteOffset': len(body), 'byteLength': len(image_bytes)})
    body.extend(image_bytes)
    image_index = len(doc['images'])
    doc['images'].append({'name': 'qrux-beaqon-trousers-clean', 'mimeType': 'image/webp', 'bufferView': view_index})
    material = next(m for m in doc['materials'] if m['name'] == 'trousers')
    info = material['pbrMetallicRoughness']['baseColorTexture']
    texture = copy.deepcopy(doc['textures'][info['index']])
    texture.pop('source', None)
    texture.setdefault('extensions', {})['EXT_texture_webp'] = {'source': image_index}
    info['index'] = len(doc['textures'])
    doc['textures'].append(texture)
    for key in ['extensionsUsed', 'extensionsRequired']:
        if 'EXT_texture_webp' not in doc.setdefault(key, []):
            doc[key].append('EXT_texture_webp')
    doc['buffers'][0]['byteLength'] = len(body)
    text = json.dumps(doc, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    body.extend(b'\0' * (-len(body) % 4))
    chunks = struct.pack('<II', len(text), 0x4E4F534A) + text + struct.pack('<II', len(body), 0x004E4942) + body
    output.write_bytes(struct.pack('<4sII', b'glTF', 2, 12 + len(chunks)) + chunks)
    assert_preserved(source, output)
    before, after = inventory(source), inventory(output)
    assert (before['triangles'], before['vertices']) == (after['triangles'], after['vertices'])


if __name__ == '__main__':
    pack(*(Path(p) for p in sys.argv[1:]))
