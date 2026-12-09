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

# Scan photo as material: clean second UV + zone map (Strassenbau) — 2026-12-06

Jacket (`Worker_fabric_primary`) and trousers (`Worker_trousers`) keep the scan
geometry and photo; no polygons or colours are edited by hand. Their colour comes
from maps made in Blender:

1. `scripts/unwrap_scan_garments.py` adds a clean second UV (`SobralUV`,
   TEXCOORD_1): each part (torso, hood, sleeves, legs) is unrolled around a
   fitted vertical centre curve, so bands are horizontal strips. Inward faces go
   to the lining spot (`keep_uv`, top strip; primary colour, flat) only when an
   outer surface covers them; inward faces in creases on the outside keep
   their garment uv (otherwise they show as dark specks). Face-painted
   faces go to a separate secondary spot (`sec_uv`).
   Writes `assets-src/strassenbau-{bake,parts,layout,labels}`. The mobile GLB
   reuses the desktop layout and part labels (4th argument), so both share one
   set of maps.
2. `scripts/author_garment_mask.py` writes
   `public/models/masks/strassenbau-zones.png`, RGB = primary fabric /
   reflective tape / secondary (navy-black contrast panels). The remainder,
   1 - R - G - B, keeps the photo (small prints). It also writes
   `strassenbau-zones-shade.png`, the fold shading normalised per zone
   (value = shade / 1.25).
   - Bands: per-block centre measurement, robust local-linear fit, and strips of
     median width. The hood band is measured transposed.
   - Panels: dark navy/black texels, extended past the part edges (seams), then
     opening (6 px: drops crease lines and narrow scan shards), area filter,
     closing, hole fill and outline smoothing. Auto piping is off.
   The lining spot is secondary.
3. Viewer (`fabricMask.format: 'zones'`): primary = palette colour, secondary =
   the palette entry's `secondary`. Without one, the panels keep the photo. Tape
   is a fixed silver (`tapeColor`). All are multiplied by the shading map.

Hand fixes are kept as data, not hand-edited pixels, so a rebuild keeps them.
The point lists are picked in the viewer by raycasting screen polygons.
- `assets-src/strassenbau-paint.json`: uv1 samples (glTF orientation, v down).
  The mask script paints them as discs and closes them into a solid area with
  smooth edges. Isolated samples are dropped (thin seam faces whose uv1 lies
  far away). `keep_white` keeps white lettering inside the area (SYMC piping).
- `assets-src/strassenbau-facepaint.json`: 3D points (mesh-local glTF, y up).
  The unwrap script moves the faces near them to the secondary spot. Points
  carry the surface normal, so folded layers underneath are not painted. This covers
  places where the layout overlaps itself (folded collar over the shoulder) and
  thin seam faces. `outline_points` give the smooth outline through
  `<prefix>-outline.json`; `only_reuse_layout` applies a region only to the
  mobile mesh.
- Waist rule: no secondary in the top 10 cm of the trousers. Dark texels there
  are the jacket hem's shadow.

Both PNGs are plain images and can be retouched in a paint program. Bump `?v=`
in `products.js` after regenerating.

```sh
blender -b --python scripts/unwrap_scan_garments.py -- public/models/sobral-scan-strassenbau.glb public/models/sobral-scan-strassenbau-uv1.glb "$PWD/assets-src/strassenbau"
blender -b --python scripts/unwrap_scan_garments.py -- public/models/sobral-scan-strassenbau-mobile.glb public/models/sobral-scan-strassenbau-mobile-uv1.glb /tmp/mobile "$PWD/assets-src/strassenbau-layout.json"
blender -b --python scripts/author_garment_mask.py -- "$PWD/assets-src/strassenbau" "$PWD/public/models/masks/strassenbau-zones.png"
```

## Clean-up passes added 2026-12-06 (after the zone map)

`author_garment_mask.py`:
- Panels get a square close/open (`SEC_RECT`) and per-row/per-column edge straightening (`PANEL_STRAIGHT`) instead of round blurring, so they come out as cut pieces with straight edges.
- The back-of-leg panels are split by the unwrap seam into one piece on each side of the leg chart. `align_seam_panels` gives both pieces a common top and bottom, otherwise the seam shows a saw edge.
- A panel next to a reflective band is closed up to the band (`TAPE_GAP`).
- Hand-painted strokes with `"shape": "band"` (the SYMC strip in `strassenbau-paint.json`) are replaced by a constant-width band along a fitted centre line.
- Tape pattern: the tape shade is kept unblurred and its range widened (`SHADE_TAPE`, shader clamp 0.75–1.25), so the light line pattern shows. `TAPE_PATTERN` (fabric-coloured gaps as primary) is off: it rendered as specks.

