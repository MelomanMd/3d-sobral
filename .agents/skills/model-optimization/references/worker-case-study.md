# SOBRAL worker case study: accepted 2.5%

This is the measured history for this repository, **not** a universal recommendation for every model.

## Operator decision

The operator visually compared the 20%, 10%, 5%, 2.5%, 1% and 0.5% trials in the actual local customizer and explicitly accepted **2.5% original triangles retained / 1024 tangent normal atlas / JPEG90 -> WebP90 + Draco**. Preserve this accepted asset when experimenting further. Do not switch to another ratio solely because a metric is higher or a file is slightly smaller.

Current accepted desktop asset:

`public/models/sobral-worker-desktop-crease-baked-02p5pct-normal1024-draco-jpeg90-webp90.glb`

The desktop product default is already this file. Mobile remains its existing separate asset; the skill should not change it just because a desktop result was accepted.

## Reference and mesh complexity

Raw source: `model-sources/worker/sobral-worker-desktop-raw.glb`.

SHA256:

`60616a560f07b7ad9ba7a143f47e39f28d6236f7c3dfd3cc7d9e9044d74d4074`

Source: 769,946 triangles, 426,117 render vertices, 27.34 MiB. Five root meshes/materials:

| Mesh | Material | Source triangles |
|---|---|---:|
| Worker_fabric_primary | fabric_primary | 273,394 |
| Worker_trousers | trousers | 266,107 |
| Worker_neutral | neutral | 128,475 |
| Worker_helmet | helmet | 52,972 |
| Worker_boots | boots | 48,998 |

Jacket + trousers contain ~70% of triangles. POSITION/NORMAL/UV float attributes and indices total ~22.26 MB before textures. No rig or animation. UV seams contribute many render-vertex splits. All regions share three 2048 JPEG atlases (normal, color, metallic/roughness).

The removable clothing detail is geometry around sleeves, underarms/elbows, jacket folds, collar/hood rolls, zipper/pockets/hem, trouser thigh/knee/cuff folds. Keep major volume/silhouette; transfer fine geometric normal variation plus the existing normal shader into a shared tangent bake. Preserve all five names and material roles so independent helmet/jacket/trousers/boots colors and untouched face/hands continue to work.

## Accepted compression ladder

All rows below have the **same final JPEG90 -> WebP90 + Draco sequence**; this avoids comparing different geometry and texture compression treatments as if the ratio alone explained the size.

| Original triangles retained | Triangles | Render vertices | Final MiB | Operator/visual context |
|---|---:|---:|---:|---|
| 20% | 153,983 | 98,507 | 2.11 | Earlier conservative fidelity choice |
| 10% | 76,989 | 54,946 | 1.65 | Operator found it looked very good |
| 5% | 38,492 | 31,535 | 1.40 | Operator found it effectively the same at their viewing conditions |
| **2.5%** | **19,242** | **18,491** | **1.27** | **Explicitly accepted final tradeoff** |
| 1% | 7,692 | 9,474 | 1.16 | More angular details |
| 0.5% | 3,844 | 5,807 | 1.11 | Clearly visible face/glove faceting in close-up |

Accepted result has **95.7% fewer exported vertices**, ~97.5% fewer triangles and ~95.4% fewer file bytes than raw (rounded). That is geometry/download reduction, **not** a numerical claim about preserved perceived quality.

At extreme reduction, texture bytes dominate. Going from 2.5% to 0.5% only saves ~0.16 MiB but visibly harms face/anatomy. Independent color controls and projected logo geometry still passed on all these trials; feature preservation alone does not imply identical appearance.

## Working project artifacts

Full experiment directory:

`model-sources/worker/normal-bake-experiment/`

Important model-specific scripts, now tracked under `model-optimization/worker/` (original versions were executed during the experiment):

- `inspect_worker.py`: import **raw** desktop source, record inspection, save `reference.blend`.
- `bake_worker.py`: fixed worker high-to-low bake, collision-free fractional ratio naming, 1024/2048 support; restores names, preserves atlas, existing normals, exports and renders.
- `repair_worker_tangents.py`: localized zero-tangent repairs on generated worker GLBs.
- `render_worker.py`: fixed Blender cameras/lights, original/clay four-view comparisons.
- `jpeg90-webp90-draco/verify_aggressive_trials.mjs`: actual customizer tests for 5/2.5/1/0.5%; color independence with pixel changes, actual logo projection, queries, mobile, screenshots. It uses Puppeteer's default browser or the `CHROME_PATH` environment variable.

`reference.blend` is raw-derived and source-hash dependent. Do not assume a Git checkout contains that large generated scene; if missing, regenerate it with the inspector against the immutable raw GLB. Do not require the skill itself to contain/cache a binary scene.

