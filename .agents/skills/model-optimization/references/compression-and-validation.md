# Texture/geometry compression and runtime validation

Run commands from repository root unless stated otherwise. Inspect installed versions/help first; these commands were tested with glTF Transform 4.5.1. Use an isolated output directory, quote paths, stop on command failure and keep inputs distinct. Do not let a texture pass decode/re-encode a previous geometry compression stage unnecessarily.

## Accepted JPEG90 -> WebP90 -> Draco sequence

Start from the ordinary GLB exported by Blender, with the combined baked PNG normal map and existing original JPEG atlases. The variable names below are placeholders for the requested model's paths, not a command to process the entire repository.

```sh
set -euo pipefail
INPUT='path/to/model-crease-baked-02p5pct-normal1024.glb'
OUT='path/to/isolated-model-experiment'
mkdir -p "$OUT"

# Only JPEG inputs get the requested JPEG90 intermediate.
# The PNG normal must not suffer an unnecessary JPEG encode.
gltf-transform jpeg "$INPUT" "$OUT/model-jpeg-q90.glb" \
  --formats jpeg --quality 90

# Convert JPEG90 atlases and the baked PNG normal to WebP90.
gltf-transform webp "$OUT/model-jpeg-q90.glb" \
  "$OUT/model-jpeg90-then-webp90.glb" \
  --quality 90 --effort 100

# Compress geometry LAST. The target still needs a Draco-capable loader.
gltf-transform draco "$OUT/model-jpeg90-then-webp90.glb" \
  "$OUT/model-draco-jpeg90-webp90.glb" \
  --quantize-position 14 --quantize-normal 12 --quantize-texcoord 16

gltf-transform validate "$OUT/model-draco-jpeg90-webp90.glb" \
  > "$OUT/model-draco-jpeg90-webp90.validation.txt" 2>&1
```

### Be precise about what happened

- JPEG quality90 and WebP quality90 are independent encoder settings, **not** 90% visual-quality guarantees or equivalent distortion measures.
- Existing JPEG -> JPEG90 -> WebP90 is double-lossy re-encoding. It was explicitly requested and accepted for this worker. Direct original JPEG -> WebP90 avoids the intermediate loss and is reasonable when the user authorizes that alternative; don't pretend it is the same sequence.
- Baked PNG normal -> WebP90 is a single lossy conversion. Inspect directional/detail artifacts carefully; if that normal map is too sensitive, compare lossless/near-lossless WebP or a higher-quality normal texture rather than silently accepting damaged shading.
- Restrict JPEG conversion to actual JPEG images. Do not convert transparent PNG color decals, masks, normal maps or unrelated images to JPEG by default. Check alpha semantics, color space and channel packing before broad conversions. For assets with such requirements, use targeted texture patterns/slots and explain deviations from the worker recipe.
- The pipeline is a **download-size** optimization. JPEG/WebP decode to ordinary GPU texture allocations; they do not provide UASTC-style GPU texture memory savings.
- Draco is lossy quantization plus geometry compression, not another polygon reduction pass. Verify counts and precision after decoding. UV16 was deliberately chosen to protect logo/texture alignment better than the CLI's lower default precision; authored scale and use cases may require other settings.

Keep a plain compatible GLB, the intermediates or reproducible commands, and a descriptively named final copy. Activate only the asset the user selected. Keep earlier trials for rollback.

## Alternatives: evaluate only when relevant

### Meshopt

Requires the runtime's MeshoptDecoder configuration. Example:

```sh
gltf-transform meshopt plain.glb meshopt.glb \
  --level high --quantize-position 14 \
  --quantize-normal 12 --quantize-texcoord 16
```

Meshopt transport size is not the decoded geometry allocation. Do not stack Draco and Meshopt on the same geometry as if their gains automatically multiply; treat them as alternatives and inspect final required extensions.

### KTX2 UASTC

Requires KTX tools (`ktx` for the tested CLI), KTX2Loader/Basis transcoder configuration and GPU support/fallback evaluation. The tested high-quality normal recipe was level2, RDO lambda0.25, Zstd18, mipmaps:

```sh
gltf-transform uastc plain.glb normal-uastc.glb \
  --slots normalTexture --level 2 --rdo --rdo-lambda 0.25 \
  --zstd 18 --jobs 2
gltf-transform meshopt normal-uastc.glb normal-uastc-meshopt.glb \
  --level high --quantize-normal 12 --quantize-texcoord 16
```

Texture transforms can **decode an existing Meshopt file**, so do texture work first and geometry compression last. An output filename containing `meshopt` is not proof its extension survived; inspect extensions and load the artifact.