`unwrap_scan_garments.py` (it reads `public/models/masks/strassenbau-zones.png`, so build the zone map first and rerun the unwrap after a zone-map change):
- Weld: `remove_doubles` before export closes the split seams of the scan that showed as dark lines (`WELD_DIST` 0.4 mm desktop, `WELD_DIST_MOBILE` 1.2 mm).
- Folded faces (tiny in uv1, large in 3D) at a panel edge go to the lining spot (primary).
- 3D majority vote (`SPIKE_VOTE_*`): faces near a panel edge that are wholly on the wrong side (wedges, holes) take their neighbours' zone. Faces the edge runs through keep their texture, so the edge stays smooth. The old rule "long face across an edge → primary" (`SPIKE_LONG`) is off: it cut teeth into areas with big faces (calves).
- Mobile (`MOBILE_FROM_DESKTOP`): the coarse mesh's own layout is noisy. Each mobile face takes its zone from the nearest desktop faces on the same surface (within `MOBILE_MATCH_M`). Build the desktop GLB first.

Order: author zones → desktop unwrap → mobile unwrap.

### Further passes (same day, after a visual QA round)

`author_garment_mask.py`:
- Waistband (`WAISTBAND*`): the navy waistband is only navy at the back. It is found column by column in the top `WAISTBAND_H` px of each leg chart (columns with more than `WAISTBAND_FRAC` dark navy), with runs shorter than `WAISTBAND_RUN` closed or dropped. `WAIST_MM` is 0 for these trousers.
- Free tapes (`FREE_TAPE*`): grey pieces that the band fitter does not cover (shoulder tapes, short tape ends) become tape.
  - A piece has to be solid mid-grey. Curved pieces such as the shoulder arcs pass with a lower box fill when a thick core survives a 3 px erosion.
  - Pieces with mostly navy around them are rejected: those are piping lines in a panel.
  - A crack of up to `FREE_TAPE_BRIDGE` px between a band and a cut-off edge piece is closed.
- Keep prints: white islands from `KEEP_MIN_AREA` (250 px) up are kept; smaller ones are specks under the tapes.
- Painted secondary band strokes clear tape inside themselves (their print letters are not tape). They also grow up to `PAINT_GROW` px into adjacent dark texels, because the hand polygon rarely covers the whole strip.

`unwrap_scan_garments.py`: folded faces are voted on but do not vote. They are large in 3D, so with their area as a weight a few of them kept each other primary (holes in the SYMC strap).
- Rejected piping pieces are added to their navy panel. Grey pieces under 300 px (`FREE_TAPE_MIN`) are not tapes.
- Mobile: the 3D vote is off (`MOBILE_VOTE`). DESKTOP-MATCH recolours a whole mobile face only when the desktop agrees at every corner too. Otherwise big faces poke navy or primary teeth across a panel edge.

### Collar and print passes (round 3 of QA)

- `author_garment_mask.py`, `FREE_TAPE_ROUND`: where a straight-fitted band meets a free tape piece (the photo tape bends at the armpit), the step is rounded off.
- `unwrap_scan_garments.py`, PHOTO-FACE (desktop only):
  - Linings are squeezed into slivers in the layout, so the zone map cannot hold their colour. Linings here means inward-facing faces, plus the collar and hood rim above `PHOTO_FACE_Z`.
  - A lining face that is navy in its own scan photo goes to the secondary spot. It needs nothing in front of it within `PHOTO_FACE_COVER` (doubled layers) and mostly navy neighbours (`PHOTO_FACE_AGREE`).
  - The opposite direction (yellow photo → primary) is off: the per-face photo is noisy and made specks.
  - On mobile, DESKTOP-MATCH carries the result over.
- PRINT: faces that face paint sends to the secondary spot, but whose layout uv lands on a print (SYMC letters), keep their layout uv.
- DESKTOP-MATCH never flattens a mobile face that lies on print texels.
- `SEC_GAP`: a bay or gap of up to 2×`SEC_GAP` px between navy pieces is closed where the photo is dark (mx < 0.35) and not hi-vis fabric. Thin yellow piping lines inside a panel do not count as fabric (they split the calf panel).
- `PANEL_KEEP_THICK`: row/column straightening cuts notches into non-convex (J/L-shaped) panels. Thick parts of the panel that it removed are put back.
- Free-tape fragments: pieces from `FREE_TAPE_MIN_FRAG` px that touch an accepted piece are kept. Pieces split by a broken stretch of grey are joined where the photo is grey-ish (`FREE_TAPE_FRAG_GAP`).
- PHOTO-FACE drops isolated flips: a flipped face stays navy only if its neighbourhood ends up mostly navy. Otherwise a shadow stripe in the photo becomes a dark dot.

