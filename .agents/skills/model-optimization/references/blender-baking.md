# Headless Blender high-to-low normal transfer

This is a procedure to adapt to the inspected model, not an assumption that every model has the worker's topology, scale or image names. Use the shared pipeline or model-specific scripts under `model-optimization/`, with generated assets in an ignored experiment directory. Do not bake from an already simplified model.

## 1. Immutable reference and inspection

From the repository root, record `git status --short`, tool versions, and a SHA256 of the source (`shasum -a 256` on macOS, `sha256sum` on Linux). Import in a clean scene:

```python
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(raw_source.resolve()))
scene = bpy.context.scene
high_meshes = [o for o in scene.objects if o.type == 'MESH']
```

Record each mesh's triangle count (`sum(len(p.vertices)-2 for p in mesh.polygons)`), vertices, loop UV layers and bounds, parent/world matrices, material slots, custom normals and shader links. Identify the actual image feeding each source normal-map node by following links, not by assuming `Image_2` exists. Source glTF indices/attributes may already duplicate positions along UV seams.

Save an isolated reference `.blend` with a record of its source path/hash. Regenerate it if the source changes. Cache this untouched reference, not a low-poly scene, for subsequent trial ratios.

## 2. Preserve regions and loop UVs

For each original region independently:

1. Rename the high object, mesh datablock and high material with a `HIGH_` prefix, storing original names. This prevents Blender's `.001` suffixes from leaking into exported node/material bindings.
2. Copy the object **and its mesh datablock**, preserve transforms, copy its target material, and assign the original object/mesh name to the low copy. For a nontrivial hierarchy, build an original-to-low-node mapping (including required empty/transform nodes) and parent each low node to its low counterpart; do not accidentally export a HIGH_ ancestor or flatten transforms. If there are several material slots, retain the slot order and polygon assignments.
3. For this static scanned worker, welding coincident positions at `1e-7` model units removed geometric splits while retaining loop UVs. **Do not weld deliberately separate surfaces or assume this tolerance fits another scale.** Never join regions as a shortcut.
4. Add `DECIMATE`, `decimate_type='COLLAPSE'` (default), `ratio=retained_ratio`, `use_collapse_triangulate=True`; apply it to that low copy. Explicitly triangulate before bake/export so the low tangent basis is stable.
5. Preserve appropriate smooth/sharp shading. The scanned worker uses smooth faces. Do not blindly smooth hard-surface assets or discard authored sharp boundaries.

Minimal static-mesh core, with the low object already active and selected:

```python
import bmesh
bm = bmesh.new()
bm.from_mesh(low.data)
bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-7)
bm.to_mesh(low.data)
bm.free()
low.data.update()

modifier = low.modifiers.new('High-to-low crease reduction', 'DECIMATE')
modifier.ratio = retained_ratio
modifier.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier=modifier.name)
tri = low.modifiers.new('Stable bake triangles', 'TRIANGULATE')
bpy.ops.object.modifier_apply(modifier=tri.name)
```

Loop UVs are not repacked, but decimation **interpolates them**. Expect small pointwise UV changes; at seams even a nearby surface hit can switch atlas islands. Verify saved/new logo anchors and texture alignment rather than promising identical coordinates. If the silhouette, face, fingers or large folds fail, retain more geometry in those regions or use a less aggressive candidate; a normal map cannot fix them.

Uniform per-region ratios achieved approximately the requested overall triangle ratios in this worker. Other models may need nonuniform ratios or protected regions; document the resulting total instead of mislabeling it as a vertex-retention percentage.

## 3. Atlas planning

Inspect UV occupancy, including mirrored/overlapping islands and borders. The worker's five materials reused the same three 2048 atlas images. A single shared baked normal image avoided multiplying texture allocations.

For a compatible shared atlas:

- Initialize the target to neutral tangent normal `(0.5, 0.5, 1.0, 1.0)` and set its color space to **Non-Color**.
- Add an Image Texture node using that image to every low target material. Set that node active before baking, including every material slot.
- Do not connect the new target image as a high-poly normal input. High materials keep their original normal shader untouched.
- Accumulate matching-region bakes with `use_clear=False`; do not clear the atlas for each region.
- Keep bake margins small enough for the UV layout. Sequential island padding can overwrite neighboring data. Inspect seams; for tightly packed or conflicting UV regions, bake per-region temporary images and composite valid coverage before a single controlled dilation, or use separate maps. Do not let one shared atlas silently combine incompatible overlapping normals.

For materials using different UV sets or transformed normal-map UVs, reproduce those source shader mappings during the bake and bind the resulting target map to the correct low UV set. Do not assume every image uses TEXCOORD_0.

## 4. Cycles tangent-normal bake

