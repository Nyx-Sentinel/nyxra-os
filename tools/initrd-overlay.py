#!/usr/bin/env python3
"""Write a small newc cpio that mkosi appends to its default initrd (via $ARTIFACTDIR/io.mkosi.initrd/).

It carries Nyxra's drop-ins for units that run in the initrd.
Usage: tools/initrd-overlay.py [--test-diagnostics] [--no-tpm] OUT.cpio
--no-tpm (CI-only notpm image): leave out the drop-in that makes repart wait for the TPM.
"""
import sys
from pathlib import Path

# path in the initrd -> file content
FILES = {
    "usr/lib/systemd/system/systemd-repart.service.d/10-nyxra-tpm.conf": (
        "# Nyxra: create the encrypted root only once the TPM is there. On slow or emulated\n"
        "# machines the TPM driver can come up after systemd-repart would otherwise start.\n"
        "[Unit]\n"
        "Wants=tpm2.target\n"
        "After=tpm2.target\n"
    ),
}


# Test images only: before repart, print what the kernel sees of the TPM (into the journal and console).
DIAG_SCRIPT = (
    "echo cmdline: $(cat /proc/cmdline); "
    "ls -l /dev/tpm* /sys/class/tpm 2>&1; "
    "echo acpi: $(ls /sys/firmware/acpi/tables 2>&1); "
    "echo devices: $(ls /sys/bus/platform/devices /sys/bus/acpi/devices 2>/dev/null | grep -i -e tpm -e MSFT0101 -e IFX); "
    "echo modules: $(grep -i tpm /proc/modules); "
    "dmesg 2>&1 | grep -i -e tpm -e MSFT0101 -e tcg | tail -n 30; "
    "echo modprobe: $(modprobe -v tpm_tis 2>&1); sleep 3; "
    "ls -l /dev/tpm* 2>&1; dmesg 2>&1 | grep -i tpm | tail -n 5"
)
DIAG_FILES = {
    "usr/lib/systemd/system/nyxra-tpm-diag.service": (
        "# Nyxra TEST images only: TPM diagnostics before the encrypted root is created.\n"
        "[Unit]\n"
        "Description=Nyxra test: TPM diagnostics\n"
        "DefaultDependencies=no\n"
        "After=systemd-udevd.service systemd-modules-load.service\n"
        "Before=systemd-repart.service\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        "StandardOutput=journal+console\n"
        "StandardError=journal+console\n"
        # systemd expands $NAME in ExecStart=, so every literal $ is written as $$.
        f"ExecStart=/bin/sh -c '({DIAG_SCRIPT.replace('$', '$$')}) 2>&1 | sed \"s/^/NYXRA-DIAG /\"'\n"
    ),
}
DIAG_LINKS = {
    "usr/lib/systemd/system/initrd.target.wants/nyxra-tpm-diag.service": "../nyxra-tpm-diag.service",
}


def entry(ino: int, name: str, mode: int, data: bytes = b"") -> bytes:
    name_b = name.encode() + b"\0"
    fields = [ino, mode, 0, 0, 1 if mode & 0o040000 == 0 else 2, 0, len(data), 0, 0, 0, 0, len(name_b), 0]
    out = b"070701" + b"".join(b"%08X" % f for f in fields) + name_b
    out += b"\0" * (-len(out) % 4)
    out += data + b"\0" * (-len(data) % 4)
    return out


def build(files: dict[str, str], links: dict[str, str] | None = None) -> bytes:
    links = links or {}
    paths = [*files, *links]
    dirs = sorted({str(Path(p).parents[i]) for p in paths for i in range(len(Path(p).parents) - 1)})
    blob, ino = b"", 1
    for d in dirs:
        blob += entry(ino, d, 0o040755)
        ino += 1
    for path, content in sorted(files.items()):
        blob += entry(ino, path, 0o100644, content.encode())
        ino += 1
    for path, target in sorted(links.items()):
        blob += entry(ino, path, 0o120777, target.encode())
        ino += 1
    blob += entry(ino, "TRAILER!!!", 0)
    return blob + b"\0" * (-len(blob) % 512)


if __name__ == "__main__":
    args = sys.argv[1:]
    diagnostics = "--test-diagnostics" in args
    out = Path([a for a in args if not a.startswith("--")][0])
    out.parent.mkdir(parents=True, exist_ok=True)
    files, links = dict(FILES), {}
    if "--no-tpm" in args:
        # tpm2.target Wants= /dev/tpmrm0; with no TPM that wait outlasts the root-device timeout.
        files.pop("usr/lib/systemd/system/systemd-repart.service.d/10-nyxra-tpm.conf")
    if diagnostics:
        files.update(DIAG_FILES)
        links.update(DIAG_LINKS)
    out.write_bytes(build(files, links))
