#!/bin/sh
# Boot a Nyxra TEST image on a Mac with Homebrew QEMU + swtpm
# (UEFI Secure Boot firmware + virtual TPM 2.0, like the CI tests).
#
#   brew install qemu swtpm
#   tools/run-mac.sh ~/Downloads/nyxra-test.raw          # first run: fresh VM
#   tools/run-mac.sh ~/Downloads/nyxra-test.raw          # later runs: same VM, data kept
#   tools/run-mac.sh ~/Downloads/nyxra-test.raw --reset  # start over
#
# Quit QEMU with Ctrl-a then x. On Apple-chip Macs this emulates an x86 PC: slow, but it works.
set -eu

img="${1:-}"
if [ -z "$img" ]; then
    echo "usage: tools/run-mac.sh <nyxra-test.raw> [--reset]" >&2
    exit 2
fi
[ -f "$img" ] || { echo "no such image: $img" >&2; exit 2; }

share="${NYXRA_QEMU_SHARE:-$(brew --prefix qemu 2>/dev/null)/share/qemu}"
vm="${NYXRA_VM_DIR:-$HOME/.nyxra-vm}"
code="$share/edk2-x86_64-secure-code.fd"
[ -f "$code" ] || { echo "QEMU firmware not found in $share — run: brew install qemu swtpm" >&2; exit 2; }

run() { if [ -n "${NYXRA_DRY_RUN:-}" ]; then echo "$*"; else "$@"; fi; }

[ "${2:-}" = "--reset" ] && rm -rf "$vm"
mkdir -p "$vm/tpm"
if [ ! -f "$vm/disk.raw" ]; then
    # Work on a copy (the download stays untouched) with room for the encrypted root.
    cp "$img" "$vm/disk.raw"
    run qemu-img resize -f raw "$vm/disk.raw" +8G
    # Empty Secure Boot variables: Nyxra enrolls its own keys on first boot.
    cp "$share/edk2-i386-vars.fd" "$vm/vars.fd"
fi

run swtpm socket --tpm2 --tpmstate "dir=$vm/tpm" --ctrl "type=unixio,path=$vm/swtpm.sock" --daemon
[ -n "${NYXRA_DRY_RUN:-}" ] || sleep 1

run qemu-system-x86_64 \
    -machine q35,smm=on -accel tcg -cpu max -m 2048 -smp 2 \
    -nographic -serial mon:stdio \
    -global driver=cfi.pflash01,property=secure,value=on \
    -drive "if=pflash,format=raw,unit=0,readonly=on,file=$code" \
    -drive "if=pflash,format=raw,unit=1,file=$vm/vars.fd" \
    -drive "if=virtio,format=raw,file=$vm/disk.raw" \
    -chardev "socket,id=chrtpm,path=$vm/swtpm.sock" \
    -tpmdev emulator,id=tpm0,chardev=chrtpm -device tpm-tis,tpmdev=tpm0