Use CPU for a portable baseline; GPU is optional if configured and tested. One sample suffices for the NORMAL bake; render evaluation samples are separate.

```python
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 1
bake = scene.render.bake
bake.use_selected_to_active = True
bake.use_clear = False
bake.normal_space = 'TANGENT'
bake.normal_r = 'POS_X'
bake.normal_g = 'POS_Y'
bake.normal_b = 'POS_Z'  # glTF/OpenGL +Y convention, not DirectX flipped-green
bake.cage_extrusion = 0.003
bake.max_ray_distance = 0.025
bake.margin = 2 if resolution == 1024 else 4
bake.margin_type = 'EXTEND'

# Only this high region supplies rays for this low region.
bpy.ops.object.select_all(action='DESELECT')
high.select_set(True)
low.select_set(True)
bpy.context.view_layer.objects.active = low
bpy.ops.object.bake(type='NORMAL')
```

**The distances above were tested on the approximately 1.9-unit-tall worker.** Adapt to bounds and local fold thickness for another scale. Avoid projecting through a fold onto its opposite sheet. Hide/exclude other reference/low meshes as appropriate, and restore visibility before export. The selected-to-active pair must include only matching surfaces, not all high regions indiscriminately.

### Combining existing normals correctly

The source material's original normal texture, normal-map node, strength, UV mapping and shader normal connection remain enabled on the **high** mesh. Cycles NORMAL transfer evaluates that shaded high normal and converts it into the **low** tangent basis. This transfers both existing texture detail and high-to-low geometric normal differences into one map.

On the **low** material, replace the old normal chain with:

`baked Non-Color Image Texture -> Tangent Normal Map node (correct UV layer) -> Principled BSDF Normal`

Do not add/multiply normal RGBs, feed the combined bake through the old normal a second time, or label a diffuse/AO bake as a normal map. Validate in both Blender and the actual runtime tangent implementation. If a different shader/baker does not transfer its evaluated high material normal, test the omission and use a mathematically correct tangent-basis-aware combination; do not assume baking always combines arbitrary shader nodes.

### Projection troubleshooting

- Dark slivers around zipper, collar and tight seams: inspect rays/cage first. The worker improved when extrusion dropped from 0.012 to 0.003.
- Black pixels may indicate misses, but bad projections can return nonzero **backwards-facing** tangent normals. Checking `(0,0,0)` alone missed the worker problem.
- The worker-specific fallback replaced clear misses or encoded normal blue <0.5 with the existing original normal atlas sampled at the target resolution. This restores a plausible original normal only at those samples; it is an **approximation**, since the high/low tangent bases can differ. It is not generally correct to discard every negative-Z normal on another asset.
- Use this fallback only after inspecting the cause and with compatible UV mappings. Track the texel count/fraction and disclose it. Prefer fixing cages or reducing simplification when fallback gets large. The worker used ~0.66% at 2.5% retention, ~1.20% at 1%, ~2.84% at 0.5%.
- Never fill failed normals with base color or scene shading. Do not normalize away evidence of widespread projection failure and then claim exact transfer.

## 5. Export and tangent validity

Export the low objects only; remove/hide the high reference from selection. Restore original node/mesh/material names without suffixes; preserve parent hierarchy and transforms. Use GLB, existing UVs, normals and tangents:

```python
bpy.ops.export_scene.gltf(
    filepath=str(output_glb), export_format='GLB', use_selection=True,
    export_normals=True, export_tangents=True,
    export_materials='EXPORT', export_image_format='AUTO', export_yup=True,
)
```

Check source JPEG byte hashes if unchanged textures are supposed to remain identical before compression. Save the PNG bake separately as evidence, even though it is embedded in the GLB.

Degenerate UV triangles can export a zero tangent. Run glTF validation. The worker had 0–2 such vertices in some earlier trials; an orthogonal unit tangent with valid handedness was a harmless localized fallback there, while large-scale tangent invalidity calls for geometry/UV repair. For a local fallback on a copy: choose a coordinate axis least aligned with the unit normal, take/normalize its cross product with the normal, and assign handedness consistently (the existing worker repair uses +1 only for zero/undefined tangents). Do not alter all valid MikkTSpace tangents or assume a random replacement is valid on mapped surfaces.

## 6. Reproducibility and evaluation

Render the same full-body front/back/side and clothing close-up views at identical resolution, lighting, camera and color management for raw and all trials within each renderer. Render neutral gray too, without removing the normal input. Keep renderer-specific comparisons separate: Blender and Three.js need not produce identical images to one another.

Start with a pilot before a full grid. A failed pilot should cause a measured change (cage/UV/naming/tangent fix), not repeated blind bakes. Once the workflow works, batch the small requested ladder, save logs per ratio, and do not rebake unchanged accepted variants unnecessarily.
