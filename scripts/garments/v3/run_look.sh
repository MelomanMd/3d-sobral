#!/usr/bin/env bash
# Garment pipeline v3 for one scan look, end to end.
#
#   scripts/garments/v3/run_look.sh <look> [--from STEP] [--only STEP] [--no-bump] [--no-qa]
#
# Steps, in order (a look's own scripts/garments/v3/looks/<look>/<file> wins
# over the shared one):
#   labels     looks/<look>/labels.py | scripts/unwrap_scan_garments.py   only if assets-src/<look>-labels.npz is missing
#   unwrap     looks/<look>/unwrap.py    | unwrap_panel_shells.py    shells, hems, PaintUV, scan clean-up
#   helmet     looks/<look>/helmet.py    | fit_helmet.py             only when config "helmet" is "kask"
#   hardware   looks/<look>/hardware.py                              optional 3D details
#   bake       looks/<look>/bake.py      | bake_atlas_3d.py          3D position/normal atlas
#   blueprint  looks/<look>/blueprint_3d.py                          zones/detail/seam/pbr (required)
#   finish     looks/<look>/finish.py    (python3)                   logos, shade/pbr/normal (required)
#   web        looks/<look>/web.py       | build_web_v3.py           GLBs + masks in public/models
#   bump       ?v=N+1 on the look's v3 URLs in src/core/products.js
#   qa         qa_render.mjs <look>                                  4 views x palettes, compare.html
#
# Geometry-free changes (blueprint/finish only) can start at --from blueprint.
set -euo pipefail

LOOK="${1:?usage: run_look.sh <look> [--from STEP] [--only STEP] [--no-bump] [--no-qa]}"
shift
FROM=""; ONLY=""; BUMP=1; QA=1
while [ $# -gt 0 ]; do
  case "$1" in
    --from) FROM="$2"; shift 2 ;;
    --only) ONLY="$2"; shift 2 ;;
    --no-bump) BUMP=0; shift ;;
    --no-qa) QA=0; shift ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done

V3="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$V3/../../.." && pwd)"
LD="$V3/looks/$LOOK"
ASSETS="$ROOT/assets-src/$LOOK-v3"
BLEND="$ASSETS/$LOOK-v3.blend"
BLENDER="${BLENDER:-blender}"
cd "$ROOT"

[ -d "$LD" ] || { echo "no look folder $LD" >&2; exit 2; }

STEPS=(labels unwrap helmet hardware bake blueprint finish web bump qa)
active=0
[ -z "$FROM" ] && [ -z "$ONLY" ] && active=1

pick() {  # pick <look file> <shared file>: echo the script to run, or nothing
  if [ -f "$LD/$1" ]; then echo "$LD/$1"; elif [ -n "${2:-}" ] && [ -f "$V3/$2" ]; then echo "$V3/$2"; fi
}
cfg() {  # cfg <key>: value from the look config (defaults from v3_common)
  python3 -c "import sys; sys.path.insert(0, '$V3'); from v3_common import load_config; v = load_config('$LOOK').get('$1'); print('' if v is None else v)"
}
blender_run() {  # blender_run <script> [blend]
  local script="$1" blend="${2:-}"
  echo ">> $(basename "$(dirname "$script")")/$(basename "$script")"
  if [ -n "$blend" ]; then
    "$BLENDER" -b "$blend" --python-exit-code 1 --python "$script" -- "$LOOK"
  else
    "$BLENDER" -b --python-exit-code 1 --python "$script" -- "$LOOK"
  fi
}

for step in "${STEPS[@]}"; do
  if [ -n "$ONLY" ]; then [ "$step" = "$ONLY" ] || continue
  elif [ "$active" = 0 ]; then [ "$step" = "$FROM" ] && active=1 || continue
  fi
  echo "=== [$LOOK] $step"
  case "$step" in
    labels)
      if [ ! -f "$ROOT/assets-src/$LOOK-labels.npz" ] || [ -n "$ONLY" ]; then
        mkdir -p "$ASSETS"
        s="$(pick labels.py)"; [ -n "$s" ] || s="$ROOT/scripts/unwrap_scan_garments.py"
        echo ">> $s"
        "$BLENDER" -b --python-exit-code 1 --python "$s" -- \
          "public/models/sobral-scan-$LOOK.glb" "$ASSETS/$LOOK-uv1.glb" "assets-src/$LOOK"
      else
        echo "   labels exist: assets-src/$LOOK-labels.npz"
      fi ;;
    unwrap)   blender_run "$(pick unwrap.py unwrap_panel_shells.py)" ;;
    helmet)
      s="$(pick helmet.py)"
      if [ -n "$s" ]; then blender_run "$s" "$BLEND"
      elif [ "$(cfg helmet)" = "kask" ]; then blender_run "$V3/fit_helmet.py" "$BLEND"
      else echo "   no helmet step (config helmet: $(cfg helmet))"; fi ;;
    hardware)
      s="$(pick hardware.py)"
      if [ -n "$s" ]; then blender_run "$s" "$BLEND"; else echo "   no hardware.py"; fi ;;
    bake)     blender_run "$(pick bake.py bake_atlas_3d.py)" "$BLEND" ;;
    blueprint)
      s="$(pick blueprint_3d.py)"; [ -n "$s" ] || { echo "missing $LD/blueprint_3d.py" >&2; exit 2; }
      blender_run "$s" ;;
    finish)
      s="$(pick finish.py)"; [ -n "$s" ] || { echo "missing $LD/finish.py" >&2; exit 2; }
      echo ">> $LOOK/finish.py"; python3 "$s" "$LOOK" ;;
    web)      blender_run "$(pick web.py build_web_v3.py)" "$BLEND" ;;
    bump)
      if [ "$BUMP" = 1 ]; then
        if grep -q "$LOOK-v3[-a-z]*\.\(glb\|png\)?v=" src/core/products.js; then
          perl -pi -e 's/('"$LOOK"'-v3[-a-z]*\.(?:glb|png))\?v=(\d+)/$1."?v=".($2+1)/ge' src/core/products.js
          echo "   products.js: $(grep -o "$LOOK-v3\.glb?v=[0-9]*" src/core/products.js | head -1)"
        else
          echo "   products.js has no $LOOK-v3 URLs yet: wire the look first (see MODEL_IMPORT.md)"
        fi
      fi ;;
    qa)
      if [ "$QA" = 1 ]; then
        if grep -q "$LOOK-v3\.glb" src/core/products.js && [ -f "scripts/garments/refs/$LOOK.json" ]; then
          node "$V3/qa_render.mjs" "$LOOK" "sobral_scan_$LOOK"
        else
          echo "   skip qa: needs $LOOK-v3 URLs in products.js and scripts/garments/refs/$LOOK.json"
        fi
      fi ;;
  esac
done
echo "=== [$LOOK] done"
