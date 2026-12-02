#!/usr/bin/env bash
# Bundle the three.js app with esbuild in a node:22 container (no host installs) into viewer/3d/app.js
set -euo pipefail
ROOT="${FH_ROOT:-$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)}"
SRC="${ROOT}/viewer3d"
OUT="${V3D_OUT:-$ROOT/viewer/3d}"
NODEWORK="${V3D_NODEWORK:-$SRC/nodework}"
mkdir -p "$OUT" "$NODEWORK"
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e NODE_PATH=/w/node_modules \
  -v "$NODEWORK:/w" -v "$SRC/app:/app:ro" -v "$OUT:/o" -w /w node:22-slim \
  node_modules/.bin/esbuild /app/main.js --bundle --minify --format=esm --target=es2020 --outfile=/o/app.js --sourcemap --log-level=warning
ls -la "$OUT/app.js"
