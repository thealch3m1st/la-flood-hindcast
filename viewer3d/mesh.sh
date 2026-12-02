#!/usr/bin/env bash
# Build building meshes (mesh_buildings.mjs) in a node:22 container. Writes under V3D_OUT (default: viewer/3d/data).
set -euo pipefail
ROOT="${FH_ROOT:-$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)}"
SRC="${ROOT}/viewer3d"
OUT="${V3D_OUT:-$ROOT/viewer/3d/data}"
NODEWORK="${V3D_NODEWORK:-$SRC/nodework}"
mkdir -p "$OUT" "$NODEWORK"
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$NODEWORK:/w" -v "$SRC:/v:ro" -v "$OUT:/out" -w /w node:22-slim \
  sh -c 'cp /v/prep/mesh_buildings.mjs /w/ && node mesh_buildings.mjs'
