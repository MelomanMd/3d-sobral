"""Garment pipeline, check: render the look for the comparison sheet.

Runs after paint_zones.py in the same Blender call (it needs the ZonePaint
materials) and renders front / left / back / right for every palette into
qa-shots/<look>/, plus qa-shots/<look>/compare.html: the renders next to
the product photos on sobral.ch (hot-linked, nothing is downloaded).

    blender -b assets-src/strassenbau-v2/strassenbau.blend \
        --python scripts/garments/paint_zones.py \
        --python scripts/garments/render_sheet.py -- strassenbau

Open http://localhost:5173/qa-shots/strassenbau/compare.html (npm run dev).
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:]
LOOK = argv[0]
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'qa-shots', LOOK)
REFS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'refs', f'{LOOK}.json')
TAPE = '#A9AAA6'
VIEWS = (('front', 0), ('left', 90), ('back', 180), ('right', 270))
RES = (520, 900)

refs = json.load(open(REFS))
os.makedirs(OUT, exist_ok=True)


def lin(hex_):
    out = []
    for i in (1, 3, 5):
        c = int(hex_[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


sc = bpy.context.scene
for o in bpy.data.objects:
    if o.type == 'MESH' and (o.name.endswith('_scan') or o.name.endswith('_slot')):
        o.hide_render = True
meshes = [o for o in bpy.data.objects if o.type == 'MESH' and not o.hide_render]
zmin = min((o.matrix_world @ Vector(c)).z for o in meshes for c in o.bound_box)
zmax = max((o.matrix_world @ Vector(c)).z for o in meshes for c in o.bound_box)
centre = Vector((0, 0, (zmin + zmax) / 2))
height = zmax - zmin

cam = bpy.data.objects.new('sheet_cam', bpy.data.cameras.new('sheet_cam'))
sc.collection.objects.link(cam)
cam.data.type = 'ORTHO'
cam.data.ortho_scale = height * 1.08
sc.camera = cam
sc.world = sc.world or bpy.data.worlds.new('w')
sc.world.use_nodes = True
bg = sc.world.node_tree.nodes.get('Background')
if bg:
    bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = 1.0
eng = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
sc.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in eng else 'BLENDER_EEVEE'
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.film_transparent = False
sc.view_settings.view_transform = 'Standard'
sc.render.image_settings.file_format = 'JPEG'
sc.render.image_settings.quality = 90

mats = [m for m in bpy.data.materials if m.name.startswith('ZonePaint_')]
shots = {}
for pal in refs['palettes']:
    for m in mats:
        N = m.node_tree.nodes
        N['PRIMARY'].outputs[0].default_value = lin(pal['primary'])
        N['SECONDARY'].outputs[0].default_value = lin(pal['secondary'])
        N['TAPE'].outputs[0].default_value = lin(TAPE)
    key = pal['name'].replace(' / ', '-').replace(' ', '').lower()
    for view, ang in VIEWS:
        a = math.radians(ang)
        cam.location = centre + Vector((math.sin(a) * 5, -math.cos(a) * 5, 0))
        cam.rotation_euler = (centre - cam.location).to_track_quat('-Z', 'Y').to_euler()
        name = f'{key}-{view}.jpg'
        sc.render.filepath = os.path.join(OUT, name)
        bpy.ops.render.render(write_still=True)
        shots.setdefault(pal['name'], []).append(name)
    print('SHEET', pal['name'])

rows = []
for pal in refs['palettes']:
    imgs = ''.join(f'<img src="{n}" title="{n}">' for n in shots[pal['name']])
    photos = ''.join(f'<img src="{u}" loading="lazy">' for u in pal.get('photos', []))
    rows.append(f'<section><h2>{pal["name"]} <small>{pal["primary"]} / {pal["secondary"]}</small></h2>'
                f'<div class="row"><div class="col"><h3>3D</h3>{imgs}</div>'
                f'<div class="col"><h3>sobral.ch</h3>{photos}</div></div></section>')
html = f"""<!DOCTYPE html><meta charset="utf-8"><title>{LOOK}: 3D vs sobral.ch</title>
<style>body{{font:14px system-ui;margin:16px;background:#f4f4f4}}h2 small{{color:#888;font-weight:400}}
.row{{display:flex;gap:16px}}.col{{flex:1;background:#fff;padding:8px}}.col img{{height:300px;margin:2px;background:#fff;object-fit:contain}}
.links a{{margin-right:12px}}</style>
<h1>{LOOK}: 3D vs sobral.ch</h1><p class="links">{''.join(f'<a href="{p["url"]}">{p["name"]}</a>' for p in refs['products'])}</p>
{''.join(rows)}"""
open(os.path.join(OUT, 'compare.html'), 'w').write(html)
print('SHEET WROTE', os.path.join(OUT, 'compare.html'))
