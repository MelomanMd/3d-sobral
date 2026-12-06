# Active desktop trial: 5% / 1024

Input: `../variants/worker-desktop-crease-baked-05pct-1024.glb`, previously baked from raw desktop high-poly reference.

Same treatment as the 10% and 20% trials: existing JPEG atlases re-encoded at quality90, all textures converted to WebP quality90 effort100 (baked PNG normal directly to WebP), then Draco default position14, normal12, UV16.

Output: `sobral-worker-desktop-crease-baked-05pct-normal1024-draco-jpeg90-webp90.glb`, copied into public/models and activated as desktop sobral_worker model URL. Mobile, source and previous trial copies unchanged.

Geometry: 38,492 triangles; 31,535 render vertices. File: 1,470,996 bytes (1.40 MiB).

Validation: glTF Transform zero errors. Actual local customizer loads all five meshes with UVs and 1024 normal maps, correct triangle count and no browser page errors. Production build passes. Evidence: `05pct-validation.txt`, `05pct-browser-check.json`, `05pct-local-customizer.png`.

Earlier visual evaluation showed increased zipper/pocket UV interpolation artifacts at this reduction. Activated for user evaluation, not as a revised >=95% quality claim.

Rollback URLs: replace `05pct` in the active desktop model filename with `10pct` or `20pct`; both files remain in public/models.
