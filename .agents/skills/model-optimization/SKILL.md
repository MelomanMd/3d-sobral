---
name: model-optimization
description: Optimize GLB/glTF models with headless Blender high-to-low tangent-space normal baking, mesh simplification, JPEG90 -> WebP90 texture conversion and Draco compression. Use when asked to reduce model triangles, vertices, download size or rendering cost while preserving appearance, UV/logo placement and customizable material regions; create comparable trials and verify them in the actual renderer.
compatibility: Requires Blender with Python API, glTF Transform CLI, and the target application's renderer for verification. Optional Python numpy/Pillow/scikit-image for measurements.
---

# Model optimization

Use this project-shared workflow to optimize a **specific requested model**, not to build an unsolicited general-purpose optimization framework. Work headlessly and programmatically. Keep source models immutable and create clearly named copies.

Read [references/blender-baking.md](references/blender-baking.md) before simplifying or baking. Read [references/compression-and-validation.md](references/compression-and-validation.md) before export/compression/integration. For this repository's worker, also read [references/worker-case-study.md](references/worker-case-study.md): the operator accepted **2.5% triangle retention / 1024 normal** after comparing actual local renders.

All relative reference paths in this file resolve from this skill directory. Commands in the references specify when to run from repository root.

Repository tooling: `model-optimization/pipeline.py` implements a configurable static-GLB workflow with profiles in `model-optimization/models.json`; read `model-optimization/README.md` for commands and safeguards. Current v3 profiles explicitly use runtime baselines, not original high-poly authoring scenes. Use `--inspect`/`--dry-run` first, keep generated runs ignored, and do not treat automated checks as visual approval.

For developers: this is a project-local Agent Skills directory, intended to be committed with the repository. In Pi, run `/reload` after adding it, then `/skill:model-optimization <model path and objective>` to invoke it explicitly. Other agents/developers can read this file and follow the linked procedure without any global Pi installation.

## Operating rules

- Identify the original highest-detail source; do not mistake an already Draco-compressed or simplified runtime asset for the raw reference. Draco alone does not imply simplification.
- Record source SHA256 and working-tree changes before work. Never overwrite the original, previous trials, or unrelated models. Do not install system packages or modify app loaders without the user's authorization; prefer existing tools or isolated temporary dependencies.
- Bake **every trial directly against the original high-poly reference**, not against the previous reduced model. A cached reference `.blend` is acceptable only when its source provenance matches the current raw source.
- Percentages mean **original triangles retained**, not vertices retained or encoder quality. Report triangles AND exported render vertices: UV/tangent seams can split vertices heavily.
- Preserve separate customization regions, exact node/material names, parent transforms/hierarchy, silhouette, proportions and the existing UV atlas. Do not join regions or unwrap/repack by default. Ask before changing a requested capability or destructive asset structure.
- Keep fine geometry detail in tangent normals; keep silhouette-affecting anatomy and major folds in geometry. Normal maps cannot restore silhouette, parallax, topology or displaced logo surfaces.
- Never bake light, shadow, AO, clothing color, logo pixels or selection UI into normal maps. Preserve original color/metallic/roughness textures until the explicit texture compression stage.
- Application integration is a separate authorized step. Creating an asset does not authorize changing the active product or all models.

## Efficient workflow

### 1. Inspect first

Inventory mesh/node/material names and hierarchy; per-region triangles and render vertices; POSITION/NORMAL/UV/TANGENT/COLOR/skin/morph attributes; index types; images, dimensions, sharing and bytes; existing normal inputs and UV sets; compression extensions and actual renderer loader configuration. Attribute **byte cost** matters as much as polygon count.

Use `gltf-transform inspect SOURCE.glb`, GLB JSON inspection, and a headless Blender import. Render fixed front/back/side/clothing-close-up reference views, both original materials and neutral gray (keep normals, remove albedo/metallic/roughness variation in the gray comparison). Identify where folds/creases are geometric rather than merely painted.

Detect skinning, morphs and animation before collapse-decimating. The static worker recipe is **not** validated for deforming characters; use an appropriate animation-preserving method or explain the constraint instead of silently breaking them.

### 2. Choose a small trial ladder

Start with a few ratios appropriate to the asset and user's quality target, not dozens of arbitrary variants. If no comparable history exists, 30/20/10/5% can establish the tradeoff. If the user already accepts 5%, try 2.5/1/0.5% rather than rerunning the first grid. An accepted worker ratio is not a universal default.

Use collision-free descriptive names, e.g. `worker-02p5pct-normal1024-...glb`. Preserve fractional percentages; do not round 2.5% to 2% or 0.5% to 0% in filenames. Experiment with 1024/2048 shared tangent normals when texture detail warrants it. Reuse only unchanged references, cameras and verified results.