### Collar edges and chest tape (round 7 of QA)

- `unwrap_scan_garments.py`, SMOOTH (desktop only; mobile gets it through DESKTOP-MATCH):
  - The edges of navy face-paint areas (collar lining, chest panel) mix three kinds of faces: faces snapped to the navy spot, faces snapped to the primary spot, and textured faces. That made them ragged.
  - An area-weighted majority filter on the surface (same side, radius `SMOOTH_R`) runs within `SMOOTH_NEAR` of navy face paint. It removes slivers and notches narrower than the radius and leaves real panel edges in place. Tape and print faces neither vote nor change.
  - Scan units: the figure is about 0.75 units tall, so 0.010 is about 7 screen px in the QA captures.
  - Fold strips are faces with almost no neighbours on their own side. They vote with all neighbours and flip only on a clear majority (`SMOOTH_FOLD_*`).
  - `SMOOTH_PHOTO_KEEP` (off): would stop the filter from painting navy any face that is clearly yellow in its own scan photo. The per-face photo is unreliable on this jacket, and the setting undid most of the edge cleanup. The yellow zip placket is navy in the zone map / face paint itself, so it needs its own fix there. The reverse (`SMOOTH_PHOTO_PRI`, yellow photo → primary) is off: the per-face photo is yellow over large navy areas and broke the panels up.
  - Doubled layers (`SMOOTH_LAYER*`): a face lying a few tenths of a mm over or under navy face paint, facing the same way with overlapping footprints, takes navy. Otherwise it pokes through as a primary line. Opposite-facing layers are not touched (collar outside vs navy lining).
- `author_garment_mask.py`:
  - `BLEED` is 16 px (was 6), so mipmaps no longer average the empty background (primary) into chart edges. Past `SEC_EDGE` the bleed ring keeps the plain bled colour.
  - `FREE_TAPE_SIDE` (off): drops a free tape piece lying along the long side of a fitted band. On this scan those pieces are the real tape flaring over folds (QA showed the 270°/90°/315° chest tape ends cut short), so it stays off.
  - `FREE_TAPE_LINE`: a straight free tape (its long edges mostly on a line) gets both edges put on the fitted lines. No piece qualifies on this scan; it is kept for other scans.

### Zip placket (round 8 of QA)

Between the navy chest yoke and the black shirt the jacket has a hi-vis
placket about 20 mm wide (scan units). The yoke face paint, its outline
stroke and the SMOOTH filter all swallowed it, so it rendered navy.
`unwrap_scan_garments.py` now finds it from geometry (`PLACKET*`):

- jacket faces within `PLACKET_D` (22 mm) of the shirt mesh
  (`Worker_neutral_upper`), at chest height (`PLACKET_Z`), and
- whose neighbourhood (`PLACKET_R`, by area) is mostly hi-vis yellow in the
  scan photo. This excludes the navy collar lining at the neck.

These faces:

- are dropped from secondary face paint, so they keep their uv1;
- are left out of the outline stroke, so the zone map stays primary there;
- vote primary in SMOOTH and never flip to secondary;
- are finally moved to the primary spot if an earlier stage still put them
  on navy.

Because the outline changes, the rebuild order is: unwrap desktop, then
author the zone map, then unwrap desktop again, then mobile.

### Reference: the products on sobral.ch (round 9 of QA, 2026-12-07)

The figure must look like the Sioen products shown on sobral.ch: jacket QRUX, trousers BEAQON. Where the scan is ragged, a Blender rule redraws the panel. Colours are never painted by hand.

- **Jacket (QRUX):** keeps its navy chest pocket panel, collar lining and SYNQ shoulder strip. `NO_SECONDARY_PARTS` and `NO_SECONDARY_MESHES` exist but are empty.
- **Thigh pocket flap:** stays navy. `POCKET_MAX_AREA = 0` turns off the pocket rule.
- **Inner-leg strip** (`INSEAM` in `author_garment_mask.py`):
  - Runs from the crotch to the first tape on both legs, at an even width per chart edge.
  - The width is measured from the scan and shared by the mirrored edges.
  - The inner edge follows the chart outline smoothed over `INSEAM_SMOOTH` rows.
  - Ragged scan navy within `INSEAM_CLEAN` px past the strip is dropped.
- **Back knee panel** (`KNEE`):
  - The largest navy blob between the strip and the first tape is measured: its sides at the `KNEE_Q` percentile and its top edge at the median.
  - It is replaced by a clean panel. The panel runs from the inseam edge to the blob's outer side, from the first tape up to that top edge.
  - Its reach and height are averaged over both legs.
