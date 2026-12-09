# Repository instructions

## Approved Strassenbau runtime model

- The active desktop **and** mobile Strassenbau product uses `public/models/sobral-scan-strassenbau-regions-v3-clean-hands.glb`, approved after removing floating scan fragments near the hands.
- Keep `Worker_torso` (inner shirt) separate from `Worker_fabric_primary` (jacket). This is the region-repaired scan, not the newer garment-pipeline rebuild.
- Its `fabricMask` must stay disabled: the newer `strassenbau-v3-*` semantic maps do not match this asset. Preserve the archived rebuild files for rollback; do not automatically reactivate them during generation/optimization.
- Both breakpoints intentionally use the same approved geometry until a separate mobile optimization is approved. Verify local activation with `node model-optimization/strassenbau/verify_active.mjs` while Vite is running.

## Approved QRUX hand cleanup

- QRUX (`sobral_scan_qrux`) is a separate product/file set from Strassenbau even though it shares the original scan geometry.
- Its active assets are `public/models/sobral-scan-qrux-clean-hands.glb` and `public/models/sobral-scan-qrux-mobile-clean-hands.glb`. Original inputs remain unchanged.
- Keep QRUX's embedded striped texture and `materialColorways` intact. Do not replace it with the plain Strassenbau asset or strip its primary color map. Cleanup preserves embedded texture bytes exactly.
- Verify both breakpoints and all four colorways with `node model-optimization/strassenbau/verify_qrux_hands.mjs` while Vite runs.

## Model optimization tooling

- Put all reusable model-optimization scripts and configuration in `model-optimization/`. Use model-specific subdirectories for historical/specialized tooling (currently `worker/`); keep shared pipeline utilities at the common level.
- Read `.agents/skills/model-optimization/SKILL.md` and its relevant references before simplifying, baking, compressing, or integrating models.
- Keep tooling tracked. Do not put new optimization scripts in ignored experiment directories, `/tmp`, `public/`, or the skill directory.
- Keep generated GLBs, Blender scenes, baked textures, renders, caches, and reports out of the tooling tree. Multi-model runs live in the ignored `model-sources/optimization-runs/`; historical Worker experiments remain in `model-sources/worker/normal-bake-experiment/`. Preserve immutable source assets and previously accepted variants.
- Resolve paths from the repository/script location rather than the caller's working directory. Keep script locations independent of experiment input/output locations.
- `scripts/garments/` is the garment-authoring pipeline, not the standalone optimization tooling directory. Leave its authoring and web-export stages there; place new optimization-specific stages in `model-optimization/` and call them from the authoring pipeline if needed.
- Moving or creating optimization scripts does not authorize rebuilding assets, replacing active product URLs, modifying loaders, or installing system packages. Integrate only explicitly approved results.
- Use `python3 model-optimization/pipeline.py` with profiles in `model-optimization/models.json` for multi-model optimization. Start with `--inspect` or `--dry-run`; see `model-optimization/README.md` for commands, dependencies, resume behavior and limitations.
- Current v3 profiles reference already-exported runtime GLBs, not unavailable high-poly authoring scenes. Preserve the `source_kind` provenance in reports; do not claim raw-source fidelity. Each trial must use its configured immutable reference, never another trial.
- Preserve external semantic maps losslessly by default. Resizing is explicit (`--map-size`) and requires visual inspection of color boundaries. Do not blindly apply photographic lossy texture settings to masks.
- Keep automated app validation enabled for acceptance. `--skip-browser` results are unverified. Review matched textured/gray views, silhouettes, normal-bake diagnostics and logo placement before approving any active asset replacement.
