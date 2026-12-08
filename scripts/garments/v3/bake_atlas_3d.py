"""Bake exact 3D world position (X, Y, Z), surface normal (NX, NY, NZ), and chart mask
on the 2048x2048 'PaintUV' atlas from <look>-v3.blend.

Why 2048x2048 float32 -> float16 npz?
- 3D world position & normal vary smoothly over curved shells (~0.4mm/texel at 2048).
- Upsampling bilinearly to 4096x4096 in numpy gives sub-millimeter 3D coords for every
  4K pixel with Cycles UV margin dilation (24px) across all seams automatically!

Usage:
    blender -b assets-src/<look>-v3/<look>-v3.blend \
        --python scripts/garments/v3/bake_atlas_3d.py
"""
import os
import sys
import time
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v3_common import ROOT  # noqa: E402
LOOK = (sys.argv[sys.argv.index('--') + 1:] or ['strassenbau'])[0] if '--' in sys.argv else 'strassenbau'
V3_DIR = os.path.join(ROOT, 'assets-src', f'{LOOK}-v3')
RES = 2048

# Normalize bounds for Cycles float emit bake (safe linear encoding)
POS_MIN = np.array([-1.0, -1.0, -1.5], dtype=np.float32)
POS_SPAN = np.array([2.0, 2.0, 3.0], dtype=np.float32)  # maps [-1..1, -1..1, -1.5..1.5] -> [0..1]


def make_bake_mat(name, mode):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    geom = nt.nodes.new('ShaderNodeNewGeometry')
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    emit = nt.nodes.new('ShaderNodeEmission')

    if mode == 'POS':
        # (Position - POS_MIN) / POS_SPAN
        sub = nt.nodes.new('ShaderNodeVectorMath')
        sub.operation = 'SUBTRACT'
        sub.inputs[1].default_value = tuple(POS_MIN)
        div = nt.nodes.new('ShaderNodeVectorMath')
        div.operation = 'DIVIDE'
        div.inputs[1].default_value = tuple(POS_SPAN)
        nt.links.new(geom.outputs['Position'], sub.inputs[0])
        nt.links.new(sub.outputs['Vector'], div.inputs[0])
        nt.links.new(div.outputs['Vector'], emit.inputs['Color'])
    elif mode == 'NRM':
        # (Normal + 1) * 0.5
        add = nt.nodes.new('ShaderNodeVectorMath')
        add.operation = 'ADD'
        add.inputs[1].default_value = (1.0, 1.0, 1.0)
        mul = nt.nodes.new('ShaderNodeVectorMath')
        mul.operation = 'SCALE'
        mul.inputs['Scale'].default_value = 0.5
        nt.links.new(geom.outputs['Normal'], add.inputs[0])
        nt.links.new(add.outputs['Vector'], mul.inputs[0])
        nt.links.new(mul.outputs['Vector'], emit.inputs['Color'])

    nt.links.new(emit.outputs['Emission'], out.inputs['Surface'])
    return mat


def bake_pass(objs, img_name, mode):
    mat = make_bake_mat(f'_Bake_{mode}', mode)
    img = bpy.data.images.new(img_name, width=RES, height=RES, alpha=True, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    tex_node = mat.node_tree.nodes.new('ShaderNodeTexImage')
    tex_node.image = img
    mat.node_tree.nodes.active = tex_node

    orig_mats = {}
    for o in objs:
        orig_mats[o.name] = list(o.data.materials)
        o.data.materials.clear()
        o.data.materials.append(mat)
        uvl = o.data.uv_layers.get('PaintUV')
        if uvl:
            o.data.uv_layers.active = uvl
            uvl.active_render = True

    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 20
    scene.render.bake.margin_type = 'EXTEND'

    for o in bpy.data.objects:
        o.select_set(False)
    for i, o in enumerate(objs):
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        scene.render.bake.use_clear = (i == 0)
        bpy.ops.object.bake(type='EMIT')
        o.select_set(False)

    # Read float buffer -> numpy (flip Y so row 0 = top of image, matching PIL!)
    arr = np.empty(RES * RES * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape((RES, RES, 4))[::-1, :, :].copy()

    for o in objs:
        o.data.materials.clear()
        for m in orig_mats[o.name]:
            o.data.materials.append(m)
    return arr


def main():
    t0 = time.time()
    objs = [bpy.data.objects['Worker_fabric_primary'], bpy.data.objects['Worker_trousers']]
    # Hide everything else just in case
    for o in bpy.data.objects:
        o.hide_render = o not in objs

    pos_rgba = bake_pass(objs, '_BakePos32', 'POS')
    nrm_rgba = bake_pass(objs, '_BakeNrm32', 'NRM')

    pos = pos_rgba[:, :, :3] * POS_SPAN + POS_MIN
    valid = pos[:, :, 2] > -1.1
    nrm = nrm_rgba[:, :, :3] * 2.0 - 1.0
    nrm_len = np.linalg.norm(nrm, axis=2, keepdims=True)
    nrm = np.where(nrm_len > 1e-4, nrm / np.maximum(nrm_len, 1e-6), 0.0)

    out_path = os.path.join(V3_DIR, 'atlas_3d.npz')
    np.savez_compressed(
        out_path,
        pos=pos.astype(np.float16),
        nrm=nrm.astype(np.float16),
        valid=valid.astype(np.uint8),
    )
    print(f'BAKED atlas_3d.npz ({RES}x{RES}) in {time.time() - t0:.1f}s -> {out_path}')
    print('  valid texels:', int(valid.sum()), 'pos min/max:', pos[valid].min(axis=0).round(3), pos[valid].max(axis=0).round(3))


if __name__ == '__main__':
    main()
