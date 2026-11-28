#!/bin/sh
# Boot a Nyxra TEST image on a Mac with Homebrew QEMU + swtpm (UEFI firmware + virtual TPM 2.0).
#
#   brew install qemu swtpm
#   tools/run-mac.sh ~/Downloads/nyxra-test-arm64.raw   # ARM64: native speed (Apple Hypervisor)
#   tools/run-mac.sh ~/Downloads/nyxra-test.raw         # x86-64: emulated, slow
#   ... --reset                                         # start that VM over
#
# The architecture comes from the file name (*arm64* = ARM64), or NYXRA_ARCH=x86-64|arm64.
# Each architecture keeps its own VM in ~/.nyxra-vm-<arch>, so data survives between runs.
# Quit QEMU with Ctrl-a then x. For Secure Boot on ARM64, VMware Fusion is the supported path
# (docs/testing-on-fusion.md); here the image may boot with Nyxra's "Secure Boot is disabled" warning.
set -eu

img="${1:-}"
if [ -z "$img" ]; then
    echo "usage: tools/run-mac.sh <nyxra-test[-arm64].raw> [--reset]" >&2
    exit 2
fi
[ -f "$img" ] || { echo "no such image: $img" >&2; exit 2; }

case "$(basename "$img")" in
    *arm64*) named=arm64 ;;
    *)       named=x86-64 ;;
esac
arch="${NYXRA_ARCH:-$named}"
if [ "$named" = arm64 ] && [ "$arch" != arm64 ]; then
    echo "$(basename "$img") is an arm64 image, but NYXRA_ARCH=$arch was requested" >&2
    exit 2
fi

share="${NYXRA_QEMU_SHARE:-$(brew --prefix qemu 2>/dev/null)/share/qemu}"
vm="${NYXRA_VM_DIR:-$HOME/.nyxra-vm-$arch}"
if [ "$arch" = arm64 ]; then
    code="$share/edk2-aarch64-code.fd"
    vars_template="$share/edk2-arm-vars.fd"
else
    code="$share/edk2-x86_64-secure-code.fd"
    vars_template="$share/edk2-i386-vars.fd"
fi
[ -f "$code" ] || { echo "QEMU firmware not found in $share — run: brew install qemu swtpm" >&2; exit 2; }

run() { if [ -n "${NYXRA_DRY_RUN:-}" ]; then echo "$*"; else "$@"; fi; }

[ "${2:-}" = "--reset" ] && rm -rf "$vm"
mkdir -p "$vm/tpm"
if [ ! -f "$vm/disk.raw" ]; then
    # Work on a copy (the download stays untouched) with room for the encrypted root.
    cp "$img" "$vm/disk.raw"
    run qemu-img resize -f raw "$vm/disk.raw" +8G
    # Empty variable store: Nyxra enrolls its own Secure Boot keys on first boot where the firmware allows.
    cp "$vars_template" "$vm/vars.fd"
fi

run swtpm socket --tpm2 --tpmstate "dir=$vm/tpm" --ctrl "type=unixio,path=$vm/swtpm.sock" --daemon
[ -n "${NYXRA_DRY_RUN:-}" ] || sleep 1

if [ "$arch" = arm64 ]; then
    run qemu-system-aarch64 \
        -machine virt,highmem=on -accel hvf -cpu host -m 4096 -smp 4 \
        -nographic -serial mon:stdio \
        -drive "if=pflash,format=raw,unit=0,readonly=on,file=$code" \
        -drive "if=pflash,format=raw,unit=1,file=$vm/vars.fd" \
        -drive "if=virtio,format=raw,file=$vm/disk.raw" \
        -chardev "socket,id=chrtpm,path=$vm/swtpm.sock" \
        -tpmdev emulator,id=tpm0,chardev=chrtpm -device tpm-tis-device,tpmdev=tpm0
else
    run qemu-system-x86_64 \
        -machine q35,smm=on -accel tcg -cpu max -m 2048 -smp 2 \
        -nographic -serial mon:stdio \
        -global driver=cfi.pflash01,property=secure,value=on \
        -drive "if=pflash,format=raw,unit=0,readonly=on,file=$code" \
        -drive "if=pflash,format=raw,unit=1,file=$vm/vars.fd" \
        -drive "if=virtio,format=raw,file=$vm/disk.raw" \
        -chardev "socket,id=chrtpm,path=$vm/swtpm.sock" \
        -tpmdev emulator,id=tpm0,chardev=chrtpm -device tpm-tis,tpmdev=tpm0
fi
