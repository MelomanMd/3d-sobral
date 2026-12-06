# Desktop worker: geometry-to-normal optimization experiment

## Selected deliverables

- **Smallest accepted asset:** [`recommended/sobral-worker-desktop-crease-baked-20pct-normal1024-meshopt-uastc.glb`](recommended/sobral-worker-desktop-crease-baked-20pct-normal1024-meshopt-uastc.glb).
- **Current-loader-compatible asset:** [`recommended/sobral-worker-desktop-crease-baked-20pct-normal1024-compatible.glb`](recommended/sobral-worker-desktop-crease-baked-20pct-normal1024-compatible.glb). Ordinary GLB, original JPEG color/metallic-roughness atlases and embedded PNG normal. This does not require Meshopt/KTX2 loader configuration.
- **Source:** `../sobral-worker-desktop-raw.glb`, used directly as high-poly reference. No existing simplified variant was used as a reference.

The current application has DRACOLoader but neither MeshoptDecoder nor KTX2Loader. **Do not point the current application at the compressed recommendation without future loader configuration.** No application code, active model, other model, or original source was modified in this experiment. All generated copies are isolated here.

## Decision and limitations

Choose **20% geometry / 1024 shared tangent-space normal atlas / Meshopt + normal-only UASTC**. This is the smallest tested candidate passing a conservative foreground-SSIM >=0.95 check in every actual Three.js browser view, supported by visual comparison. It retains anatomy, silhouette, major folds and all five original region/material names. The approximately 95% *perceived* quality requirement is a judgment supported by these comparisons, not a psychophysical measurement or an equivalence between SSIM and human perception.

5% looked promising in Blender, but browser close-ups exposed zipper/UV texture wobble; reject it despite attractive size and Blender metrics. 10% is closer but does not meet the conservative browser check. 2048 normal maps improve fine detail slightly, but do not repair low-poly UV distortion and impose substantially more size/memory. 30% is higher fidelity but larger than necessary.

Some fine folds are softened at 1024. UV coordinates stay on the original atlas, with no unwrap/repack; collapse interpolates them, so exact pointwise UV identity is not promised. Logo placement remains functional, but existing UV anchors close to island seams may move. Silhouette fidelity is measured from four views, not an exhaustive all-angle proof. Runtime compatibility was checked in desktop headless Chromium/Three.js, not every phone/GPU.

## Reference inspection

| Region / material | Source triangles | glTF vertices | Share of triangles |
|---|---:|---:|---:|
| Worker_fabric_primary / fabric_primary | 273,394 | 152,892 | 35.5% |
| Worker_trousers / trousers | 266,107 | 146,012 | 34.6% |
| Worker_neutral / neutral | 128,475 | 71,755 | 16.7% |
| Worker_helmet / helmet | 52,972 | 29,219 | 6.9% |
| Worker_boots / boots | 48,998 | 26,239 | 6.4% |

- Source total: 769,946 triangles and 426,117 seam-split render vertices. Five root mesh nodes, no armature/animation/parent hierarchy to reconstruct.
- POSITION: 5,113,404 bytes; NORMAL: 5,113,404; TEXCOORD_0: 3,408,936; indices: 8,627,532. Helmet/boots indices use uint16, others uint32. Geometric attributes plus indices total 22,263,276 bytes. Source has no tangent, color or skin-weight attributes.
- Five customization materials share the same three 2048 JPEG atlases. Normal JPEG: 2,078,043 bytes; color: 2,777,062; metallic/roughness: 1,540,553. UV-island duplication contributes to the render-vertex count.
- Geometric clothing detail visible in neutral-gray views: jacket sleeve/elbow/underarm bunching, collar/hood rolls, chest zipper and pocket ridges, jacket hem, trouser waist/thigh/knee/cuff folds. Fine ridges are transferred into normals; larger silhouette-affecting folds remain geometry.

## Method

