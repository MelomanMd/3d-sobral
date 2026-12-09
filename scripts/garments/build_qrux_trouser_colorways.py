"""Generate trouser swatches from the corrected atlas, never repaint scan geometry.
Run with Blender; outputs JPEG90 copies for subsequent WebP90 encoding.
"""
from pathlib import Path
import sys
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'blender_scripts'))
from build_qrux_colorways import recolor_masks, save_jpeg

out = ROOT / 'model-sources/optimization-runs/qrux-trouser-colorways'
out.mkdir(parents=True, exist_ok=True)
for variant, suffix in [('desktop', ''), ('mobile', '-mobile')]:
    source = ROOT / f'model-sources/optimization-runs/qrux-trousers-design/{variant}-v2/trousers-clean.png'
    image = bpy.data.images.load(str(source), check_existing=False)
    image.colorspace_settings.name = 'Non-Color'
    w, h = image.size
    rgba = np.empty(w * h * 4, np.float32)
    image.pixels.foreach_get(rgba)
    rgba = rgba.reshape(h, w, 4)
    rgb = rgba[..., :3]
    fluorescent, contrast = recolor_masks(rgb)
    intensity = np.clip(np.maximum(rgb[..., 0] / .89, rgb[..., 1] / .99), .8, 1.08)
    dark_intensity = np.clip(rgb.max(-1) / (34 / 255), .8, 1.15)
    for name, main, dark in [('yellow-black', (237, 248, 1), (29, 29, 27)),
                             ('red-black', (253, 6, 43), (29, 29, 27)),
                             ('orange-navy', (254, 85, 0), (18, 21, 34))]:
        target = out / f'qrux-beaqon-trousers-{name}{suffix}.jpg'
        if target.exists():
            raise ValueError(f'Refusing to overwrite {target}')
        result = rgba.copy()
        result[..., :3][fluorescent] = np.clip(np.array(main) / 255 * intensity[fluorescent, None], 0, 1)
        result[..., :3][contrast] = np.clip(np.array(dark) / 255 * dark_intensity[contrast, None], 0, 1)
        # Both masks exclude neutral reflective pixels; preserve their pattern.
        assert np.array_equal(result[..., :3][~(fluorescent | contrast)], rgb[~(fluorescent | contrast)])
        save_jpeg(target, result)
        print('WROTE', target)
    bpy.data.images.remove(image)
