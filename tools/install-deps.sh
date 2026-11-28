#!/bin/sh
# Install host build/test dependencies and the pinned mkosi.
set -eu
cd "$(dirname "$0")/.."
sudo apt-get update
case "$(uname -m)" in
    aarch64) VM_PKGS="qemu-system-arm qemu-efi-aarch64" ;;
    *)       VM_PKGS="qemu-system-x86 ovmf" ;;
esac
# shellcheck disable=SC2086
sudo apt-get install -y $VM_PKGS qemu-utils swtpm swtpm-tools python3-pytest python3-pexpect \
    openssl pipx sbsigntool fdisk erofs-utils mtools dosfstools cryptsetup-bin debian-archive-keyring \
    systemd-container uidmap
pipx install --force "git+https://github.com/systemd/mkosi@$(cat tools/mkosi.version)"
