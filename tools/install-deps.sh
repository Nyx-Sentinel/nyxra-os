#!/bin/sh
# Install host build/test dependencies and the pinned mkosi.
set -eu
cd "$(dirname "$0")/.."
sudo apt-get update
sudo apt-get install -y qemu-system-x86 ovmf swtpm swtpm-tools python3-pytest python3-pexpect \
    openssl pipx sbsigntool fdisk erofs-utils mtools dosfstools cryptsetup-bin debian-archive-keyring \
    systemd-container uidmap
pipx install --force "git+https://github.com/systemd/mkosi@$(cat tools/mkosi.version)"
