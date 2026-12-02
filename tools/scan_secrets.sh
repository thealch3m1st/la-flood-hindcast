#!/bin/bash
# Pre-commit scan: secrets/tokens, host details, local absolute paths, media files. Exit 1 on any hit.
cd "$(git rev-parse --show-toplevel)"
pat='(ghp_|github_pat_|AKIA[0-9A-Z]{12}|xox[bpa]-|sk-[A-Za-z0-9]{20}|BEGIN (RSA|OPENSSH|EC) PRIVATE|[Bb]earer [A-Za-z0-9]|api[_-]?key *=|password *=|10\.77\.|192\.168\.|thealch3m1st|spark-backup|\bomen\b|ControlPath|cm-flood|\.ssh/|/home/|/workspace/|/cursor/|/tmp/fh|X_BIO_)'
hits=$(git ls-files -z --cached --others --exclude-standard | xargs -0 grep -n -I -E "$pat" -- 2>/dev/null | grep -v '^tools/scan_secrets.sh')
media=$(git ls-files --cached --others --exclude-standard | grep -i -E '\.(mp4|mov|webm|gif|jpe?g|png|tif|nc|npz|npy)$')
big=$(git ls-files --cached --others --exclude-standard | xargs -I{} find {} -size +2M 2>/dev/null)
[ -n "$hits$media$big" ] && { echo "SCAN FAIL"; echo "$hits"; echo "$media"; echo "$big"; exit 1; }
echo "SCAN OK"
