#!/usr/bin/env python3
"""Write a small newc cpio that mkosi appends to its default initrd (via $ARTIFACTDIR/io.mkosi.initrd/).

It carries Nyxra's drop-ins for units that run in the initrd. Usage: tools/initrd-overlay.py OUT.cpio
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


def entry(ino: int, name: str, mode: int, data: bytes = b"") -> bytes:
    name_b = name.encode() + b"\0"
    fields = [ino, mode, 0, 0, 1 if mode & 0o040000 == 0 else 2, 0, len(data), 0, 0, 0, 0, len(name_b), 0]
    out = b"070701" + b"".join(b"%08X" % f for f in fields) + name_b
    out += b"\0" * (-len(out) % 4)
    out += data + b"\0" * (-len(data) % 4)
    return out


def build(files: dict[str, str]) -> bytes:
    dirs = sorted({str(Path(p).parents[i]) for p in files for i in range(len(Path(p).parents) - 1)})
    blob, ino = b"", 1
    for d in dirs:
        blob += entry(ino, d, 0o040755)
        ino += 1
    for path, content in sorted(files.items()):
        blob += entry(ino, path, 0o100644, content.encode())
        ino += 1
    blob += entry(ino, "TRAILER!!!", 0)
    return blob + b"\0" * (-len(blob) % 512)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(build(FILES))