1. Import only the raw desktop GLB using Blender 5.3.0 headlessly, save an isolated reference scene, inspect mesh/UV/material data.
2. Duplicate each region independently. Weld only coincident geometric duplicates (1e-7 units), retaining per-loop UVs. Collapse-decimate each region independently at 0.05/0.10/0.20/0.30, triangulate and retain smooth normals. Never join regions, unwrap, repack, recenter or change proportions. Node and material names are preserved exactly.
3. Selected-to-active Cycles **NORMAL** bake, tangent space, +X/+Y/+Z (glTF/OpenGL), one shared atlas at 1024 or 2048. Each low region receives rays from its matching original high region only; no cross-component projection. Existing high-poly normal shader remains connected, so the bake transfers the high surface's evaluated normal (existing normal-map detail plus geometric crease normals) directly into the low tangent basis. It is not an RGB addition of normal maps.
4. Cage extrusion 0.003 model units; maximum ray distance 0.025; EXTEND padding 2px at 1024 / 4px at 2048. A smaller extrusion removed seam artifacts in the pilot. On missed/back-facing projections, retain the existing original normal-atlas value instead of inserting invalid backwards normals. This fallback affects 0.63–0.80% of atlas texels; selected 20%/1024 uses 8,146 / 1,048,576 texels (0.777%). It is an explicit seam-repair compromise, not an exact geometric transfer at those texels.
5. Export normals and MikkTSpace tangents with the original UV atlas and all regions. The existing normal is **replaced by the combined transfer**, not applied twice. No light, shadow, AO, clothing color or logo is baked into the normal maps. Color and metallic/roughness JPEG bytes remain byte-identical to the original, verified by SHA256.
6. Repair 0–2 zero tangents caused by degenerate UV triangles in a few nonselected exports, using a unit tangent orthogonal to the normal. The selected 20% variants need zero repairs. Do not modify source geometry.
7. glTF Transform 4.5.1 Meshopt high level, position 14-bit default, normal/tangent 12-bit, UV 16-bit to limit logo UV quantization. UASTC via official KTX-Software 4.4.2, level 2, RDO lambda 0.25, Zstd 18, mipmaps. Encode UASTC **before** Meshopt, because texture transforms decode existing Meshopt data.

## Geometry / texture matrix

MiB = 1,048,576 bytes. Vertices are exported seam/tangent-split render vertices, not Blender's welded topology vertices. Browser SSIM is foreground-only mean over front/back/side/close-up; Blender original/clay scores use the same four views within that renderer. The Blender and browser lighting/renderers are not intended to match each other.

| Retained triangles | Normal | Triangles | Render vertices | Plain GLB MiB | Meshopt MiB | Meshopt + normal UASTC MiB | Est. GPU MiB (last column format) | Blender original / clay SSIM | Browser plain SSIM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | 1024 | 38,492 | 31,535 | 7.26 | 5.99 | 5.52 | 44.82 | 0.9752 / 0.9918 | 0.9228 |
| 5% | 2048 | 38,492 | 31,535 | 10.42 | 9.15 | 8.03 | 48.82 | 0.9777 / 0.9935 | 0.9239 |
| 10% | 1024 | 76,989 | 54,946 | 8.52 | 6.25 | 5.79 | 45.49 | 0.9857 / 0.9946 | 0.9446 |
| 10% | 2048 | 76,989 | 54,946 | 11.69 | 9.42 | 8.29 | 49.49 | 0.9874 / 0.9960 | 0.9455 |
| 20% | 1024 | 153,983 | 98,507 | 10.91 | 6.71 | 6.27 | 46.76 | 0.9919 / 0.9961 | 0.9597 |
| 20% | 2048 | 153,983 | 98,507 | 14.06 | 9.87 | 8.72 | 50.76 | 0.9932 / 0.9974 | 0.9606 |
| 30% | 1024 | 230,981 | 140,656 | 13.24 | 7.17 | 6.74 | 48.00 | 0.9944 / 0.9966 | 0.9691 |
| 30% | 2048 | 230,981 | 140,656 | 16.40 | 10.32 | 9.14 | 52.00 | 0.9954 / 0.9978 | 0.9699 |

## Selected result versus raw

| Measurement | Raw | Selected compressed | Reduction |
|---|---:|---:|---:|
| Triangles | 769,946.00 | 153,983.00 | 80.0% |
| Render vertices | 426,117.00 | 98,507.00 | 76.9% |
| File size (MiB) | 27.34 | 6.27 | 77.0% |
| Estimated GPU memory (MiB) | 85.23 | 46.76 | 45.1% |

GPU estimate = unique decoded geometry buffer-view bytes + texture allocations including a full mip chain. JPEG/PNG assumed RGBA8; UASTC assumed an 8bpp ASTC/BC7-class target. Selected browser actually transcoded to ASTC 4x4 and its mip byte sizes support this estimate. This excludes CPU memory, framebuffers, driver overhead, upload staging and app-specific duplicate textures. Other GPU fallback targets can change memory use. Meshopt transport bytes are not equated with GPU geometry size.

## Compression and renderer compatibility

