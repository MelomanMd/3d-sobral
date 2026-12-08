"""Garment pipeline, optional: touch up the zone map by hand in Blender
(author_zones.py writes it; this opens it for Texture Paint).

Opens the look's .blend from build_garments.py ready for Texture Paint:

  * the zone map <look>-zones.png (made from <look>-guess.png the first
    time) is the paint canvas, on the PaintUV layout of the garment shells;
  * the viewport shows the garments recoloured as on the site (palette
    below), so a wrong zone is seen at once;
  * the Zones palette has the four colours to paint with:
        red   (1,0,0)  primary fabric
        green (0,1,0)  reflective tape
        blue  (0,0,1)  secondary panel (navy / black)
        black (0,0,0)  keep the scan photo (prints, labels)
  * the node 'Photo' (Value, 0..1) in each garment material fades to the
    scan photo, as a tracing reference.

Run (GUI):
    blender assets-src/strassenbau-v2/strassenbau.blend --python scripts/garments/paint_zones.py -- strassenbau

Then paint (Texture Paint mode, hard brush), and save the image:
Image Editor > Image > Save (Alt+S). build_web.py reads <look>-zones.png.
"""
import os
import shutil
import sys

import bpy

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
LOOK = argv[0] if argv else os.path.splitext(os.path.basename(bpy.data.filepath))[0]
DIR = os.path.dirname(bpy.data.filepath)
GARMENTS = ('Worker_fabric_primary', 'Worker_trousers')
PRIMARY, SECONDARY, TAPE = '#E4F21C', '#1E2740', '#A9AAA6'   # Leuchtgelb / Marineblau
SHADE_SCALE = 1.25


