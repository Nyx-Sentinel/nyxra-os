# Secure Linux Distro — Design

**Date:** 2026-11-27
**Owner:** Alphonse
**Status:** Approved 2026-11-27
**Working name:** **Nyxra OS** (chosen by Alphonse; company brand "Nyxra", name kept in one config value)

---

## 1. Intent and why

Build a security-first Linux distribution as a long-term project. It has one
shared, hardened **core**, with separate **editions** on top, the way Parrot OS
has Home and Security editions:

- **Home edition:** a hardened everyday desktop that ordinary people can use
  without being security experts.
- **Security edition:** the same core plus penetration-testing, forensics and
  privacy tools, set up so the tools can't compromise the machine running them.

The reason is that current security distros each fix *some* problems but leave
others open (research summary, 2026-11-27):

| # | Gap in current distros | Who suffers from it today |
|---|---|---|
| 1 | Apps can read each other's data; no real sandboxing; X11 is no boundary; browsers unconfined | Nearly every desktop distro, incl. Parrot/Kali |
| 2 | No verified boot (needs an immutable, signed system) | Everyone except image-based experiments |
| 3 | Pentest tools traditionally need root; pentest distros aren't hardened themselves and assume experts | Kali, Parrot Security |
| 4 | Strong isolation is too heavy / hardware-picky (no GPU in VMs, lots of RAM) | Qubes |
| 5 | Secure options that aren't daily drivers (amnesic, Tor-only) | Tails |
| 6 | Hardening that is hard to install or removes things people need (printing, accessibility), no GUI to manage it | secureblue, Kicksecure |

Alphonse wants **all six** addressed in the core, improved over time.

## 2. Goals

- **G1 Verified boot, end to end.** Firmware → bootloader → kernel → OS files
  are all checked before use. A tampered system refuses to boot or is visibly
  flagged.
- **G2 Read-only, image-based core with safe updates.** The OS is a signed image.
  Updates install a whole new image alongside the old one; a failed boot rolls
  back automatically.
- **G3 Apps sandboxed by default.** Wayland-only desktop. Apps can't see each
  other's files or the user's whole home folder unless the user grants it. The
  browser is confined.
- **G4 Hardened kernel and system settings by default**, without the user doing
  anything.
- **G5 Usable by normal people.** A normal installer from a downloaded ISO, a
  settings screen for security features, and printing, accessibility and common
  hardware all keep working.
- **G6 A Security edition whose tools run sandboxed**, without giving them root
  on the host.
- **G7 Editions are cheap to add.** Home and Security first; others (e.g. Server)
  later, from the same build system.

## 3. Non-goals (for now)

- Anonymity by default (Tor-routed everything) — that's Tails/Whonix territory.
  Tor Browser is available as an app.
- Qubes-style per-domain virtual machines. May come later as an optional layer.
- A custom kernel fork. We use Debian's kernel with hardened configuration;
  `linux-hardened`-style patches are a later option.
- Architectures other than x86_64 in the first versions.
- Maintaining our own copy of the Debian archive. We use Debian packages and add
  only our own small set.

## 4. Anti-goals (failure even if it "works")

- Security that people turn off because it breaks their day (e.g. removing
  printing). If a protection breaks a common task, we fix the task, not drop it
  silently.
- "Kali with a new theme": a Security edition that is just a tool bundle on a
  weak base.
- Security claims we can't back up. Every protection we advertise has a test
  that proves it is on.
- A build only Alphonse's machine can produce. Builds must run in CI from the
  repo.

## 5. Constraints

- Small team: Alphonse plus Claude. Prefer reusing maintained upstream work
  over writing our own.
- Free/cheap hosting for images and updates (e.g. GitHub Releases / object
  storage).
- Base: **Debian 13 "trixie" (stable)** — decided (approach A). Its systemd
  supplies the image tooling we need (`mkosi`, `systemd-repart`,
  `systemd-sysupdate`, `ukify`, `systemd-cryptenroll`, boot counting).
- Must boot in QEMU with OVMF (UEFI + Secure Boot + software TPM) for development
  and CI.

## 6. Approaches considered

