#!/bin/sh
# Put signing keys in keys/. Uses repository secrets when all are present,
# otherwise generates throwaway keys (pull requests, forks).
set -eu
cd "$(dirname "$0")/.."
mkdir -p keys && chmod 700 keys
if [ -n "${NYXRA_DB_KEY:-}" ] && [ -n "${NYXRA_DB_CRT:-}" ] && [ -n "${NYXRA_VERITY_KEY:-}" ] \
   && [ -n "${NYXRA_VERITY_CRT:-}" ] && [ -n "${NYXRA_PCR_KEY:-}" ] && [ -n "${NYXRA_PCR_CRT:-}" ]; then
    umask 077
    printf '%s\n' "$NYXRA_DB_KEY" > keys/db.key
    printf '%s\n' "$NYXRA_DB_CRT" > keys/db.crt
    printf '%s\n' "$NYXRA_VERITY_KEY" > keys/verity.key
    printf '%s\n' "$NYXRA_VERITY_CRT" > keys/verity.crt
    printf '%s\n' "$NYXRA_PCR_KEY" > keys/pcr.key
    printf '%s\n' "$NYXRA_PCR_CRT" > keys/pcr.crt
    echo "using release keys from repository secrets"
    echo "NYXRA_RELEASE_KEYS=1" >> "${GITHUB_ENV:-/dev/null}"
else
    make keys >/dev/null
    echo "using throwaway keys (PR build)"
fi
