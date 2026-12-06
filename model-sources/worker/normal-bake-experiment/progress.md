# Progress

- Created isolated experiment directory; recorded original SHA256 and pre-existing working-tree changes.
- Planning helper could not initialize because memoryDir is unset; planning files kept here instead.
- Inspected raw GLB JSON and imported with Blender 5.3.0; saved reference.blend and inspection reports.
- Extracted three original JPEG atlases for inspection. Confirmed all region materials share atlas triplet.

- Generated eight variants at 5/10/20/30% × 1024/2048 using original-reference selected-to-active normal baking; kept existing high normal shaders active. Original atlas color/roughness JPEG bytes are unchanged.
- Reviewed pilot close-ups; reduced cage extrusion and retained source normals on backwards projection samples (<1% atlas). Fixed material/mesh names to exactly match source and preserved UV atlas, regions and node transforms.
- Rendered 72 matched Blender views (original color + clay). Computed foreground SSIM/MAE and silhouette IoU rather than background-dominated scores.
- Ran fixed glTF Transform compression matrix: eight Meshopt, eight Meshopt+normal UASTC, plus one all-UASTC diagnostic. Corrected transform ordering (UASTC before Meshopt).
- Downloaded isolated KTX and Chromium tools to /tmp; analysis deps in /tmp venv. No package.json/lock or system application changes.
- Cross-checked actual exported assets in Three.js; provisional 5% candidate rejected for UV/zipper artifacts. Final selected 20%/1024 normal-only UASTC: 153,983 triangles, 98,507 render vertices, 6.27 MiB, estimated 46.76 MiB GPU, mean foreground browser SSIM 0.95894, min 0.95467.
- Every tested region independently recolors with visible pixel changes. Both surface decal and UV/canvas logo edits work on selected assets. All-UASTC base-color cannot be canvas-edited and is explicitly rejected.
- Three.js GPU byte accounting reviewed and fixed to reflect attribute upload identity rather than underlying ArrayBuffer. Estimated textures use actual ASTC mip allocation when available; exclude renderer/driver/CPU overhead.
- Validation found 0–2 zero tangents on a few nonselected variants; explicit orthogonal unit fallback repaired these. Selected 20% needs zero repairs. Recompressed and rerendered final outputs, all 25 GLBs validate without errors. Validator cannot deeply inspect all extensions; browser decodes/renders confirm Meshopt/KTX2 support with configured loaders.
- Final phase review traced raw import -> per-region reduction -> high-normal bake -> tangent export/repair -> UASTC -> Meshopt -> actual renderer -> recolor and logo tests -> comparison/report. No generalized optimization framework or application changes introduced.
- All Python files syntax-checked, Node script checked, shell script checked. Recommended files are byte-identical copies of validated matrix outputs. SHA256SUMS manifest recorded. Original raw SHA256 unchanged: 60616a560f07b7ad9ba7a143f47e39f28d6236f7c3dfd3cc7d9e9044d74d4074.
- Deliverables complete: README.md, comparison front/back/side/close-up images, selected contact sheet, machine-readable metrics, fixed experiment scripts, all requested variants and two recommended copies. Existing user modifications remain untouched. No background server/browser process left running.

## Additional aggressive trials requested by user
- User accepted 5% visually and requested three more aggressive attempts with exactly the same approach. Chose 2.5%,1%,0.5%, all1024; none derived from the 5% mesh.
- Extended fixed bake filename formatting to avoid fractional percentage collisions, preserving all existing integer-ratio names. Same raw-derived reference.blend, existing high normal input, UV/material regions and selected-to-active bake; no method change.
- Created three plain bakes and 24 matched Blender renders, followed by JPEG90 existing JPEGs -> WebP90 all images (PNG normal direct), then Draco normal12/UV16. All six plain/final GLBs validate with zero errors; originals and earlier trial files untouched.
- Measurements: 2.5%=19,242tri/18,491vertices/1,328,776bytes; 1%=7,692tri/9,474vertices/1,218,804bytes; 0.5%=3,844tri/5,807vertices/1,164,116bytes.
- Added worker-only dev query allowlist after scan template construction; defaultdesktop2.5%, comparison URLs allow20,10,5,2.5,1,0.5. Unknown query values fall back. Mobile URL untouched; dev hook stripped in production build.
- Actual localhost tests pass for 5%baseline +3new: expected geometry, five regions and UVs,1024normal maps, four independently functional red/blue controls with pixel changes and untouched neutral, actual app updateDecals chest-logo projections. Front/back/left/closeup and logo evidence saved.
- Test-only corrections: spread material-role Sets in flatMap; isolate mobile regression test in fresh context with explicit mobile/touch viewport to avoid desktop storage contamination. Final mobile GLBresponse200 confirmed; all browser pages close in finally.
- Visual review of actual-app comparison:2.5% remains close at normal distance;1% more angular,0.5% clearly faceted face/gloves. No new >=95%quality claim. Original-normal projection fallback rises to1.198%/2.837%atlas texels at1%/.5%; disclosed.
- Phase review traced raw-reference bake -> separate fractional outputs -> same texture/Draco sequence -> public copies -> dev-only allowlist -> application rendering/customization. No unrelated application behavior or model changes. Public bytes equal experiment bytes. Build passes with existing chunk-size warning; DEV query absent from generated JS. Source SHA256 still60616a560f07b7ad9ba7a143f47e39f28d6236f7c3dfd3cc7d9e9044d74d4074.
- Results documented in jpeg90-webp90-draco/aggressive-trials.md, aggressive-metrics.json and aggressive-browser-checks.json. User dev server remains running; no background test processes retained.