- **Trousers palette:** uses the same hex per colour name as the jacket (`src/core/products.js`).
- **QA check:** the «Leuchtrot / Schwarz» palette shows any scan yellow or navy left over.

## Garment pipeline v2 (2026-12-07, pilot: Strassenbau)

This pipeline replaces the rule-based zone passes above (`unwrap_scan_garments.py`, `author_garment_mask.py`) for the looks it has been run on. Each step is a script in `scripts/garments/`:

1. **`build_garments.py`** (headless, ~40 s). Turns the scan garments into clean closed shells: solidify 3 mm, voxel remesh 2.5 mm, decimate, smooth. Then it makes one shared layout (`PaintUV`) for jacket and trousers and bakes three maps from the scan onto it: `photo`, `guess` (a first zone map taken from the old build) and `shade` (folds). Output goes to `assets-src/<look>-v2/<look>.blend` plus the PNGs.
2. **`author_zones.py`** (headless, ~35 s). Writes `<look>-zones.png` with no hand painting. The scan wears the real products, so its colours already mark the tapes and panels. Each shell vertex reads the guess, and the labels are smoothed over the surface: secondary panels by about 1.4–1.8 cm (`GARMENT_RULES`), so their borders follow the panel and not the noise. Tapes are rebuilt as clean bands. Each scan tape, with both shell sides as one piece, gets a plane fitted to it (level, or upright for the hood and shoulder tapes). The band is the tape's measured width around that plane, and it ends on a smooth line a little past the scan tape. Neighbouring bands go to different channels, so a long triangle never blends two of them. Product details the scan lacks are added as distance fields: QRUX navy cuffs (`CUFF`) and hem band (`HEM`), with the scan's navy cleared just above them. Also from `GARMENT_RULES`: the QRUX chest panel becomes its convex outline seen from the front, and the BEAQON navy stops 3 cm above the upper tape. Every field is linear across a triangle, so the edges stay straight at any zoom. `paint_zones.py` (Blender GUI) stays available to touch the map up by hand: Texture Paint, `Zones` palette, Alt+S to save.
3. **`build_web.py`** (headless). Writes `public/models/sobral-scan-<look>-v2.glb`, the `-v2-mobile.glb`, and `masks/<look>-v2-zones.png` / `-v2-shade.png`. Desktop and mobile share one layout and one zone/shade map, so mobile matching isn't needed. Bump `?v=` in `products.js` afterwards.
4. **`render_sheet.py`** (headless, after `paint_zones.py` in the same call). Renders front, left, back and right for each palette into `qa-shots/<look>/` and writes `compare.html`, which puts the renders next to the sobral.ch product photos listed in `scripts/garments/refs/<look>.json`. Open it via the dev server: `/qa-shots/<look>/compare.html`. `qa-shots/` is never committed.

```
blender -b --python scripts/garments/build_garments.py -- public/models/sobral-scan-strassenbau-uv1.glb "$PWD/assets-src/strassenbau-v2" strassenbau
blender -b assets-src/strassenbau-v2/strassenbau.blend --python scripts/garments/author_zones.py -- strassenbau
blender -b assets-src/strassenbau-v2/strassenbau.blend --python scripts/garments/build_web.py -- strassenbau
blender -b assets-src/strassenbau-v2/strassenbau.blend --python scripts/garments/paint_zones.py --python scripts/garments/render_sheet.py -- strassenbau
```

## Garment pipeline v3 (2026-12-07, Strassenbau)

Replaces the merged-voxel / `Smart UV` zone-guessing pipeline with a modular CAD/vector-driven pipeline in `scripts/garments/v3/` tailored to match the `sobral.ch` SKU references (`Vorlage Outfits für Konfigurator.docx`):

