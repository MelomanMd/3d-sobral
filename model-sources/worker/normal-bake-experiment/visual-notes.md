# Visual notes

Pilot 10% / 1024 clay close-up versus raw: initial bake had objectionable black slivers around collar, zipper/pockets and sleeve seams. Smaller cage extrusion plus original-normal fallback for backwards projections corrected these. Fallback affects <1% of atlas texels; miss-only fallback did not suffice because bad rays return nonzero back-facing normals.

Source geometric detail: sleeve/underarm bunching, zipper/pocket ridges, hood/collar rolls, jacket hem, waist and trouser folds. Gray clay pass removes baked color shading as a confounder.

Final Blender 5% close-up: silhouette, anatomical proportions and major folds close to reference. 1024 slightly softer than 2048; these maps are shared across whole worker.

IMPORTANT browser cross-check: 5% actual Three.js original-color render has visible zipper texture wobble and a few thin stretched texture features (UV interpolation during simplification). Foreground browser SSIM against raw is ~0.923, lower than Blender evaluation (~0.975). Do NOT finalize 5% from Blender metrics alone; evaluate higher-ratio exported models in actual renderer before selection. Compression itself is close: Meshopt vs plain 0.9981; normal UASTC vs plain 0.9957.

UV tests: 5 of 6 sample rays differ by <=0.0012 UV; one helmet seam-adjacent ray switches atlas island (~0.557 UV). Exact saved UV anchoring at seams cannot be guaranteed. Chest logo ray hit shifts ~0.35 mm and ~0.004 UV at 5%. Ability to add/project logos survives; strict source UV point equivalence does not.

Final visual review: selected front/back/side/close-up contact sheet and raw/selected/rejected back comparison inspected. White marking on lower jacket back exists in raw atlas already; it is not a new bake artifact. Final selected 20% preserves large folds and anatomy, with minor zipper/texture interpolation differences and 1024 softness disclosed in report. Recommendation is supported by browser metrics/visual judgment, not a quantified human perception claim.
