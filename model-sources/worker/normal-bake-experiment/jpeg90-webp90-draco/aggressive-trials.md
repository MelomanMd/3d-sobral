# Three additional worker trials: 2.5%, 1%, 0.5%

The user found 5% acceptable and requested three further attempts with the same approach. All are independent reductions and selected-to-active normal bakes against `../reference.blend`, the unchanged raw desktop worker imported in the original experiment (not the 5% model). Existing source high-poly normal shader stays connected; baked tangent normals combine original normal-map detail and removed geometry detail. No light/color baking, no UV repack, no region joins.

## Results

| Original triangles retained | Triangles | Render vertices | Final bytes | MiB | Fewer vertices vs 5% |
|---|---:|---:|---:|---:|---:|
| 5% baseline | 38,492 | 31,535 | 1,470,996 | 1.40 | — |
| 2.5% | 19,242 | 18,491 | 1,328,776 | 1.27 | 41.4% |
| 1% | 7,692 | 9,474 | 1,218,804 | 1.16 | 70.0% |
| 0.5% | 3,844 | 5,807 | 1,164,116 | 1.11 | 81.6% |

Percentages are triangle retention, not retained render-vertex percentage. UV/tangent splits account for many of the remaining render vertices. All three use the 1024 shared baked normal atlas; color and metallic/roughness atlases stay 2048.

## Try locally (desktop viewport >860px)

- 2.5%: http://localhost:5173/?product=sobral_worker&workerTrial=2.5
- 1%: http://localhost:5173/?product=sobral_worker&workerTrial=1
- 0.5%: http://localhost:5173/?product=sobral_worker&workerTrial=0.5
- Previous 5%: http://localhost:5173/?product=sobral_worker&workerTrial=5
- Previous 10%/20%: same query with `workerTrial=10` or `workerTrial=20`.

The base URL now defaults to 2.5%. The allowlisted query override is development-only and scoped to the worker, applied after the scan templates are copied. Unknown values fall back to the default, never arbitrary filenames. It does not change mobileModelUrl; mobile still loads the existing mobile worker. Production builds strip the query override (verified in built JS).

## Processing

Each low-poly GLB was generated with `../bake_worker.py -- .025 1024`, `-- .01 1024`, or `-- .005 1024` in headless Blender. Ratio naming now preserves decimals: `02p5`, `01`, `00p5`, without changing the earlier integer tags.

For each worker copy only:
1. Existing JPEG textures re-encoded at JPEG quality90 (`--formats jpeg`).
2. All textures converted to WebP quality90, effort100. The baked PNG normal converts directly to WebP, not through JPEG.
3. Draco geometry, default position14, normal12, UV16.
4. glTF Transform validation of both plain and final GLB; three public copies deployed and no earlier trial overwritten.

Files: `sobral-worker-desktop-crease-baked-{02p5,01,00p5}pct-normal1024-draco-jpeg90-webp90.glb`, here and byte-identically under public/models. Original and intermediate files remain separate.

## Visual caveats

All three preserve five independent clothing/material regions, UV attributes, component recoloring and actual application chest-logo projection. At 1% and especially 0.5%, expect more visible geometric faceting and texture/UV distortion on the face, collar, gloves, zipper and clothing edges. In the matched actual-app close-up, 0.5% has particularly visible face faceting; this is an intentionally aggressive trial, not a quality-approved replacement. 2.5% remains the default for evaluating the next step below 5%.

The same seam projection fallback retains original normal-atlas values on invalid/back-facing samples. Affected atlas texels: 2.5%: 6,954 (0.663%); 1%: 12,566 (1.198%); 0.5%: 29,743 (2.837%). Increasing fallback is another signal of low-poly approximation limits. No claim of >=95% perceptual quality is made for these aggressive trials.

Texture bytes dominate these downloads, so vertex reductions give diminishing download savings. JPEG/WebP still decode to ordinary uncompressed GPU texture allocations; Draco does not reduce draw triangle counts beyond the simplification itself.

## Evidence and verification

- `aggressive-metrics.json`: exact counts, bytes and SHA256 for baseline and new outputs.
- `aggressive-browser-checks.json`: actual app checks for every trial: all five meshes, expected vertices/triangles, UVs and 1024 normals, all four controls recolor independently with red/blue pixel differences; original skin stays unaffected.
- Actual `updateDecals` test places a generated TEST logo at chest_left. Positive projected decal triangles for 5%,2.5%,1%,0.5%: 88,60,29,28. Evidence: `*pct-actual-logo.png`.
- `*pct-local-customizer.png`: actual localhost page screenshot for each trial.
- `aggressive-{front,back,left,closeup}-comparison.jpg`: identical actual-app views comparing 5%,2.5%,1%,0.5%.
- Plain/final validation reports: `02p5pct-plain-validation.txt`, `02p5pct-validation.txt` and equivalent 01/00p5. All six report zero errors. Required extensions are only EXT_texture_webp and KHR_draco_mesh_compression.
- Invalid query fallback and unaffected unrelated products tested. Mobile tested in a fresh browser context with actual mobile emulation; existing mobile GLB response200 confirmed. Fresh contexts avoid storage contamination from desktop product tests.
- Production build passes; standard existing chunk-size warning remains. No renderer loader changes needed.
- Test script: `verify_aggressive_trials.mjs`, fixed to these worker trials and actual localhost app. Browser/server prerequisites are the same isolated Chromium path and existing dev server as earlier tests. Browser closes in finally; existing user dev server left running.

Source raw SHA256 remains `60616a560f07b7ad9ba7a143f47e39f28d6236f7c3dfd3cc7d9e9044d74d4074`.