### 3. Simplify and transfer normals

Per region: duplicate the raw mesh and material, optionally weld coincident positions while preserving loop UVs, collapse-decimate to the trial ratio, triangulate, establish the target shading/tangent basis, and bake selected high -> active low using Cycles NORMAL in tangent space. Keep the high-poly's existing normal shader connected so the resulting map transfers the **evaluated high surface normal**, including existing normal detail, into the low tangent basis. Replace the low normal input with that combined result; do not apply the old normal a second time.

Use matching high/low region pairs to avoid projecting jacket onto hands/trousers. Preserve shared atlas reuse only if UV occupancy is compatible; overlapping UV islands requiring different normals need separate outputs or another deliberate solution. Inspect cage misses and backwards projections rather than hiding them. See the baking reference for the precise procedure and seam repair caveats.

### 4. Export, then use the requested compression sequence

Export ordinary GLB with node/material identities, UVs, normals and tangent attributes. Validate and repair degenerate-UV zero tangents on **copies**, not the source. Keep this ordinary GLB as a compatible fallback and compression input.

For the sequence explicitly used/accepted here:

1. Existing JPEG images -> JPEG **quality 90**.
2. All eligible textures -> WebP **quality 90**, effort100. Baked PNG normal -> WebP **directly**, without an unnecessary JPEG step.
3. Geometry -> Draco, with position14, normal12 and UV16 precision as the tested starting point.

Quality90 is an encoder setting, not a measured retained-quality percentage. JPEG90 -> WebP90 incurs two lossy encodes on the existing JPEGs. A direct original-JPEG -> WebP90 route avoids the intermediate loss, but **do not silently substitute it when the user explicitly requested the sequential route**. See the compression reference for exact commands.

### 5. Verify the exported asset in the real app

Do not select from Blender beauty renders alone. Load the actual final GLB with the application's loader and matched camera/lighting. Inspect front/back/side/close-up, including face, hands, silhouette, zipper, pockets, collar, seams, and logo positions. Compare against raw and the last user-accepted trial.

Verify: exact expected geometry counts; all required regions/UVs/normal maps; independent per-component red/blue color changes while skin/other regions stay unchanged; logo image decoding, surface raycast and actual projected logo geometry; no browser/decoder errors; build passes. Use explicit mobile emulation and fresh browser contexts for mobile regression checks, and leave the existing mobile asset alone unless asked to change it.

A small development-only, allowlisted query switch can make authorized trials easy to compare; never interpolate arbitrary URL input into asset paths or alter unrelated product templates. Prefer no runtime comparison mechanism if it is not needed/requested.

### 6. Report and let the user judge

Deliver source hash, output filenames, ratios, triangles, render vertices, file bytes/MiB, normal resolution, estimated GPU allocation assumptions, comparison images and actual local links when applicable. Label remaining artifacts and any normal-bake fallbacks. Save reusable model-optimization scripts/settings under the repository's `model-optimization/` directory, not in skill directories or ignored experiment folders. Keep generated assets, trial reports and concise findings in the ignored experiment directory; see `model-optimization/README.md`.

Foreground-only SSIM/MAE and silhouette IoU support visual review; blank background must not dominate the metric. **SSIM is not a percentage of perceived quality.** The operator may accept a lower-detail result that conservative automated metrics reject. Record that acceptance for this asset without turning it into an unsupported universal quality claim.

## Stop or rethink when

- Silhouette/anatomy collapses, logo placement fails, UV islands smear, a customization region disappears, or existing normal detail is lost.
- Bake artifacts are repaired by increasingly large fallback regions: report the fraction and inspect, don't silently call it faithful transfer.
- Download sizes plateau while vertices shrink: texture payload now dominates. More simplification may still reduce rendering cost but provides diminishing network savings.
- Compression extensions lack matching loaders or compressed color textures are not usable by the app's canvas logo compositor.

## Completion checklist

- [ ] Original and previous accepted variants unchanged; source hash rechecked.
- [ ] Each trial baked against the raw reference; existing normals combined once.
- [ ] Regions, names, hierarchy, proportions, UVs and customization verified.
- [ ] Requested JPEG90 -> WebP90 -> Draco order recorded, including PNG-normal exception.
- [ ] Plain and final assets validate; actual renderer decoding succeeds.
- [ ] Identical-view comparisons and real color/logo tests pass or limitations disclosed.
- [ ] Exact counts/sizes and GPU-estimate assumptions documented; no false 95%-quality claims.
- [ ] User-selected active trial is explicit; mobile/other assets unchanged unless authorized.
- [ ] Test browsers/temporary servers cleaned up; user's existing dev server left alone.