| Approach | Summary | Trade-off | Verdict |
|---|---|---|---|
| **A. Debian, image-based (mkosi + systemd)** | Build signed read-only images from Debian packages; A/B updates via `systemd-sysupdate`; dm-verity + signed UKIs for verified boot. | Full control and true verified boot; Debian base matches Parrot/Kali and Kicksecure's hardening. More tooling to assemble up front. | **Chosen** |
| B. Fedora Atomic (like secureblue) | Layer hardening on Fedora's ready-made immutable images. | Fastest start, but we'd be a "better secureblue", verified boot partial, pentest tools fight the base. | Rejected |
| C. Mutable Debian + hardening packages (like Parrot) | Classic installed system with hardening on top. | Cannot deliver verified boot (gap 2). | Rejected |

Picked by: Claude (Alphonse handed over technical choices), Alphonse said "ok go".

## 7. The design

### 7.1 Repository and build

- One git repo. `mkosi` configuration builds every image; editions are **mkosi
  profiles** sharing a common core config. [my call]
  ```
  mkosi.conf            # core: base packages, hardening, partitions
  mkosi.profiles/home/  # Home edition additions
  mkosi.profiles/security/
  mkosi.extra/          # our config files dropped into the image
  packages/             # our own small Debian packages (security center, etc.)
  tests/                # QEMU-based tests that prove each protection is on
  ```
- CI builds each edition, signs it, runs the test suite in QEMU, and publishes
  images + update manifests.
- Aim for reproducible builds (same inputs → same image) where Debian allows.

### 7.2 Disk layout and immutability (G2)

Created by `systemd-repart` at install time:

| Partition | Contents | Notes |
|---|---|---|
| ESP | systemd-boot + signed UKIs | |
| `usr-A` / `usr-A-verity` / `usr-A-verity-sig` | OS image, read-only | dm-verity protected, signature checked |
| `usr-B` (+ verity, sig) | Slot for next update | |
| root | `/etc`, `/var`, `/home` | LUKS2 encrypted |

- Only `/usr` is the OS. `/etc` starts from factory defaults shipped in `/usr`
  (systemd `tmpfiles`/factory-reset model); local changes are allowed and
  survive updates.
- Updates: `systemd-sysupdate` downloads the new signed `/usr` + UKI into the
  inactive slot. Next boot uses it; **boot counting** in systemd-boot falls
  back to the previous slot if the new one doesn't reach "boot complete".
- Optional factory reset: wipe the root partition, keep the OS.

### 7.3 Verified boot and encryption (G1)

- **Chain:** UEFI Secure Boot → systemd-boot → signed **Unified Kernel Image**
  (kernel + initrd + command line, which carries the `/usr` verity root hash) →
  dm-verity checks every block of `/usr` as it's read.
- **Keys:** our own signing keys (kept offline / in CI secrets, with documented
  rotation). In v1 users enroll our key (systemd-boot can enroll keys when
  firmware is in Setup Mode; documented fallback via MOK). Getting a
  Microsoft-signed shim is a later milestone.
- **Disk encryption:** LUKS2 on the root partition, unlocked by **TPM2 + PIN**
  via `systemd-cryptenroll`, bound to a *signed* PCR policy so legitimate
  updates don't break unlocking. Recovery key generated at install and shown
  once. Machines without TPM2 fall back to a passphrase.
- Kernel: module signature enforcement on, kernel **lockdown = integrity**.

### 7.4 Kernel and system hardening (G4)

- Start from **Kicksecure's `security-misc`** (sysctls, boot parameters, DMA
  mitigations, module blacklist, etc.), packaged or vendored, with any changes
  documented. Follow KSPP recommendations.
- No SUID binaries in the image where avoidable; admin actions go through
  polkit / `run0` instead of `sudo`. [my call]
- AppArmor enforcing (Debian default), plus profiles from the **apparmor.d**
  project for base-system programs.
- Firewall on by default (nftables): deny inbound, allow outbound.
- `hardened_malloc` available; enabling it system-wide is evaluated per edition
  (it can break some apps).