1. **`unwrap_panel_shells.py`**: Splits the raw scan jacket (`torso`, `sleeve_negX`, `sleeve_posX`, `hood`) BEFORE remeshing so arms never fuse to the torso, cleans each shell separately, unwraps onto distortion-free cylindrical sewing-pattern charts (`PaintUV`), isolates true collar/hem/waistband interiors into `lining`, removes hidden inner-body faces below the collar, trims stray boot spikes, and cleans yellow-green scan spill on the hair nape and boot collar.
2. **`fit_helmet.py`**: Replaces the scan helmet with the clean CAD KASK PRIMERO AIR (`public/models/sobral-whe00113.glb`), aligns the chinstrap to the jawline, and adds HI-VIZ reflective decals and the front `KASK` logo (`sobralRole: kask_fixed`, shell `helmet`).
3. **`looks/strassenbau/hardware.py`** (was `add_hardware_strassenbau.py`): Generates real 3D garment details conformed onto the shells via raycasting (`PaintUV` mapped to swatch tiles in `extra`): protruding ribbed storm cuffs, Velcro cuff tabs, chest & trouser D-rings, cyan `Q` zipper pullers, collar snap button, hood cord locks, 8 belt loops, angled back pocket flaps, bellows cargo pocket + flap + `SYNQ`/`Q` badges, and right ruler pocket.
4. **`looks/strassenbau/blueprint_3d.py` + `finish.py`** (was `author_blueprint_3d.py` + `author_blueprint_strassenbau.py`): Draws 4K vector semantic/PBR maps directly in sewing-pattern UV space (`zones.png` RGBA = primary / Sioen Y-triad mosaic tape / secondary / fixed-detail blend; `detail.png` RGBA = un-tinted `SYNQ`/`Q`/zippers/hardware; `shade.png` = clean shell AO + seam occlusion; `pbr.png` = roughness/metalness; `scan-normal.png` = clean procedural twill weave).
5. **`build_web_v3.py`** & **`qa_render.mjs`**: Exports `public/models/sobral-scan-strassenbau-v3.glb` + `-v3-mobile.glb` + `public/models/masks/strassenbau-v3-*.png`, wired in `src/core/products.js` and `src/core/viewer.js` (`applyFabricZones` v4 + `preserveTextureRoles: ['boots']`). `qa_render.mjs` renders all 4 colorways in headless Three.js WebGL into `qa-shots/strassenbau-v3/compare.html`.

### One command per look (2026-12-08)

The steps above now run from one script, and every step takes the look as its argument:

```sh
scripts/garments/v3/run_look.sh strassenbau                  # full run: labels -> qa
scripts/garments/v3/run_look.sh strassenbau --from blueprint # paint-only change, no geometry rebuild
scripts/garments/v3/run_look.sh gaertner --only web          # one step
```

Steps, in order: `labels`, `unwrap`, `helmet`, `hardware`, `bake`, `blueprint`, `finish`, `web`, `bump`, `qa`.

- `labels` runs only when `assets-src/<look>-labels.npz` is missing.
- `bump` raises `?v=N` on the look's `-v3` URLs in `src/core/products.js`.
- `qa` renders into `qa-shots/<look>-v3/`. It uses the dev server on 127.0.0.1:5173 when one is running (`QA_URL` changes the address), else `vite preview`.

Layout:

```
scripts/garments/v3/
  run_look.sh               the driver
  v3_common.py              ROOT, paths, DEFAULT_CONFIG (Strassenbau numbers), load_config(look)
  unwrap_panel_shells.py    shared: shells, flat hems, PaintUV, scan clean-up (reads config.json)
  fit_helmet.py             shared: CAD KASK helmet (config "helmet": "kask")
  bake_atlas_3d.py          shared: 3D position/normal atlas of the PaintUV layout
  build_web_v3.py           shared: GLBs + masks into public/models
  qa_render.mjs             4 views x palettes next to the sobral.ch photos (refs/<look>.json)
  tools/qa_shots.mjs        close-ups: <look> <ver> <outDir> '[[label,target,pos],...]'
  tools/qa_pick.mjs         ray picks: what mesh/UV/material sits under a screen point
  tools/sheet.py            Blender contact sheet of PNGs
  looks/<look>/
    config.json             numbers measured on that scan (keys of DEFAULT_CONFIG)
    blueprint_3d.py         required: paints zones/detail/seam/pbr in 3D scan coordinates
    finish.py               required (python3): logos, shade/pbr/normal outputs
    hardware.py             optional: 3D details (cuffs, pockets, pullers)
    labels.py / unwrap.py / helmet.py / bake.py / web.py   optional overrides of the shared steps
```

A look's own script always wins over the shared one, so a look that needs a different unwrap copies `unwrap_panel_shells.py` to `looks/<look>/unwrap.py` and leaves the shared file alone.

Before the first `bump`/`qa`, a new look needs its `products.js` block pointed at `/models/sobral-scan-<look>-v3.glb?v=1` (and `-v3-mobile.glb`), plus a `fabricMask` with `format: 'zones'`, the four `masks/<look>-v3-{zones,detail,shade,pbr}.png?v=1` URLs, `uvChannel: 1` and `roles`. The Strassenbau block is the example.

Product photos for the comparison go in `scripts/garments/refs/<look>.json` (product URLs and palettes with photo URLs). Downloaded copies stay in `assets-src/<look>-v3/refs/`, which is not committed.
