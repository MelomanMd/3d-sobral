"""Author only QRUX's Beaqon trouser albedo; baseline GLBs/jacket stay immutable.

blender -b --python-exit-code 1 --python scripts/garments/clean_qrux_trousers.py -- \
  --source public/models/sobral-scan-qrux-clean-hands.glb --output <new-directory>

Reuses the scan UV painter and measured Beaqon leg centerlines. Deliberate navy
panels follow Sobral 160-0024-0256-0 front/back/side photos, not dark scan pixels.
No geometry, normal map, jacket texture, UV repacking or simplification changes.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'blender_scripts'))
from glb_tools import Glb
from scene_tools import load_glb
from texture_paint import surface_positions


def panel_weights(positions):
    # Reuse the existing measured centerlines, not the v3 meshes or atlas.
    path = ROOT / 'scripts/garments/v3/looks/strassenbau/blueprint_3d.py'
    spec = importlib.util.spec_from_file_location('beaqon_reference_geometry', path)
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    x, y, z = np.moveaxis(positions, -1, 0)
    valid = np.isfinite(x)
    weights = np.zeros(x.shape, np.float32)
    counts = {}
    for sign, cl in [(1, reference.LEG_L_CL), (-1, reference.LEG_R_CL)]:
        mask = valid & (x * sign >= 0)
        xx, yy, zz = x[mask], y[mask], z[mask]
        cx, cy = np.interp(zz, cl[:, 0], cl[:, 1]), np.interp(zz, cl[:, 0], cl[:, 2])
        dx, dy = (xx - cx) * sign, -(yy - cy)
        phi = np.degrees(np.arctan2(dx, dy))
        radius = np.hypot(dx, dy)
        arc = lambda degrees: np.radians(degrees) * radius
        distance = np.full(len(xx), -1., np.float32)

        def add(name, d):
            nonlocal distance
            distance = np.maximum(distance, d)
            counts[name] = counts.get(name, 0) + int(np.count_nonzero(d > 0))

        # Rear waist/yoke and two separate pocket flaps, yellow seat below them.
        add('rear_yoke', np.minimum(zz + .106, arc(np.abs(phi) - 58)))
        t = np.clip((.140 - np.abs(xx)) / (.140 - .044), 0, 1)
        t = t * t * (3 - 2 * t)
        flap_bottom = -.130 - .014 * t
        add('back_pocket_flaps', np.minimum.reduce([zz - flap_bottom, -.102 - zz,
            np.abs(xx) - .042, .144 - np.abs(xx), yy - .030]))

        # Photo: yellow front knee; navy reinforcement wraps outer side and back.
        tk = np.clip((zz + .532) / (.532 - .355), 0, 1)
        sweep = np.clip(1 - tk / .62, 0, 1)
        edge = np.where(tk >= .62, 76 + 6 * ((tk - .62) / .38),
                        76 + 56 * (.5 - .5 * np.cos(np.pi * sweep)))
        lower = -.532 + .012 * np.clip((180 - np.abs(phi)) / 52, 0, 1) ** 2
        wrapped = np.where(phi >= 0, phi, phi + 360)
        add('outer_and_back_knees', np.minimum.reduce([-.355 - zz, zz - lower,
            arc(wrapped - edge), arc(242 - wrapped)]))
        add('inner_thigh_gusset', np.minimum.reduce([-.155 - zz, zz + .355,
            arc(-72 - phi), arc(phi + 126), yy + .048, .055 - yy]))
        ti = np.clip((zz + .495) / (.495 - .355), 0, 1)
        add('inner_knee_taper', np.minimum.reduce([-.352 - zz, zz + .495,
            arc(-114 + 40 * ti - phi), arc(phi + 126 + 16 * ti)]))

        # Pocket mouth trim stays at the OUTER hip like the photo; never draw
        # long black diagonal lines across the otherwise yellow front thighs.
        lip = -.095 - .60 * (np.abs(xx) - .12)
        add('front_pocket_lips', np.minimum.reduce([.002 - np.abs(zz - lip),
            np.abs(xx) - .12, .19 - np.abs(xx), -.025 - yy,
            arc(phi - 70), arc(105 - phi)]))
        outer = np.minimum(arc(phi - 55), arc(125 - phi))
        if sign == 1:
            # Yellow cargo pocket/flap with ONLY its narrow lower navy trim.
            trim = -.206 + np.tan(np.radians(15)) * (yy + .005)
            add('cargo_flap_trim', np.minimum.reduce([outer, .007 - np.abs(zz - trim),
                yy + .064, .054 - yy]))
            add('cargo_zip_bartack', np.minimum.reduce([outer, .007 - np.abs(yy + .046),
                .006 - np.abs(zz + .220)]))
            add('cargo_brand_patch', np.minimum.reduce([outer, .015 - np.abs(yy + .036),
                .006 - np.abs(zz + .295)]))
        else:
            add('ruler_pocket_lower_trim', np.minimum.reduce([outer, zz + .357,
                -.315 - zz, yy + .046, .054 - yy]))
            add('ruler_tool_loop', np.minimum.reduce([outer, .0075 - np.abs(zz + .205),
                yy + .032, .032 - yy]))
        # Millimetre-scale AA avoids binary stair steps at scan/UV seams.
        weights[mask] = np.clip((distance + .0015) / .003, 0, 1)
    return weights, counts


def run(source, output):
    source, output = source.resolve(), output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'trousers-clean.png').exists():
        raise ValueError('Use a new output directory; refusing to overwrite a prior texture')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    glb = Glb(source)
    raw = glb.image_bytes(glb.base_image_index('trousers'))
    original = output / 'original-trousers-atlas.jpg'
    original.write_bytes(raw)
    meshes = load_glb(source)
    trousers = meshes['Worker_trousers']
    image = bpy.data.images.load(str(original), check_existing=False)
    image.colorspace_settings.name = 'Non-Color'
    width, height = image.size
    rgba = np.empty(width * height * 4, np.float32)
    image.pixels.foreach_get(rgba)
    rgba = rgba.reshape(height, width, 4)
    positions = surface_positions(trousers, width, height, padding=max(3, round(width / 4096 * 8)))
    x, y, z = np.moveaxis(positions, -1, 0)
    valid = np.isfinite(x)
    rgb = rgba[..., :3]
    high, low = rgb.max(-1), rgb.min(-1)
    fluorescent = valid & (rgb[..., 0] > .45) & (rgb[..., 1] > .55) & (rgb[..., 2] < .30)
    main = np.median(rgb[fluorescent], axis=0)
    # Preserve original reflective mosaic pixels, not merely two flat gray rings.
    silver = valid & (z < -.55) & ((high - low) < .17) & (high > .32) & (high < .90)
    result = rgba.copy()
    # Clear the scanned color/shadow contamination first; folds remain in geometry/normals.
    shade = np.clip(high[valid] / max(main), .97, 1.01)
    result[..., :3][valid] = main * shade[:, None]
    weight, counts = panel_weights(positions)
    navy = np.array([18, 21, 34], np.float32) / 255
    result[..., :3][valid] = (result[..., :3][valid] * (1 - weight[valid, None])
                            + navy * weight[valid, None])
    result[..., :3][silver] = rgb[silver]
    assert np.array_equal(result[..., :3][silver], rgb[silver]), 'Reflective pixels changed'
    # UV gutters are painted using propagated surface coordinates, so old atlas
    # colors cannot reappear as black fringes under mipmapped sampling.
    clean = bpy.data.images.new('qrux-beaqon-trousers-clean', width, height, alpha=True)
    clean.colorspace_settings.name = 'Non-Color'
    clean.pixels.foreach_set(result.ravel())
    clean.filepath_raw = str(output / 'trousers-clean.png')
    clean.file_format = 'PNG'
    clean.save()
    if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
        raise RuntimeError('Source model changed')
    report = {'source': str(source), 'source_sha256': digest, 'dimensions': [width, height],
              'reference': 'https://sobral.ch/de/160-0024-0256-0.html',
              'main_rgb': main.tolist(), 'contrast_rgb': navy.tolist(),
              'painted_texels': int(valid.sum()), 'reflective_texels_preserved': int(silver.sum()),
              'intentional_panels': counts, 'geometry_changed': False, 'jacket_changed': False}
    (output / 'report.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    run(args.source, args.output)
