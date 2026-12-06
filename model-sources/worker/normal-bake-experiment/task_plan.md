# Worker normal-bake experiment

## Goal
Optimize only desktop raw worker, retaining customization, compare 5/10/20/30% geometry with 1024/2048 tangent normal bakes, Meshopt and optional UASTC; select smallest visually acceptable result.

## Phases
1. Complete: inspect source, topology/UV/materials and renderer support.
2. Complete: simplify, transfer existing + geometric normals, export eight variants.
3. Complete: compressed all eight variants, tested UASTC, rendered/compared in Blender and Three.js, validated all 25 GLBs, selected 20%/1024, published compatible and compressed recommended copies.
4. Complete (subsequent user requests): activated compatible20%, then JPEG90/WebP90/Draco20%,10%,5%; originals preserved.
5. Complete: three raw-reference bakes at2.5%,1%,0.5%, all1024; same JPEG90/WebP90/Draco; all six plain/final GLBs validate; actual-app recolor/logo/render/mobile/fallback tests and build pass. Default desktop now2.5%, dev-only workerTrial comparison links available.

## Next Step
None. Deliver three comparison links and measurements; 5% and earlier copies remain available.

## Constraints
Original SHA256: 60616a560f07b7ad9ba7a143f47e39f28d6236f7c3dfd3cc7d9e9044d74d4074
Original experiment did not alter app/source models. Subsequent user requests authorize desktop product activation and dev-only worker trial comparison URLs. Preserve raw source, previous copies, mobile and unrelated products. Model experiment artifacts stay here; explicitly activated runtime copies go in public/models.
95% perceived quality is a judgment, not equivalent to SSIM.

## Errors
- Planning-memory helper unavailable: memoryDir configuration absent. Use isolated experiment folder for planning records instead.
- Pilot bake showed dark slivers: smaller extrusion plus original-normal fallback on backwards projections (<1% atlas texels) corrected them. No lighting/color baked.
- KTX tools not installed: extracted official 4.4.2 package under /tmp, copied dylib into its relative tools/lib folder (no system installation).
- glTF Transform UASTC decodes Meshopt: corrected ordering to UASTC then Meshopt, once per final artifact.
- Render analysis first rerun encountered contact-sheet file: now filters directories.
- Chrome absent: downloaded isolated chrome-headless-shell under /tmp.
- Initial recolor pixel test ran from close-up (boots invisible): corrected to full front view before testing each component.
- Validator found 0–2 zero tangents on degenerate UV triangles in nonselected variants: repaired unit tangents, recompressed, revalidated all 25 outputs successfully; selected needs no repair.
- Browser GPU accounting initially deduplicated by shared ArrayBuffer: corrected to BufferAttribute/InterleavedBuffer identity, matching actual upload allocation and file buffer-view estimate.
- Browser exposed lower-ratio UV distortion: revised provisional 5% candidate to final 20%/1024. Selected compressed scores >=0.95 foreground SSIM in every view.
- Aggressive-trial test initially flatMapped a Set without spreading it: corrected test to iterate material objects.
- Mobile regression test shared browser storage with desktop tests and did not consistently select mobile; verified in a separate fresh context with explicit mobile emulation. Final test confirms existing mobile URL response200. No mobile application behavior modified.