Normal-only UASTC preserves the decoded JPEG/WebP color atlas for canvas logo editing. All-UASTC can greatly reduce GPU texture allocations but its compressed base-color image is not a `CanvasImageSource` for `drawImage`. A KTX2-capable renderer alone does not make the existing canvas compositor work. Test the actual logo/editing path, or reject it until that path is deliberately adapted. In this project, user-requested JPEG90/WebP90/Draco required no new loader code.

## Required checks

### Asset integrity

- Hash raw source before/after and record original working-tree changes.
- Compare plain/final node names, material names/slots, parent relationships, bounds, UV sets, normal bindings, alpha/double-sided flags and required extensions.
- Count triangles from index count/3 (or actual triangles for nonindexed meshes), vertices from decoded POSITION count, and unique regions. Compression may weld/reorder; measure the actual output, not an assumed ratio.
- Inspect all embedded image formats and dimensions. Don't infer WebP or KTX2 from filenames.
- Validate both ordinary export and compressed output. Fix actual errors, especially zero/nonunit tangents. Validator extension-support notices are not proof the extension is broken, but also mean validation alone is insufficient.
- Confirm the deployed public copy is byte-identical to the validated result. Keep source copies outside public/ so comparison inputs aren't deployed unnecessarily.

### Actual renderer

Use the repository's actual loader/version and app flow. For local automation, find/install a suitable isolated browser when necessary; avoid hardcoded developer-machine paths in shared instructions. Record browser/tool versions. Close launched browsers/temporary servers in `finally`; do not kill the user's existing dev server.

Test the final exported GLB, not only an in-memory Blender scene:

1. Correct URL requested and successful decode. At responsive widths, inspect actual network requests; `loadedModelUrl` may still report the desktop product URL even when the mobile asset was fetched.
2. Expected five/other region count, triangles, vertices, UVs and normal map sizes.
3. Matched front/back/side/close-up; inspect face/gloves, silhouette, collar, zipper, pocket/hem folds and seams. Higher-detail maps do not repair low-poly UV smearing.
4. Independently recolor each exposed component red and blue. Assert only bound materials change, neutral skin stays unchanged, and pixels actually change. Use a full-body front view—an offscreen boot won't produce a close-up pixel difference. Material groups may be Sets; spread them before flatMap.
5. Use an actual app decal/logo API with a generated image, raycast hit and nonempty projected geometry; check positioning and canvas compatibility as applicable. A material property test alone does not prove logo placement.
6. Test other products and mobile regressions without changing their URLs. Mobile should use explicit mobile emulation in a fresh browser context to avoid desktop storage contamination.
7. If authorized, expose trial selection through an allowlist, not arbitrary path interpolation. Apply the override after unrelated template copies so it cannot leak into other products. Keep local comparison hooks out of production builds.
8. Build/test the application and report existing unrelated warnings separately.

### Metrics

Report at least:

| Metric | Meaning |
|---|---|
| Original triangles retained | Simplification target/actual ratio, not vertex ratio |
| Exported/decoded render vertices | Includes UV/tangent/shading splits |
| File bytes and MiB | MiB = bytes / 1,048,576 |
| Texture formats/dimensions | Network compression and decoded residency differ |
| Estimated GPU geometry | Decoded attributes/index allocations, not Draco/Meshopt payload bytes |
| Estimated GPU textures | Dimensions, target GPU format and mip-chain assumptions |
| Visual evidence | Raw/accepted/trial matched views, user feedback, remaining artifacts |

For ordinary textures, a conservative RGBA8 full mip chain is approximately width × height × 4 × 4/3 bytes; handle small dimensions exactly if reporting precise totals. Compressed GPU formats use block-rounded mip sizes and actual transcoder targets. Exclude/label CPU buffers, driver overhead, staging and framebuffers. In Three.js, deduplicate shared geometry uploads by BufferAttribute/InterleavedBuffer identity, not merely `.array.buffer`: different views can share an ArrayBuffer but upload independently.

Use foreground-only SSIM/MAE and silhouette IoU as optional supporting comparisons; do not reward identical empty background. Keep Blender comparisons separate from actual-runtime comparisons. Neither SSIM0.95 nor a JPEG/WebP quality setting proves 95% human-perceived quality. Let the operator compare the actual result and record their accepted tradeoff.

## Efficient stopping rule

When fewer vertices barely change download size, textures dominate. Don't run progressively destructive geometry passes for negligible network savings unless the user wants lower rendering cost or further visual trials. Preserve the last accepted result and explain the marginal gain. At extreme reduction, a rebaked normal may retain convincing clothing shading while face silhouettes and UVs still degrade.