- Unprivileged user namespaces: restricted, but kept usable for the sandboxing
  tools that depend on them (bubblewrap/Flatpak, rootless Podman). The builder
  must find the setting that keeps both working.

### 7.5 Desktop and app sandboxing (G3)

- **GNOME on Wayland only.** No X11 session. Xwayland is off for sandboxed apps
  by default and granted per app. [my call — GNOME has the most complete
  Wayland, portal and permission support]
- **User apps come from Flatpak** (Flathub, verified apps by default) with a
  stricter global default: no access to the whole home folder, devices or
  session bus unless granted; files come in via portals (file picker).
- A **permissions screen** (Flatseal-style, built into our Security Center)
  shows and changes each app's access.
- **Browser:** ships preinstalled and confined. Recommendation: a hardened
  Chromium (stronger sandbox) with Firefox offered as an alternative. [builder
  decides final pick after testing]
- Command-line/dev work happens in containers (Distrobox/Toolbox on Podman), so
  the read-only base stays clean.

### 7.6 Usability (G5)

- **Installer:** boots from a downloaded ISO; v1 is a simple guided text/GUI
  flow that runs `systemd-repart`, sets up encryption + TPM, user account and
  key enrollment. Polished GUI installer is a later milestone.
- **Security Center app** (our own package): one screen that shows the status of
  every protection (verified boot, encryption, updates, firewall, app
  permissions), explains each in plain language, and lets the user change the
  safe ones.
- Must keep working: printing (CUPS, confined), scanning, Bluetooth, Wi-Fi,
  accessibility (Orca screen reader, magnifier), multiple monitors, GPU
  acceleration on Intel, AMD and NVIDIA (see §11).

### 7.7 Editions

**Core** (in every edition): everything in 7.2–7.6 except the desktop.

**Home edition:** core + GNOME desktop, Flatpak, browser, Security Center,
everyday apps as Flatpaks (office, media), Tor Browser available.

**Security edition (G6):** Home edition + a sandboxed security toolkit:

- Tools run in **rootless Podman containers** built from Kali's repositories,
  grouped by category (recon, web, wireless, password, forensics, reverse
  engineering). [my call on grouping]
- A launcher (`nyxra-tool`, plus menu entries) runs a tool in its container.
  Containers are **disposable by default** (fresh each run).
- Each container gets only the capabilities it needs (e.g. `CAP_NET_RAW` for
  packet tools) inside its own user namespace — **never host root**.
- Tools see only a per-engagement **project folder**, not the user's home.
- Hardware passthrough on request (USB Wi-Fi adapters for wireless tools,
  USB devices for forensics), shown clearly in the UI.
- Optional: route a container's traffic through Tor or a VPN.

**Later editions:** Server (no desktop, same core), possibly a VM-isolated
edition.

### 7.8 Testing (backs the anti-goal "claims we can't back up")

Automated QEMU tests (OVMF + Secure Boot + swtpm) for each protection, e.g.:
- tampered `/usr` block → boot fails/flags; unsigned UKI → refused
- update installs to the other slot; a broken update rolls back
- disk unlocks via TPM; changed boot chain → asks for recovery key
- a Flatpak app can't read `~/Documents` without a grant
- Security edition: `nmap` scan works from its container while the container
  has no access to the host home folder and no host root

## 8. Milestones

1. **v0.1 "It boots, verified"** — core image built by mkosi in CI; boots in
   QEMU with Secure Boot, signed UKI, dm-verity `/usr`, encrypted root.
2. **v0.2 "Safe updates"** — A/B updates via sysupdate from a test server,
   rollback via boot counting.
3. **v0.3 "Hardened"** — security-misc, AppArmor profiles, firewall, no-SUID.
4. **v0.4 "Home edition"** — GNOME Wayland, Flatpak defaults, browser, simple
   installer ISO (standalone install).
   - **v0.4.1 "Dual-boot"** — installer option to install beside Windows.
5. **v0.5 "Security edition"** — sandboxed tool containers + launcher, privileged
   helper, signed NVIDIA drivers + GPU access for containers.
6. **v0.6 "Security Center"** — status/permissions app.
7. **v1.0** — real-hardware testing, docs, public release.

