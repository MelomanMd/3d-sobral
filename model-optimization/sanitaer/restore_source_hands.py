"""Put the Sanitaer scan's own hand photo back on the v3 hands.

The v3 GLBs keep the source scan's hand geometry (Worker_neutral_hands, the
same 22778 vertices as the first import of ~/Downloads/sanitaer_web.glb), but
their base colour was replaced by a retouched `sanitaer-v3-hands-clean`
texture. This writes a byte copy of a v3 GLB whose hands base colour image is
the source photo again, taken unchanged from the first committed import
(git 5a2533e, public/models/sobral-scan-sanitaer.glb). Nothing else changes.

Usage:
  python3 model-optimization/sanitaer/restore_source_hands.py \
    public/models/sobral-scan-sanitaer-v3.glb public/models/sobral-scan-sanitaer-v3-source-hands.glb
"""
import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE_COMMIT = '5a2533e'
SOURCE_PATH = 'public/models/sobral-scan-sanitaer.glb'


def read_glb(data: bytes):
    json_len = struct.unpack('<I', data[12:16])[0]
    doc = json.loads(data[20:20 + json_len])
    bin_start = 20 + json_len + 8
    bin_len = struct.unpack('<I', data[20 + json_len:24 + json_len])[0]
    return doc, bytearray(data[bin_start:bin_start + bin_len])


def write_glb(path: Path, doc, binary: bytearray):
    binary.extend(b'\0' * (-len(binary) % 4))
    doc['buffers'][0]['byteLength'] = len(binary)
    raw = json.dumps(doc, separators=(',', ':')).encode()
    raw += b' ' * (-len(raw) % 4)
    total = 12 + 8 + len(raw) + 8 + len(binary)
    path.write_bytes(struct.pack('<III', 0x46546C67, 2, total) + struct.pack('<II', len(raw), 0x4E4F534A) + raw
                     + struct.pack('<II', len(binary), 0x004E4942) + bytes(binary))


def hands_base_image(doc):
    node = next(n for n in doc['nodes'] if n.get('name') == 'Worker_neutral_hands')
    prim = doc['meshes'][node['mesh']]['primitives'][0]
    mat = doc['materials'][prim['material']]
    return doc['textures'][mat['pbrMetallicRoughness']['baseColorTexture']['index']]['source'], prim


def main():
    target, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if out.exists() or out == target:
        raise SystemExit(f'refusing to overwrite {out}')
    source = subprocess.run(['git', 'show', f'{SOURCE_COMMIT}:{SOURCE_PATH}'], cwd=ROOT, check=True,
                            capture_output=True).stdout
    sdoc, sbin = read_glb(source)
    tdoc, tbin = read_glb(target.read_bytes())
    s_img, s_prim = hands_base_image(sdoc)
    t_img, t_prim = hands_base_image(tdoc)
    count = lambda d, p: d['accessors'][p['attributes']['POSITION']]['count']
    if count(sdoc, s_prim) != count(tdoc, t_prim):
        raise SystemExit('hand geometry differs from the source import; UVs would not match')
    view = sdoc['bufferViews'][sdoc['images'][s_img]['bufferView']]
    photo = sbin[view.get('byteOffset', 0):view.get('byteOffset', 0) + view['byteLength']]
    # new image (the retouched one may be shared): appended, hands texture points at it
    tbin.extend(b'\0' * (-len(tbin) % 4))
    tdoc['bufferViews'].append({'buffer': 0, 'byteOffset': len(tbin), 'byteLength': len(photo)})
    tbin.extend(photo)
    tdoc['images'].append({'bufferView': len(tdoc['bufferViews']) - 1, 'mimeType': sdoc['images'][s_img]['mimeType'],
                           'name': 'sanitaer-hands-source'})
    mat = tdoc['materials'][t_prim['material']]
    old_tex = tdoc['textures'][mat['pbrMetallicRoughness']['baseColorTexture']['index']]
    tdoc['textures'].append({**old_tex, 'source': len(tdoc['images']) - 1})
    mat['pbrMetallicRoughness']['baseColorTexture']['index'] = len(tdoc['textures']) - 1
    write_glb(out, tdoc, tbin)
    print(f'wrote {out} ({len(photo)} byte source hand photo)')


if __name__ == '__main__':
    main()