- Selected plain: 10.91 MiB, ~53.39 MiB estimated GPU allocation. Works with ordinary GLTFLoader; original color atlas remains a CanvasImageSource.
- Selected Meshopt + PNG normal: 6.71 MiB, ~50.76 MiB estimated GPU allocation; requires MeshoptDecoder.
- Selected Meshopt + UASTC normal: **6.27 MiB**, ~46.76 MiB estimated GPU allocation; requires MeshoptDecoder + KTX2Loader/Basis transcoder. Keep original JPEG color/metallic-roughness atlases so canvas logo editing still works.
- At 5%/1024, compressing all atlases to UASTC gives 6.85 MiB versus 5.52 MiB for normal-only, but drops GPU estimate from 44.82 to 12.82 MiB. It is not the smallest download; more importantly, compressed base-color textures are not CanvasImageSource and fail the existing canvas compositing assumption even when the KTX2 decoder is available. This is a rejected experiment, not a recommended customization asset.
- No automatic loader changes or active model substitutions were made.

## Validation and visual evidence

- All 25 generated matrix/compression GLBs pass glTF Transform validation with no errors. Validator reports some extensions unsupported for deep inspection; actual Meshopt/KTX2 decoding/rendering was additionally exercised with the repository's Three.js version in isolated Chromium (ASTC transcode).
- Every variant retains the five node/material names, NORMAL and TEXCOORD_0. Vertex tangents are exported; geometry ratios are achieved to within triangle rounding.
- Browser checks change each component red/blue, assert other materials stay unchanged and rendered pixels change. Face/hands keep their original material/texture; they were not merged into clothing.
- Chest logo tests cover raycast UVs, projected surface geometry and editing the JPEG atlas with a UV-positioned canvas mark. The normal-only UASTC selection passes. All-UASTC fails the canvas requirement as expected and is rejected.
- Selected chest ray position differs from the raw surface by ~0.012 mm; UV displacement ~0.00121 (about 2.5 texels on the 2048 source atlas). This is a sample, not a universal maximum. See all eight fabric/trousers/helmet sample rays in `browser-validation.json`.
- Final selected compressed browser SSIM versus raw: front 0.95992, back 0.96387, side 0.95467, close-up 0.95731; mean **0.95894**. Worst Blender silhouette IoU at 20% is **0.99943**.
- Compression-only SSIM versus selected plain geometry: Meshopt 0.99763; Meshopt + normal UASTC 0.99650. Geometry/UV reduction, not compression, dominates the remaining visual difference.

### View comparisons

Reference (left), selected exported compressed asset (middle), rejected 5% (right):

- [Front](comparison-front.jpg)
- [Back](comparison-back.jpg)
- [Side](comparison-side.jpg)
- [Clothing close-up](comparison-closeup.jpg)

Full-resolution lossless inputs: `renders/` (72 Blender renders: reference + eight variants, each original/clay × four views) and `browser-renders/` (exported GLB browser renders plus logo tests). Browser comparisons use original atlas colors; Blender gray passes reveal geometric shading without baked albedo as a confounder. No diffuse-only shortcut is used to claim successful normal transfer.

### Machine-readable measurements

`asset-metrics.json`, `render-metrics.json`, `browser-fidelity-metrics.json`, `compression-render-metrics.json`, `browser-validation.json`, `blender-inspection.json`, `tangent-repair.json`, per-variant `*-stats.json`, and `*.validation.txt` beside GLBs.

## Reproduce this worker-only experiment

Dependencies used: Blender 5.3.0; glTF Transform 4.5.1; KTX-Software 4.4.2 tools on PATH; Python numpy/Pillow/scikit-image; repository Three.js/puppeteer-core; headless Chromium 158. Scripts are fixed to this desktop raw worker and these outputs, not a generalized model pipeline.

From repository root:

```sh
E=model-sources/worker/normal-bake-experiment
blender -b -t 8 --python "$E/inspect_worker.py"
blender -b -t 8 --python "$E/render_worker.py" -- model-sources/worker/sobral-worker-desktop-raw.glb
for ratio in .05 .10 .20 .30; do
  for resolution in 1024 2048; do
    blender -b -t 8 --python "$E/bake_worker.py" -- "$ratio" "$resolution"
  done
done
bash "$E/compress_worker.sh"
node "$E/evaluate_browser.mjs"
python "$E/analyze_renders.py"
python "$E/analyze_assets.py"
python "$E/build_report.py"
```

`evaluate_browser.mjs` serves files on a temporary loopback server, launches the isolated `/tmp/worker-browser/...` Chromium path and shuts both down on completion. Adapt that executable path if reproducing elsewhere. Analysis dependencies were installed in `/tmp/worker-bake-analysis-venv`; KTX was extracted under `/tmp/worker-ktx-tools`, not installed globally. `build_report.py` does not regenerate recommended copies; those are byte-identical copies of the named 20% outputs.

## Original integrity

Original raw desktop SHA256 before and after:

`60616a560f07b7ad9ba7a143f47e39f28d6236f7c3dfd3cc7d9e9044d74d4074`

See `SHA256SUMS.txt` for source, generated GLBs and recommended copies. Pre-existing user changes to application model paths/scripts remain untouched.
