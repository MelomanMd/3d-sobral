# Local model import — 2026-11-09

Source: `~/Downloads/all files/*_klein.glb`. Original GLBs remain in `public/models`; updated catalog entries use new filenames to avoid stale browser caches and allow rollback.

| Catalog item | Source | Old triangles | New triangles |
| --- | --- | ---: | ---: |
| 1750 | hose_1750_grau_klein.glb | 347,628 | 300,004 |
| 3340 | sweatshirt_pro_dgrau_klein.glb | 86,542 | 700,000 |
| 3362 | sweatjacke_reissverschluss_schwarz_klein.glb | 99,960 | 300,128 |
| 4890 | jacke_4890_klein.glb | 144,680 | 299,999 |
| WHE00113 | Original sobral-whe00113.glb restored | 297,072 | 297,072 |
| 1751 (new) | hose_1751_schwarz_klein.glb | — | 214,795 |
| HAKRO Polo (new) | hakro_polo_blau_klein.glb | — | 300,415 |
| Worker original | sobral-worker.glb (unchanged) | 760,748 | 760,748 |

Counts are triangles, not pre-triangulation Blender polygons. Original worker SHA256: `02ca9f580ae04363084dffc1660cb875f5604744741a70f51168b342faf01938`.

The original worker has four source meshes (five at runtime after the existing boots split). The single-mesh comparison import was removed at the user's request, including its GLB and catalog entry. Saved catalog data cannot resurrect the removed product; a stale active product selection falls back to an existing item.

## Constraints

Imported models have baked textures and one editable body material (`Material_0`, or `helm` for the helmet). Explicit `colorMaterials` bindings connect that material to the primary picker. Its base-color texture is converted once to a neutral luminance detail map so the original blue/black does not multiply the selected hue; normal and roughness maps are retained. Separate labels keep their original textures. There is no independently editable collar, sleeve or strap in these scans.

`src/core/materialColors.js` is the shared source of truth for material-to-color bindings. UI controls are filtered against actual loaded materials. The legacy texture-generated shirt exposes only the selected pattern's used zones (`PATTERNS.colorZones`): raglan/hex have primary, accent and collar; solid has primary and collar; Vexa/racing/gradient additionally use secondary. Switching patterns resets an unavailable active picker to a valid zone. Multi-mesh products do not show nonfunctional procedural patterns. The original worker retains its four separate controls and untouched face/skin texture. The KASK helmet was reverted to the original segmented `sobral-whe00113.glb` after the scan's appearance and loss of independent parts were rejected. It has three working color controls (shell; accent hardware/embossing; straps/headband/dark hardware), retains its component visibility toggles, and bypasses scan texture normalization.

Garment print-zone positions and old reference preview images have not been recalibrated; these require separate visual validation.

The unused imported helmet scan requires Draco; decoder files remain locally available in `public/draco` for compressed model support. The active original helmet does not use the scan.

## Loading feedback and duplicate-load fix

`ModelLoadingIndicator` covers the viewport during download and preparation. It reports real bytes/percent when Content-Length is available, switches to an indeterminate preparation stage, and hides only after the first rendered frame. Network/processing errors offer Retry. Stale callbacks cannot overwrite the latest selection's status; unused parsed models are disposed.

Dropdown selection previously called the switch handler twice: via catalog listeners and an explicit callback. The explicit callback was removed, and stale asynchronous product switches are ignored. Geometry and texture resolution are not reduced. Imported garment files remain approximately 9–27 MB, so first-load download/parsing cost still exists.

`node tests/model-loading.mjs` checks a delayed first load, progress/preparation, exactly one load per dropdown selection, rapid switching, and simulated download failure followed by successful retry.

## Build and test

```sh
bash '/Volumes/WORK/var/www/sobral-magento/scripts/build-customizer.sh'
cp -R dist/. '/Volumes/WORK/var/www/sobral-magento/pub/customizer/'
node tests/model-import.mjs
```

