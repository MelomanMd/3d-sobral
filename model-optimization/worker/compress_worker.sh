#!/bin/bash
# Only the eight fixed worker bake outputs. Requires glTF Transform 4.5.1, KTX 4.4.2 on PATH.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_ROOT/model-sources/worker/normal-bake-experiment"
mkdir -p compressed
for f in variants/worker-desktop-crease-baked-{05,10,20,30}pct-{1024,2048}.glb; do
 n=$(basename "$f" .glb)
 gltf-transform meshopt "$f" "compressed/$n-meshopt.glb" --level high --quantize-texcoord 16 --quantize-normal 12 > "$n-meshopt.log" 2>&1
 gltf-transform uastc "$f" "compressed/$n-uastc-intermediate.glb" --level 2 --rdo --rdo-lambda 0.25 --zstd 18 --slots normalTexture --jobs 2 > "$n-uastc.log" 2>&1
 gltf-transform meshopt "compressed/$n-uastc-intermediate.glb" "compressed/$n-meshopt-uastc-normal.glb" --level high --quantize-texcoord 16 --quantize-normal 12 >> "$n-uastc.log" 2>&1
 rm "compressed/$n-uastc-intermediate.glb"
done
n=worker-desktop-crease-baked-05pct-1024
gltf-transform uastc "variants/$n.glb" "compressed/$n-uastc-intermediate.glb" --level 2 --rdo --rdo-lambda 0.25 --zstd 18 --jobs 2 > uastc-all.log 2>&1
gltf-transform meshopt "compressed/$n-uastc-intermediate.glb" "compressed/$n-meshopt-uastc-all.glb" --level high --quantize-texcoord 16 --quantize-normal 12 >> uastc-all.log 2>&1
rm "compressed/$n-uastc-intermediate.glb"
