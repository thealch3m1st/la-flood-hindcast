#!/usr/bin/env bash
# usage: run.sh tag asset-file
# Copies the asset (or its "Full text:" sidecar) to raw_<tag>.txt and ingests it.
set -euo pipefail
ROOT="${FH_ROOT:-$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)}"
TAG="$1"
ASSET="$2"
cd "$ROOT/social/harvest3"
python3 ingest.py "$ASSET" "$TAG" | cut -c1-110
F=$(grep -o 'Full text: /[^ ]*\.txt' "$ASSET" | head -1 | sed 's/Full text: //')
cp "${F:-$ASSET}" "raw_${TAG}.txt"
grep -o 'X reads left.*' "$ASSET" | tail -1 | cut -c1-90 || true