def lin(hex_):
    out = []
    for i in (1, 3, 5):
        c = int(hex_[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def load(name, non_color):
    path = os.path.join(DIR, f'{LOOK}-{name}.png')
    img = bpy.data.images.load(path, check_existing=True)
    if non_color:
        img.colorspace_settings.name = 'Non-Color'
    return img


zones_path = os.path.join(DIR, f'{LOOK}-zones.png')
if not os.path.exists(zones_path):
    shutil.copyfile(os.path.join(DIR, f'{LOOK}-guess.png'), zones_path)
zones = load('zones', True)
photo = load('photo', False)
shade = load('shade', True)


def material(name):
    mat = bpy.data.materials.get(f'ZonePaint_{name}') or bpy.data.materials.new(f'ZonePaint_{name}')
    mat.use_nodes = True
    nt = mat.node_tree; N, L = nt.nodes, nt.links
    N.clear()

    def node(t, x, y, **kw):
        n = N.new(t); n.location = (x, y)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    uvm = node('ShaderNodeUVMap', -1400, 0, uv_map='PaintUV')
    zt = node('ShaderNodeTexImage', -1150, 250, image=zones, interpolation='Closest', name='ZONES', label='Zones (paint here)')
    pt = node('ShaderNodeTexImage', -1150, -50, image=photo, name='PHOTO')
    st = node('ShaderNodeTexImage', -1150, -350, image=shade)
    for t in (zt, pt, st):
        L.new(uvm.outputs[0], t.inputs[0])
    sep = node('ShaderNodeSeparateColor', -850, 250); L.new(zt.outputs['Color'], sep.inputs[0])
    sh = node('ShaderNodeMath', -850, -350, operation='MULTIPLY'); L.new(st.outputs['Color'], sh.inputs[0]); sh.inputs[1].default_value = SHADE_SCALE

    def tinted(col, fac, x, y, key):
        rgb = node('ShaderNodeRGB', x - 200, y, name=key, label=key.title()); rgb.outputs[0].default_value = col
        m1 = node('ShaderNodeMath', x - 200, y - 150, operation='MULTIPLY'); L.new(fac, m1.inputs[0]); L.new(sh.outputs[0], m1.inputs[1])
        v = node('ShaderNodeVectorMath', x, y, operation='SCALE'); L.new(rgb.outputs[0], v.inputs[0]); L.new(m1.outputs[0], v.inputs['Scale'])
        return v.outputs[0]

    def add(a, b, x, y):
        v = node('ShaderNodeVectorMath', x, y, operation='ADD'); L.new(a, v.inputs[0]); L.new(b, v.inputs[1])
        return v.outputs[0]

    c = tinted(lin(PRIMARY), sep.outputs[0], -400, 500, 'PRIMARY')
    c = add(c, tinted(lin(TAPE), sep.outputs[1], -400, 250, 'TAPE'), -150, 400)
    c = add(c, tinted(lin(SECONDARY), sep.outputs[2], -400, 0, 'SECONDARY'), 50, 300)
    # keep = 1 - R - G - B shows the photo
    s1 = node('ShaderNodeMath', -600, -150, operation='ADD'); L.new(sep.outputs[0], s1.inputs[0]); L.new(sep.outputs[1], s1.inputs[1])
    s2 = node('ShaderNodeMath', -450, -150, operation='ADD'); L.new(s1.outputs[0], s2.inputs[0]); L.new(sep.outputs[2], s2.inputs[1])
    kp = node('ShaderNodeMath', -300, -150, operation='SUBTRACT', use_clamp=True); kp.inputs[0].default_value = 1.0; L.new(s2.outputs[0], kp.inputs[1])
    kv = node('ShaderNodeVectorMath', -100, -100, operation='SCALE'); L.new(pt.outputs['Color'], kv.inputs[0]); L.new(kp.outputs[0], kv.inputs['Scale'])
    c = add(c, kv.outputs[0], 250, 200)
    fade = node('ShaderNodeValue', 250, -150, name='Photo', label='Photo (0 = zones, 1 = scan photo)')
    fade.outputs[0].default_value = 0.0
    mix = node('ShaderNodeMix', 450, 150, data_type='RGBA')
    L.new(fade.outputs[0], mix.inputs['Factor']); L.new(c, mix.inputs[6]); L.new(pt.outputs['Color'], mix.inputs[7])
    em = node('ShaderNodeEmission', 650, 150); L.new(mix.outputs[2], em.inputs['Color'])
    out = node('ShaderNodeOutputMaterial', 850, 150); L.new(em.outputs[0], out.inputs['Surface'])
    N.active = zt
    return mat


for name in GARMENTS:
    o = bpy.data.objects.get(name)
    if o is None:
        continue
    o.data.materials.clear(); o.data.materials.append(material(name))
    o.data.uv_layers.active = o.data.uv_layers['PaintUV']

pal = bpy.data.palettes.get('Zones') or bpy.data.palettes.new('Zones')
pal.colors.clear()
for col in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 0, 0)):
    pc = pal.colors.new(); pc.color = col

ts = bpy.context.scene.tool_settings
ip = ts.image_paint
ip.mode = 'IMAGE'
ip.canvas = zones
ip.palette = pal
ip.seam_bleed = 4
ups = getattr(ip, 'unified_paint_settings', None) or getattr(ts, 'unified_paint_settings', None)
if ups is not None:          # Blender 5 keeps it per paint mode
    ups.use_unified_color = True
    ups.color = (0, 0, 1)
try:
    b = ip.brush
    if b is not None:
        b.curve_preset = 'CONSTANT'
        b.strength = 1.0
        b.blend = 'MIX'
except Exception as e:  # brushes are assets in recent Blender: settings stay manual
    print('brush setup skipped:', e)

# viewport: material colours, garments active
for scr in bpy.data.screens:
    for area in scr.areas:
        if area.type == 'VIEW_3D':
            area.spaces[0].shading.type = 'MATERIAL'
first = next((bpy.data.objects[n] for n in GARMENTS if n in bpy.data.objects), None)
if first is not None and bpy.context.window is not None:
    for x in bpy.context.selected_objects:
        x.select_set(False)
    for n in GARMENTS:
        if n in bpy.data.objects:
            bpy.data.objects[n].select_set(True)
    bpy.context.view_layer.objects.active = first
print(f'PAINT READY {LOOK}: canvas {zones.filepath}')
