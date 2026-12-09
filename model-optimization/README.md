# Multi-model optimization pipeline

A source-safe CLI for static GLB models, with profiles for all five current v3 outfits: **Strassenbau, Gärtner, Sanitär, Schreiner and Elektriker**. It reuses the Worker workflow's per-region reduction, high-to-low tangent-normal transfer, compression and real-app customization checks.

**No active model/product files are overwritten or promoted.** Every invocation creates isolated candidates. Final visual acceptance remains a human decision.

## Quick start

Run from repository root:

```sh
# Inspect every desktop/mobile asset. No files written, no Blender/browser run.
python3 model-optimization/pipeline.py --all --variants both --inspect

# Preview exact inputs/settings/jobs without running tools or writing files.
python3 model-optimization/pipeline.py --models strassenbau gaertner --dry-run

# One outfit, conservative garment reduction and 1024 baked normals.
# External maps remain at their existing dimensions unless explicitly requested.
python3 model-optimization/pipeline.py --models strassenbau

# Several outfits, two independent trials baked from each original input.
python3 model-optimization/pipeline.py \
  --models strassenbau gaertner elektriker --ratios 0.5,0.25

# All five mobile variants, explicitly test smaller external maps.
python3 model-optimization/pipeline.py --all --variants mobile \
  --ratios 0.5 --normal-size 1024 --map-size 1024

# All five desktop AND mobile variants. This can be a substantial batch.
python3 model-optimization/pipeline.py --all --variants both --ratios 0.5
```

`--ratios` means **triangles retained on the configured reduction nodes**, not a whole-model ratio or quality percentage. Defaults reduce only `Worker_fabric_primary` and `Worker_trousers`; face/hands, boots, helmets and their hardware remain geometrically unchanged. The final report records actual whole-model triangle retention. Ratios of `1` exercise export/compression without decimation or new normal bakes.

### Important: current reference provenance

The provided profiles use the checked-in **runtime GLBs**, which are already exported/reduced, because the high-detail v3 authoring `.blend` scenes are not present. Strassenbau now specifically uses the approved `sobral-scan-strassenbau-regions-v3-clean-hands.glb` for both breakpoints, with no external fabric-zone maps; the other four profiles retain their garment-pipeline v3 assets. Every report labels this `source_kind: runtime_baseline`.

These are further optimizations relative to those exact files, **not bakes from the original high-poly authoring scenes**. Do not substitute the original scans for rebuilt v3 garments: those scans lack the added hardware and replacement helmets. If a matching high-detail GLB becomes available, register that immutable source in a profile instead. Each trial always starts from its configured source, never from another trial.

## What each job does

1. **Preflight:** record source/map SHA256, input inventory, tools, working-tree status and settings. Reject deforming/unsupported assets and nonmatching node patterns.
2. **Blender:** copy the hierarchy/materials, reduce selected meshes independently, triangulate, preserve existing UV sets/shading, and bake matching high → low tangent normals with the reference's existing normal shader enabled. Use separate per-material normal maps to avoid cross-material atlas collisions. No unwrap/repack, region joining or default welding.
3. **Export:** retain a plain compatible GLB, original node/material names, hierarchy/transforms, UVs, roles and attributes. Report/repair only a small number of degenerate-UV zero tangents on the generated copy.
4. **Textures and geometry:** existing JPEG → JPEG90, eligible color/normal textures → WebP90/effort100, then Draco position14/normal12/UV16. Baked PNG normals skip the JPEG stage. Packed data textures are not blindly WebP-encoded.
5. **External maps:** lossless copies of the semantic/detail/shade/PBR PNGs; optional `--map-size` downsizes them explicitly, with no upscale or lossy encoding. Downsizing changes sampled boundaries and needs review.
6. **Validate:** glTF validator on plain/final assets; reject severity-0 errors even if the CLI exits successfully. Verify structural preservation and final Draco extension.
7. **Actual app:** launch a private Vite server with an in-memory product override, never edit `products.js`. In fresh baseline/candidate browser contexts, test correct variant fetching, decoded counts, regions/attributes, normal bindings, bounds, independent red/blue controls, fixed textured roles, actual projected logo geometry and base-color canvas compatibility. Capture identical-camera textured, neutral-gray and silhouette views, plus a logo image. Stop the private server/browser on exit.
8. **Report:** source hashes, per-part bake diagnostics, exact triangles/render vertices, download bytes including external maps, texture formats/dimensions, estimated texture GPU allocation, decoded browser geometry allocation, silhouette IoU and foreground color/gray MAE. Recheck all immutable inputs. Visual approval remains **pending**, never inferred from a metric.

No color, AO or lighting is baked into normal maps. No source-normal fallback is silently painted over failed bakes; black and negative-Z atlas texel counts are reported. Large black/missed regions stop the run. Negative-Z values are diagnostic, not universally invalid.

## Outputs, resume and review