### 8.1 Platforms roadmap (decided by Alphonse 2026-11-27, after v0.1)

v0.1 targets x86_64 only. Further platforms are built from the same mkosi
config, in this order:

| # | Platform | Protections that carry over | Limits to design around |
|---|---|---|---|
| 1 | **ARM64** (UTM/Parallels on Apple Silicon, ARM servers) | All: Secure Boot, signed verity `/usr`, TPM2 LUKS root | CI needs ARM UEFI firmware (AAVMF) + swtpm |
| 2 | **Cloud images** (AWS, GCP, Azure) | Nearly all: each offers UEFI Secure Boot and a vTPM (AWS NitroTPM, GCP Shielded VM, Azure Trusted Launch) | Per-cloud image format, key enrollment and upload pipeline |
| 3 | **Docker/OCI base image** | Hardened packages/config; Security edition tools | Shares the host kernel: no verified boot, lockdown or disk encryption — market it as a hardened base image, not an OS |
| 4 | **Raspberry Pi 4/5** | Signed verity `/usr`, hardening, Security edition | No standard UEFI Secure Boot or TPM; use Pi 5 signed boot and an optional TPM HAT, and document the gap |

Every platform keeps the anti-goal "no security claims we can't back up":
its docs state exactly which protections it has.

## 9. Left to the builder

- Exact mkosi config, package lists, partition sizes.
- How `/etc` defaults and user changes are merged.
- Key storage and signing workflow in CI.
- Final browser choice (7.5) after testing.
- The user-namespace setting that keeps Flatpak and rootless Podman working.
- Installer implementation for v1.
- Security Center technology (GTK4/libadwaita suggested).
- Container image build and update schedule for the Security edition.

## 10. Calls made after review [my calls]

- **Threat model for G1.** Verified boot protects the OS (`/usr`, kernel,
  bootloader) against offline tampering and against changes surviving an update.
  Because `/etc` is writable, a root-level attacker could still persist there.
  So: systemd units, generators and PAM config load **only from `/usr`** by
  default; `/etc` overrides are limited to an allowlist of config files, and the
  Security Center flags any change outside it. Authenticated disk encryption
  (dm-integrity) is **not** in v1, and that limit is documented.
- **"Never host root" in the Security edition** means tools never run as host
  root. A **small privileged helper on the host** is allowed. It does only a
  fixed list of actions (move a Wi-Fi interface into a container and set monitor
  mode, give a container a real network interface for raw-packet scans, attach a
  block device read-only). Each action is approved through polkit, logged, and
  covered by tests. Tools that can't work this way can move into a lightweight VM
  later.
- **Secure Boot keys.** The installer **adds** our key alongside Microsoft's
  instead of replacing them, so GPU/network firmware and Windows keep working. A
  Microsoft-signed shim remains the path to "just works" for v1.0.

## 11. Decided by Alphonse after review

- **NVIDIA must work** — pentest tools (e.g. hashcat, GPU cracking) need the
  GPU. CI builds and signs NVIDIA's **open kernel modules** for every release
  kernel, shipped in the image (or as a signed system extension) so module
  signing and lockdown stay on. In the Security edition, containers get GPU
  access through the NVIDIA Container Toolkit (CDI) without host root. Intel/AMD
  GPU compute (ROCm/OpenCL) is covered too. Lands with the Security edition
  (v0.5); the Home edition gets the display driver at the same time.
- **Installer offers both standalone and dual-boot.**
  - *Standalone:* erase the whole disk.
  - *Dual-boot:* install beside an existing OS (usually Windows) by shrinking a
    partition or using free space, with our boot entry next to Windows' in the
    boot menu.
  - Dual-boot safety rules: require a backup confirmation, refuse to shrink a
    BitLocker-locked or unhealthy NTFS partition, and **warn that changing Secure
    Boot keys can make Windows ask for its BitLocker recovery key**, so the user
    must have it ready.
  - Standalone ships in v0.4; dual-boot follows as its own milestone (v0.4.1)
    because it carries the most data-loss risk and needs the most testing.