## Fast reproduction of the accepted geometry

Run from repository root after inspecting source hash, provenance and dependencies. These commands regenerate only the model-specific accepted bake in the experiment directory. Preserve earlier results or use new trial filenames if changing the method/settings.

```sh
E=model-optimization/worker
# If reference.blend is absent or does not match the raw source:
blender -b -t 8 --python "$E/inspect_worker.py"

# Always bakes against the raw-derived reference, not a simplified input:
blender -b -t 8 --python "$E/bake_worker.py" -- .025 1024
```

The output is `model-sources/worker/normal-bake-experiment/variants/worker-desktop-crease-baked-02p5pct-1024.glb`. Compress a **new copy** with the commands in [compression-and-validation.md](compression-and-validation.md), not by overwriting the accepted file in place. Use `--formats jpeg --quality 90`, then all-texture WebP90/effort100, then Draco position14/normal12/UV16. The PNG normal goes directly to WebP. Compare the new output against the accepted one before switching the desktop URL.

Settings that worked here: weld coincident geometry at1e-7, smooth faces, per-region collapse, explicit triangulation, Cycles NORMAL/+X/+Y/+Z, cage extrusion0.003, maxray0.025, 1024 atlas margin2/EXTEND. Retain the original high-poly normal shader during baking. A local source-normal fallback handled6,954 atlas texels (0.663%) at2.5%; this is a disclosed approximation, not an excuse to ignore future projection errors.

Avoid a giant repeated grid when the user only wants to reproduce the already accepted 2.5% result. Conversely, don't carry worker-only image names/scale thresholds into a different asset without inspection.

## Local comparison links

In a running Vite dev server, desktop width >860px:

- `http://localhost:5173/?product=sobral_worker` — accepted 2.5% default.
- Append `&workerTrial=2.5`, `&workerTrial=1`, `&workerTrial=0.5`, `&workerTrial=5`, `&workerTrial=10`, or `&workerTrial=20` to the product URL for comparisons.

This is a development-only allowlist in `src/core/products.js`, not arbitrary filename selection. It is applied after scan templates are copied, does not change mobileModelUrl, and is removed from the production JS. At mobile widths the existing mobile asset still loads, so do not compare the desktop trials in a narrow viewport and conclude they are identical.

## Lessons to retain

1. **Compare the actual exported runtime asset.** Blender metrics initially favored5%; actual textured Three.js views exposed zipper/UV distortion. Neutral-gray bakes alone don't reveal atlas warping.
2. **Operator judgment matters.** A conservative >=0.95 foreground-SSIM rule initially favored20%, but the operator subsequently accepted2.5%. Record both, never equate a metric with human quality.
3. **Normals are not diffuse textures.** Keep high shader normals during transfer, use Non-Color, and replace—not double-apply—the old low normal.
4. **Miss detection needs inspection.** Back-facing projections produced nonzero dark-sliver normals; checking only black pixels did not catch them. Smaller cage extrusion plus a measured localized fallback improved them.
5. **Keep original names.** Separate high/low material datablocks without `.001` leaks; runtime role bindings depend on names.
6. **Encode textures before geometry.** Later texture transforms can decode a compressed geometry extension; inspect final extensions, not filenames.
7. **Draco + WebP fit the current loader.** Meshopt/UASTC needed extra loader configuration, and all-UASTC color atlases broke canvas editing assumptions. The requested normal-PNG -> WebP path kept compatibility.
8. **Don't conflate byte savings with GPU residency.** WebP is decoded for GPU use; further face-destroying decimation gives small network savings once textures dominate.
9. **Use real customization tests.** All four clothing controls changed independently, skin remained untouched, and actual `updateDecals` produced chest-logo geometry at every trial.
10. **Isolate responsive tests.** Explicit mobile emulation/fresh browser context avoided desktop-storage contamination; inspect fetched model URLs, not only the viewer's desktop `loadedModelUrl` bookkeeping.

## Further evidence (repository-relative)

- [Original full report](../../../../model-sources/worker/normal-bake-experiment/README.md)
- [Aggressive trials and local links](../../../../model-sources/worker/normal-bake-experiment/jpeg90-webp90-draco/aggressive-trials.md)
- [Exact aggressive-trial measurements](../../../../model-sources/worker/normal-bake-experiment/jpeg90-webp90-draco/aggressive-metrics.json)
- [Actual-app comparison: close-up](../../../../model-sources/worker/normal-bake-experiment/jpeg90-webp90-draco/aggressive-closeup-comparison.jpg)

Evidence files remain local in the ignored experiment directory. Reusable scripts are tracked under `model-optimization/worker/`; see its parent README for dependencies and limitations. The skill directory itself contains only shareable Markdown instructions and references.
