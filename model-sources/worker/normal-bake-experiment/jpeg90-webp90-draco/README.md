# Additional JPEG90 -> WebP90 + Draco experiment

Input: selected baked 20% / 1024 compatible worker (not raw, not an older simplified worker). Geometry already baked from the raw high-poly reference in the parent experiment.

Sequence explicitly requested:
1. glTF Transform JPEG `--formats jpeg --quality 90` on the original JPEG color and metallic/roughness atlases.
2. WebP `--quality 90 --effort 100` on all three atlases. The baked PNG normal goes directly to WebP without a JPEG intermediate.
3. Draco, default position14, normal12, UV16 quantization. Existing five region/material names and 153,983 triangles retained.

Input: 11,434,940 bytes (10.91 MiB).
Output: 2,208,128 bytes (2.11 MiB), 80.7% smaller.

Output: `sobral-worker-desktop-crease-baked-20pct-normal1024-draco-jpeg90-webp90.glb`. Byte-identical deployed copy in `public/models/`; desktop worker model URL activated in `src/core/products.js`. Mobile remains unchanged. Existing app DRACOLoader and browser WebP support suffice; no loader modifications.

NOTE: previous optimization lineage converted WebP directly from original JPEG, not through JPEG90 (see worker source README). This new copy deliberately uses the user's requested sequential JPEG90 -> WebP90 path; it incurs two lossy encodes on existing JPEG atlases. Quality90 is an encoder setting, not a guarantee of 90% perceived quality. PNG normal has one lossy WebP encode. GPU texture memory remains uncompressed RGBA/mipmap allocation; WebP reduces downloads, unlike UASTC.

Validation: glTF Transform reports zero errors. Browser loaded all five meshes at localhost:5173/?product=sobral_worker, confirmed triangle count, 1024 normal maps, UVs, material recoloring and canvas-compatible decoded normal image. No page errors. Screenshot in `local-customizer.png`, structured checks in `browser-check.json`. Production build passes with its existing chunk-size warning.

Output SHA256: `d9341fbb8dbc309aac564fe8b5b1761994c568991f38d99d83651e0e1b1c630d`.
Original raw SHA256 still `60616a560f07b7ad9ba7a143f47e39f28d6236f7c3dfd3cc7d9e9044d74d4074`.
