# Worker model variants

The active customizer product is still `sobral_worker`. Its URL remains
`http://localhost:5173/?product=sobral_worker`.

## Active files (deployed)

- `public/models/sobral-worker-desktop-simplified-draco-webp-q90.glb`
- `public/models/sobral-worker-mobile-simplified-draco-webp-q90.glb`

The viewer selects desktop above 860px and mobile at 860px or below.
These have 156,215 and 84,360 triangles respectively. Textures remain 2048×2048.

## Preserved source and comparison files (not deployed)

All files below are in this directory, with both `desktop` and `mobile` variants:

| Filename suffix | Contents |
| --- | --- |
| `-raw.glb` | Exact original GLB before our compression/simplification experiments, restored from Git commit `dc3b1bb^`. Desktop: 769,946 triangles; mobile: 319,986 triangles. “Raw” mobile was already reduced relative to desktop by the original project. |
| `-fullpoly-draco.glb` | Same original triangle counts, Draco-compressed; restored from commit `dc3b1bb`. |
| `-simplified-draco-jpeg-original.glb` | Simplified geometry with the original high-quality JPEG texture bytes. |
| `-simplified-draco-jpeg-q90.glb` | Same simplified geometry, JPEG textures re-encoded at quality 90. |

The active WebP textures were converted at quality 90 directly from the original
high-quality JPEGs, not from the JPEG-quality-90 intermediate. JPEG and WebP
quality numbers are not equivalent quality measurements.

`raw` means original to this optimization session, not an editable Blender source.
`fullpoly` means the pre-experiment triangle count for that device variant.

Original filenames were `sobral-worker.glb` (desktop) and
`sobral-worker-mobile-hq.glb` (mobile). Historical documentation may use those names.

These preserved models intentionally live outside `public/`, so Vite does not
copy them into the deployment. Keep this directory in Git to preserve the models.
Only the explicitly named active variants are referenced by the viewer.
