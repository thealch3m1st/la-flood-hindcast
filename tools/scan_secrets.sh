#!/bin/bash
# Pre-commit scan: secrets/tokens, host details, local absolute paths,
# third-party media, and oversized files. GitHub Pages may ship our own
# stills and compact derived binaries under docs/ only.
cd "$(git rev-parse --show-toplevel)"
pat='(ghp_|github_pat_|AKIA[0-9A-Z]{12}|xox[bpa]-|sk-[A-Za-z0-9]{20}|BEGIN (RSA|OPENSSH|EC) PRIVATE|[Bb]earer [A-Za-z0-9]|api[_-]?key *=|password *=|10\.77\.|192\.168\.|spark-backup|\bomen\b|ControlPath|cm-flood|\.ssh/|/home/|/workspace/|/cursor/|/tmp/fh|X_BIO_)'
hits=$(git ls-files -z --cached --others --exclude-standard | xargs -0 grep -n -I -E "$pat" -- 2>/dev/null | grep -v -E '^(tools/scan_secrets.sh|scripts/prep_pages.py):' || true)
# Video, raster sources and scientific arrays never belong in this public repo.
media=$(git ls-files --cached --others --exclude-standard | grep -i -E '\.(mp4|mov|webm|gif|tiff?|nc|npz|npy)$' || true)
# Stills are allowed only under docs/ (landing figures, viewer frames/tiles).
stills=$(git ls-files --cached --others --exclude-standard | grep -i -E '\.(jpe?g|png)$' | grep -v '^docs/' || true)
# Do not ship third-party thumbs or rehosted social media.
thumbs=$(git ls-files --cached --others --exclude-standard | grep -E '(^|/)(media/thumbs|social/media|social/thumbs|social/frames)(/|$)' || true)
# Size: 90 MB is a hard cap everywhere; 2 MB still applies outside docs/.
big=$(git ls-files --cached --others --exclude-standard | python3 -c '
import sys, os
fail=[]
for line in sys.stdin:
    p=line.strip()
    if not p or not os.path.isfile(p):
        continue
    n=os.path.getsize(p)
    if n > 90*1024*1024:
        fail.append(f"{n} {p}")
    elif n > 2*1024*1024 and not p.startswith("docs/"):
        fail.append(f"{n} {p}")
print("\n".join(fail))
')
if [ -n "$hits$media$stills$thumbs$big" ]; then
  echo "SCAN FAIL"
  [ -n "$hits" ] && echo "HOST/SECRET HITS:" && echo "$hits"
  [ -n "$media" ] && echo "BLOCKED MEDIA:" && echo "$media"
  [ -n "$stills" ] && echo "STILLS OUTSIDE docs/:" && echo "$stills"
  [ -n "$thumbs" ] && echo "THIRD-PARTY MEDIA PATHS:" && echo "$thumbs"
  [ -n "$big" ] && echo "OVERSIZE:" && echo "$big"
  exit 1
fi
echo "SCAN OK"
