#!/usr/bin/env bash
# Pack selected paths from this source tree into ship.tgz (for copying to a deploy host).
set -euo pipefail
cd "$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
tar czf ship.tgz "$@"
ls -la ship.tgz
