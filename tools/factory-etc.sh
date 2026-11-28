#!/bin/sh
# Prepare an image root that ships only /usr:
#  - copy /etc to /usr/share/factory/etc (restored on boot by nyxra-factory-etc.service)
#  - move unit enablement symlinks from /etc into /usr so they work on the very first boot
# Usage: tools/factory-etc.sh ROOT
set -eu
root="$1"
factory="$root/usr/share/factory/etc"
rm -rf "$factory"
mkdir -p "$root/usr/share/factory"
cp -a "$root/etc" "$factory"
# Per-machine identity is generated on first boot, never shipped.
rm -f "$factory/machine-id" "$factory/hostid"
rm -rf "$factory/ssh/"ssh_host_*_key* 2>/dev/null || true
if [ -d "$root/etc/systemd/system" ]; then
    (cd "$root/etc/systemd/system" && find . -mindepth 1 \( -type l -o -type d \) -print) | while read -r rel; do
        src="$root/etc/systemd/system/$rel"
        dst="$root/usr/lib/systemd/system/$rel"
        if [ -L "$src" ]; then
            [ -e "$dst" ] || [ -L "$dst" ] || { mkdir -p "$(dirname "$dst")"; cp -P "$src" "$dst"; }
        fi
    done
fi
