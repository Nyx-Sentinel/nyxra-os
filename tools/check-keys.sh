#!/bin/sh
# Refuse to build without signing keys. Usage: tools/check-keys.sh [keydir]
dir="${1:-keys}"
missing=""
for f in db.key db.crt verity.key verity.crt pcr.key pcr.crt; do
    [ -s "$dir/$f" ] || missing="$missing $f"
done
if [ -n "$missing" ]; then
    echo "missing signing keys in $dir:$missing; run 'make keys'" >&2
    exit 1
fi
