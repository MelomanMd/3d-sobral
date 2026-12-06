# Findings

- Raw desktop source: 769,946 triangles, 426,117 glTF vertices, five mesh/material regions, no parent nodes/rig/animation. POSITION/NORMAL/TEXCOORD_0 are float32; no tangents, skinning or vertex colors.
- Fabric (273,394 triangles) and trousers (266,107) account for 70.1% of geometry. Neutral (face/hands) 128,475; helmet 52,972; boots 48,998.
- Attributes occupy 13,635,744 bytes (positions 5,113,404; normals 5,113,404; UV 3,408,936), plus 8,627,532 index bytes (uint16 on helmet/boots, uint32 on fabric/neutral/trousers). UV-seam vertex duplication is substantial.
- All five materials share the SAME 2048 atlas triplet: JPEG normal, base color, metallic/roughness. Bake to one shared atlas to avoid multiplying texture memory. Existing high-poly normal node must stay connected during selected-to-active NORMAL bake, so the final tangent map transfers both original normal detail and geometry normals.
- Original fragmented UV islands must remain for logo placement and color map compatibility. Merge coincident geometry vertices before collapse; loop UVs stay intact. Do not unwrap/repack or join regions.
- Current viewer configures DRACOLoader only: no MeshoptDecoder or KTX2Loader. Meshopt/UASTC outputs are evaluation assets, NOT compatible drop-in replacements without future loader configuration. Provide ordinary GLB too; do not edit app.
- KTX tools were not initially installed. Official KTX-Software 4.4.2 arm64 package was downloaded/extracted to /tmp; no system install required. glTF Transform 4.5.1 invokes `ktx`.
- All 25 exported GLBs passed glTF Transform validation after repairing 0–2 zero-length tangents per variant (degenerate UV triangles). The selected 20% outputs required zero repairs. Compressed extensions are not fully inspected by the validator; actual Three.js decode/render tests cover them.
- Base-color and metallic/roughness JPEG bytes are preserved EXACTLY, verified by SHA256 in every non-all-UASTC output.
- Three.js cross-check rejects 5% (mean foreground SSIM ~0.923, visible zipper UV distortion) and conservatively rejects 10% (~0.945). Select 20%/1024 as smallest tested candidate passing >=0.95 foreground SSIM in all four browser views; final compressed mean 0.95894, worst 0.95467. This proxy is NOT a claim of measured human 95% perceived quality.
- Selected normal-only UASTC remains canvas-compatible for logo color-atlas editing. All-UASTC base-color texture is not CanvasImageSource, so even with KTX2Loader it breaks the current canvas compositing assumption; reject for this workflow.
- Meshopt requires MeshoptDecoder; UASTC additionally needs KTX2Loader and Basis transcoder. Present app has neither. Plain GLB is the no-loader-change deliverable; no app changes performed.