Generated data is ignored under:

```text
model-sources/optimization-runs/<run>/
├── run.json                       # settings, provenance, tools, starting Git status
├── README.md / summary.json       # batch summary and comparison links
└── <model>-<variant>-<ratio>pct-normal<size>/
    ├── job.json
    ├── plain.glb
    ├── normal-*.png / maps/*.png
    ├── jpeg90.glb / jpeg90-webp90.glb
    ├── final-draco-jpeg90-webp90.glb
    ├── bake-report.json / tangent-repair.json
    ├── report.json / browser-report.json
    ├── baseline/*.png / candidate/*.png
    ├── compare.html               # open locally in a browser
    └── *.log / *.complete.json
```

Use a named **new** output directory to resume a batch later:

```sh
python3 model-optimization/pipeline.py --models gaertner \
  --output model-sources/optimization-runs/gaertner-review

# Same sources, settings, tools and app/tooling code required.
python3 model-optimization/pipeline.py --models gaertner \
  --output model-sources/optimization-runs/gaertner-review --resume
```

Completed stages are reused only when their recorded artifact hashes match. Changed inputs/settings/tool versions/app/tooling require a fresh run. A failed/incomplete stage can rerun inside its own isolated job directory. A changed completed artifact is an error, not silently accepted. Output paths must stay below `model-sources/optimization-runs/` and existing run directories require `--resume`.

`--skip-browser` is an explicit escape hatch for asset-only runs; reports clearly mark app checks **skipped**, not passed. It is not sufficient for acceptance. `--threads`, `--blender` and `--gltf-transform` select execution settings; `CHROME_PATH` optionally selects an installed browser.

## Model profiles

`models.json` is a version-1 manifest. Paths inside it are repository-relative; the CLI may be invoked from another working directory. `--output` follows normal CLI conventions and is relative to the caller unless absolute.

Add a model by copying an entry, then adjust:

```json
{
  "product_id": "existing_app_product_id",
  "source_kind": "original_highpoly",
  "sources": {
    "desktop": "model-sources/example/original.glb",
    "mobile": "model-sources/example/original-mobile.glb"
  },
  "reduce_nodes": ["Jacket", "Trousers"],
  "node_ratios": {"Helmet": 0.8},
  "normal_size": 1024,
  "cage_fraction": 0.0015,
  "ray_fraction": 0.0125,
  "map_size": null,
  "fabric_maps": {}
}
```

Top-level `defaults` are shallow-merged into each entry. `node_ratios` is a set of glob-pattern overrides; unspecified nodes stay at ratio 1 unless listed in `reduce_nodes`. Every pattern must match a mesh in that selected variant. `cage_fraction` and `ray_fraction` scale with imported model bounds; tune them after inspecting folds/scale. Optional `max_missed_fraction` defaults to 0.01 of atlas texels, never a visual-quality guarantee.

`fabric_maps` optionally maps `url`, `detailUrl`, `shadeUrl`, `pbrUrl` to distinct lossless PNG files. The real-app validator uses the existing product's other material/palette settings. Custom shader setups outside this app need an adapted validator.

## Dependencies and tests

Existing tools are used; the pipeline does not install anything:

- Blender (tested here with 5.3.0), including its bundled `numpy`.
- glTF Transform CLI (tested with 4.5.1) on PATH.
- Python 3.9+ with standard library only for the pipeline/tests.
- Repository npm dependencies (`npm ci`), including Vite, Three.js and Puppeteer, plus a usable Puppeteer browser or `CHROME_PATH`.

```sh
python3 -m unittest discover -s model-optimization/tests -v
npm run build
```

Integration verification performed during implementation: all **five outfits × desktop/mobile** completed real reduction/baking/compression and actual-app checks with **256 normals / 512 external maps**, solely as a compatibility smoke test. Those intentionally small outputs are **not approved production candidates**. A separate Gärtner desktop/mobile pilot also passed with default 1024 normals and unchanged external maps. A Strassenbau pilot passed at 1024 normals / 2048 external maps, including cached resume under the final tooling. Original source/map hashes were rechecked, and cached resume was exercised.

## Limits and deliberate safeguards

- Static GLBs only: reject animation, skinning, morphs, instanced meshes, nontriangle primitives, unnamed/duplicate nodes/materials, external embedded-image URIs and unsupported required extensions.
- Hardware already joined into a garment node is reduced with that garment; independent hardware budgets require separating/protecting those faces in the authoring source. The defaults do not aggressively reduce the separate helmet or body nodes.
- A reduced node cannot share a material with another node: that requires an explicit atlas/material strategy. Per-material bakes avoid collisions between materials, but do **not** prove that UV islands inside a material are nonoverlapping. Inspect them and the generated normals.
- Names/roles/attributes and transform checks catch structural loss, but do not prove pointwise UV/logo-anchor fidelity. Existing UV coordinates can interpolate during decimation; normal maps cannot restore silhouettes, parallax or distorted logos.
- Attribute preservation is checked, not assumed. A Blender/Draco round-trip that drops a custom attribute stops rather than quietly shipping it.
- Texture GPU estimates assume decoded RGBA8 plus full mipmaps, not actual driver allocations. WebP/Draco reduce transport bytes, not GPU texture resolution or triangle count by themselves. Baseline normal-map sharing may be lost when separate baked maps are needed; compare the reported memory costs.
- Browser checks and image metrics support review; they do not certify frame rate, visual equivalence or universal safe reduction ratios. No automatic promotion or quality-score-based acceptance.