Browser test loads all 12 catalog products at `http://localhost:8080/customizer/`, changes every available picker to red and blue, checks bound material colors, validates actual UI attributes, confirms neutral texture detail maps on scans and the original worker's unchanged face/skin, and checks that the removed comparison product cannot reappear from local storage. For all six procedural patterns it renders a baseline texture and changes each of the four possible color fields independently: visible fields must change pixels and hidden fields must not. It verifies switching away from an active unsupported color zone resets the picker, then selects the last dropdown item and checks that reopening retains scroll and keeps the active item visible. Requires local Google Chrome and the project's Puppeteer dependency.

# Figure scans: Garten- & Landschaftsbau, Strassenbau, Sanitär, Schreiner, Elektriker — 2026-11-25/30

Source: `~/Downloads/drive-download-20261125T185643Z-1-001` (`02-gaertner_web2-optimized.glb`, `02-strassenbau_web.glb`; `01-gaertner_web.glb` is the same scan without the "HH workwear" print on the back of the hood; the client chose nr2 for that print). Each is one photogrammetry body with one baked texture (Strassenbau also has separate hands and shoe meshes). Sanitär (2026-11-26): `~/Downloads/sanitaer_web.glb`, body + hands + two shoes + two untextured sleeve cuffs (`Aermelbund`). Schreiner & Elektriker (2026-11-30): `~/Downloads/schreiner_web.glb` (body + baseball cap + hoodie/vest ensemble) and `~/Downloads/elektriker_web.glb` (body `Figur` + separate standalone helmet mesh `Helm`).

They are split the same way as the original `sobral-worker.glb` (Antigravity session 2026-11-05, `export_worker_flawless`): `Worker_helmet`, `Worker_fabric_primary`, `Worker_trousers`, `Worker_boots`, `Worker_neutral` (+ `Worker_neutral_hands`). The viewer's existing worker logic drops the base-colour texture of the recoloured roles and keeps normal/roughness maps; face, hands and hair keep their texture. Reflective tape and printed logos on the clothes therefore disappear, as on the original mannequin.

```sh
blender --background --python scripts/build_scan_figure.py -- gaertner    <src>/02-gaertner_web2-optimized.glb public/models
blender --background --python scripts/build_scan_figure.py -- strassenbau <src>/02-strassenbau_web.glb          public/models
blender --background --python scripts/build_scan_figure.py -- sanitaer    ~/Downloads/sanitaer_web.glb             public/models
blender --background --python scripts/build_scan_figure.py -- schreiner   ~/Downloads/schreiner_web.glb            public/models
blender --background --python scripts/build_scan_figure.py -- elektriker  ~/Downloads/elektriker_web.glb           public/models
```

