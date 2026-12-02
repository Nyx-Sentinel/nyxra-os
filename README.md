# Nyxra OS

A security-first Linux distribution built on Debian 13, with a shared hardened
core and separate editions (Home, Security).

**Status:** early development, v0.1 "It boots, verified". Not for daily use yet.

## What v0.1 does

- **Verified boot:** UEFI Secure Boot → systemd-boot → signed Unified Kernel Image.
- **Read-only OS:** `/usr` is an erofs image checked block by block with signed dm-verity.
- **Encrypted data:** on first boot the root partition (`/etc`, `/var`, `/home`) is created as
  LUKS2, unlocked by the TPM2 through a signed PCR policy.
- **Kernel lockdown** (`integrity`) and enforced module signatures.

Every protection has an automated test that boots the image in QEMU (`tests/`).

## Build

Needs a Debian/Ubuntu Linux host.

```sh
tools/install-deps.sh   # QEMU, OVMF, swtpm, pytest, pinned mkosi
make keys               # throwaway development signing keys in keys/ (never commit them)
make build-test         # mkosi.output/nyxra-test.raw (test image with root autologin on serial)
make test               # boot tests (fast with /dev/kvm, slow without)
make check              # quick tests that don't boot a VM
make build              # mkosi.output/nyxra.raw (release image, no autologin)
```

Images built with `make build-test` log in as root automatically. Never publish them.

## Try it

Download a test image from the latest green **build** run:

- **VMware Fusion (Apple-chip Macs, ARM64):** [`docs/testing-on-fusion.md`](docs/testing-on-fusion.md)
- **QEMU on a Mac (ARM64 fast, x86-64 emulated):** [`docs/testing-on-mac.md`](docs/testing-on-mac.md)

Build for either architecture with `make build-test ARCH=x86-64` (default) or `ARCH=arm64`.

## Docs

- Design: [`docs/superpowers/specs/2026-11-27-secure-distro-design.md`](docs/superpowers/specs/2026-11-27-secure-distro-design.md)
- v0.1 plan: [`docs/superpowers/plans/2026-11-27-v0.1-verified-boot.md`](docs/superpowers/plans/2026-11-27-v0.1-verified-boot.md)
