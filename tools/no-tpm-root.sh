#!/bin/sh
# CI-only (notpm profile): make first boot create the root partition unencrypted.
# Emulated arm64 guests can't reach a TPM with Debian's kernel (no tpm_tis on arm64),
# so the arm64 CI boot tests use this variant. Never used for release or Fusion images.
# Usage: no-tpm-root.sh <image-root>
set -eu
conf="$1/usr/lib/repart.d/50-root.conf"
[ -f "$conf" ] || { echo "no-tpm-root: $conf not found" >&2; exit 1; }
grep -qx 'Encrypt=tpm2' "$conf" || { echo "no-tpm-root: no Encrypt=tpm2 line in $conf" >&2; exit 1; }
sed -i 's/^Encrypt=tpm2$/Encrypt=off/' "$conf"
