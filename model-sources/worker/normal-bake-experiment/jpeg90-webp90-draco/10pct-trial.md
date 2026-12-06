# Active desktop trial: 10% / 1024

User requested the next higher geometry-reduction trial after 20%.

Input: `../variants/worker-desktop-crease-baked-10pct-1024.glb`, previously baked from original raw desktop reference at 10% triangle retention / 1024 normal resolution.

Processing: existing JPEGs re-encoded quality90, then all textures WebP quality90 effort100 (baked PNG normal directly to WebP), followed by Draco normal12/UV16/default position14 quantization.

Output: `sobral-worker-desktop-crease-baked-10pct-normal1024-draco-jpeg90-webp90.glb`, copied into public/models and selected as desktop `sobral_worker` URL. Mobile and 20% copy unchanged.

Final: 76,989 triangles, 54,946 exported vertices, 1,732,132 bytes (1.65 MiB). About half the triangles and 21.6% fewer download bytes than the 20% JPEG90/WebP90/Draco version (2.11 MiB).

Earlier uncompressed browser evaluation had mean foreground SSIM ~0.945 vs raw and showed more zipper/UV interpolation differences than 20%; this trial is for user visual evaluation, not a new claim of >=95% quality.

Checks: zero GLB validation errors; actual local page loads all five regions with UVs and 1024 normal map, correct triangle count, zero page errors. Production build passes. Evidence: `10pct-validation.txt`, `10pct-browser-check.json`, `10pct-local-customizer.png`.

To revert, restore the desktop product URL to `/models/sobral-worker-desktop-crease-baked-20pct-normal1024-draco-jpeg90-webp90.glb`.
