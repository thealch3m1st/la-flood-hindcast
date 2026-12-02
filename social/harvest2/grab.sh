#!/bin/bash
# usage: grab.sh <asset-file> <name>
A=$1; N=$2
F=$(grep -o 'Full text: /[^ ]*\.txt' "$A" | head -1 | sed 's/Full text: //')
[ -n "$F" ] && cp "$F" raw_$N.txt || cp "$A" raw_$N.txt
grep -o 'X reads left[^)]*)' "$A" | tail -1