Rules (presets in the script): height bands for head/helmet, jacket, trousers and shoes; exposed skin from the texel under each face (only near head and hands); jacket/trouser and trouser/shoe borders follow the strongest crease inside a band (minimax watershed), with separate front/back jacket hem heights and a sleeve rule for cuffs beside the hips; the Gärtner's black T-shirt in the open jacket stays neutral; islands under 300 faces merge into their neighbours. The Gärtner's hood print is copied into `Worker_neutral_logo` (jacket faces under the print, 1.5 mm outwards, own cropped PNG with alpha = print only, material `neutral_logo`, BLEND), so it stays visible in every jacket colour; GLB images export as AUTO so the base textures stay JPEG. Sanitär: the grey hoodie under the jacket stays neutral; the cap is the helmet role (`helmet_skin_max_y` keeps the cap's grey back mesh from being read as hair, `head_fabric_max_z` keeps dark neck hair out of the navy hood); the cuffs become `Worker_fabric_primary_cuffs` with material `fabric_primary_cuffs` and glTF extra `sobralRole: fabric_primary` (exported with `export_extras`), so they recolour with the jacket; the yellow-green accents and black knee pads take the jacket/trouser colour. Schreiner: baseball cap is the helmet role (`helmet_z: 0.795`, `helmet_skin_max_y: 0.04`); upper body (hoodie + vest ensemble) recolours as `Worker_fabric_primary`, trousers as `Worker_trousers`, boots as `Worker_boots`, face/neck/hands remain neutral. Elektriker: standalone `Helm` mesh becomes `Worker_helmet` directly with material `helmet`; hooded jacket is `Worker_fabric_primary`, two-tone trousers are `Worker_trousers`, shoes are `Worker_boots`, face/neck/hands remain neutral.

| Model | Desktop | Triangles | Mobile (`-mobile.glb`) | Triangles |
| --- | ---: | ---: | ---: | ---: |
| sobral-scan-gaertner | 3.5 MB | 300k | 1.2 MB, textures 2048/1024 | ~130k |
| sobral-scan-strassenbau | 7.1 MB | 387k | 2.0 MB, textures 2048/1024 | ~140k |
| sobral-scan-sanitaer | 6.4 MB | 390k | 1.9 MB, textures 2048/1024 | ~180k |
| sobral-scan-schreiner | 2.4 MB | 300k | 1.1 MB, textures 2048/1024 | ~117k |
| sobral-scan-elektriker | 4.3 MB | 380k | 1.4 MB, textures 2048/1024 | ~159k |

Catalog: `sobral_scan_gaertner` (beanie as the helmet role, card "Mütze"; jacket, trousers, shoes; the beanie's leather labels keep their texture), `sobral_scan_strassenbau` (helmet, jacket, trousers, shoes), `sobral_scan_sanitaer` (cap as the helmet role, card "Kappe"; cap zones via `scanZones({ helmetScale: 0.4, helmetLift: 0.012 })`), `sobral_scan_schreiner` (cap as helmet role, card "Kappe"; cap zones via `scanZones({ helmetScale: 0.4, helmetLift: 0.012 })`), and `sobral_scan_elektriker` (helmet, jacket, trousers, shoes; helmet zones via `scanZones({ helmet: true })`), all `silhouette: 'worker'`. Scan products set `smoothDecalNormals`: the viewer averages the face normals of a cross of nine rays around the hit and uses a 10 cm decal depth, so prints on folded scan surfaces are not tilted or clipped. Text/logo zones use the panel keys (`chest_left`, `helmet_front`, `trousers_thigh_left`, …) with rays aimed at the matching `Worker_*` mesh; checked visually for helmet front/side/back, chest, back, sleeve, thighs and back pocket.

# 3300 T-shirt neck rib — 2026-12-03

The original `3300__neck_rib` was a flat single-sided ribbon lying exactly on the body's neckline: the body showed through it and broke it up at the shoulder seams (visible in grey/contrast trim colours). `scripts/rebuild_3300_neck_rib.py` replaces it with a continuous rounded band (outer face 1.5 mm above the body, rolled crest over the cut edge, 14 mm neck tape inside), sampled from the body with rays and smoothed around the neck. The shoulder seams are sharp ridges in the body, so the band kinked over them: the body faces around the neck are now subdivided (body ~8.4k → ~18k vertices per panel, GLB 1.7 → 2.7 MB) and pressed below the band, fading out over 3 cm along the shoulder. The neck topstitch that poked out as broken pieces along the edge is removed; the shoulder topstitch is pressed under the band. Sleeves, hems, materials and textures are unchanged; the catalog now loads `sobral-3300-v2.glb`, the original stays for rollback and is the script's input.

```sh
blender --background --python scripts/rebuild_3300_neck_rib.py -- public/models/sobral-3300.glb public/models/sobral-3300-v2.glb
```

# 3366 hoodie hood lining, neck tape and cuffs — 2026-12-03

In the source model the hood lining (`3366__hood_inner`) lay within ±1 mm of the outer hood, the neck tape (`3366__neck_rib`) ran through the body panels and the sleeve ends lay on the same surface as the rib cuffs. In a contrast colour this rendered as a staircase in the hood, a broken red ring inside the neck and a dashed cuff seam. `scripts/fix_3366_hood_cuffs.py` moves only vertices: the lining to 2.5 mm inside the outer hood (along its own normals, outer layer found by a ray behind each vertex), the neck tape 1.2 mm inside the body, and the sleeve ends 1.5 mm inside the cuffs. Topology, UVs, normals and materials are unchanged; the catalog loads `sobral-3366-v2.glb`, the original stays as the script input.

```sh
blender --background --python scripts/fix_3366_hood_cuffs.py -- public/models/sobral-3366.glb public/models/sobral-3366-v2.glb
```