## Strassenbau hand-fragment cleanup

For the older `sobral-scan-strassenbau-regions-v3.glb` (separate jacket and inner shirt), `strassenbau/` contains a read-only connected-component inspector and a source-safe cleanup script. This is unrelated to the newer `sobral-scan-strassenbau-v3.glb` garment rebuild.

```sh
blender -b -t 8 --python model-optimization/strassenbau/inspect_hand_artifacts.py -- \
  --source public/models/sobral-scan-strassenbau-regions-v3.glb \
  --output model-sources/optimization-runs/hand-inspection --render

blender -b -t 8 --python model-optimization/strassenbau/clean_hand_artifacts.py -- \
  --source public/models/sobral-scan-strassenbau-regions-v3.glb \
  --output model-sources/optimization-runs/hand-cleanup-new
```

The approved output has been copied to `public/models/sobral-scan-strassenbau-regions-v3-clean-hands.glb` and activated for desktop and mobile. With the local dev server running, check real asset fetching, independent shirt/jacket controls and logo projection using `node model-optimization/strassenbau/verify_active.mjs`.

The same cleanup also applies to the separate QRUX scan copies. Their active cleaned outputs are `public/models/sobral-scan-qrux-clean-hands.glb` and `public/models/sobral-scan-qrux-mobile-clean-hands.glb`; embedded textures were checked byte-for-byte against each original. QRUX retains its striped jacket and four reference colorways. Run `node model-optimization/strassenbau/verify_qrux_hands.mjs` against the live dev server to verify that behavior. Output filenames derive from the input stem so different product variants cannot accidentally reuse the Strassenbau filename.

The cleanup requires new output files and saves a packed `.blend`, a Draco GLB and `cleanup-report.json`. It removes small disconnected neutral/garment fragments confined to expanded hand neighborhoods; preserves original per-corner normals/UVs on remaining faces; and does not modify the hand, torso, helmet, boot or main connected garment surfaces. It neither remeshes nor repairs attached surface defects or texture marks. Review closeups before accepting; these spatial/size rules are specific to this inspected scan, not a general debris detector.

## Historical Worker tooling

`worker/` retains the original fixed experiment scripts. Their data remains in the ignored `model-sources/worker/normal-bake-experiment/`; generated assets were not relocated. They retain Worker-specific assumptions and fixed output names, some overwritten on rerun. Prefer the new pipeline for new configured models.

| Tool under `worker/` | Purpose |
| --- | --- |
| `inspect_worker.py` | Build original Worker reference scene and inspection. |
| `bake_worker.py` / `render_worker.py` | Historical Worker-only normal bake and matched Blender views. |
| `repair_worker_tangents.py` | Historical in-place tangent repair on fixed generated variants. |
| `compress_worker.sh` | **Historical Meshopt/UASTC grid**, not the accepted JPEG/WebP/Draco sequence now automated by `pipeline.py`. |
| `evaluate_browser.mjs` / `evaluate.html` | Isolated historical Three.js/Meshopt/KTX browser fixture. |
| `analyze_assets.py`, `analyze_renders.py`, `build_report.py` | Historical reports/measurements; require old generated result grids and Python numpy/Pillow/scikit-image. |
| `jpeg90-webp90-draco/verify_aggressive_trials.mjs` | Fixed historical trial checks against a running dev server (`BASE_URL` optional). |
| `build_mobile_worker.py` | Older standalone mobile LOD generator, no normal bake/compression. |

Example historical commands:

```sh
blender -b -t 8 --python model-optimization/worker/inspect_worker.py
blender -b -t 8 --python model-optimization/worker/bake_worker.py -- .025 1024
blender -b --python model-optimization/worker/build_mobile_worker.py -- \
  model-sources/worker/sobral-worker-desktop-raw.glb /tmp/worker-mobile-new.glb
```

The historical `compress_worker.sh` needs the old 5/10/20/30% × 1024/2048 grid and KTX tools. It is intentionally not called by the new pipeline. See the [optimization skill](../.agents/skills/model-optimization/SKILL.md), [baking reference](../.agents/skills/model-optimization/references/blender-baking.md) and [compression reference](../.agents/skills/model-optimization/references/compression-and-validation.md) for quality requirements and the original accepted Worker evidence.
