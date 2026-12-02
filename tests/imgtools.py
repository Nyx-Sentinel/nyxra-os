"""Helpers that tamper with copies of a Nyxra disk image, for "must not boot" tests."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# Discoverable Partitions Specification type GUIDs.
PART_TYPES = {
    "esp": "C12A7328-F81F-11D2-BA4B-00A0C93EC93B",
    "usr-x86-64": "8484680C-9521-48C6-9C11-B0720656F69E",
    "usr-x86-64-verity": "77FF5F63-E7B6-4633-ACF4-1565B864C0E6",
    "usr-x86-64-verity-sig": "E7BB33FB-06CF-4E81-8273-E543B413E2E2",
    "root-x86-64": "4F68BCE3-E8CD-4DB1-96E7-FBCAF984B709",
    "usr-arm64": "B0E01050-EE5F-4390-949A-9101B17104E9",
    "usr-arm64-verity": "6E11A4E7-FBCA-4DED-B9E9-E1A512BB664E",
    "usr-arm64-verity-sig": "C23CE4FF-44BD-4B00-B2D4-B41B3419E02A",
    "root-arm64": "B921B045-1DF0-41C3-AF44-4C6F280D3FAE",
}


def part(kind: str, arch: str | None = None) -> str:
    """Architecture-specific partition name, e.g. part("usr-verity") -> "usr-arm64-verity" on arm64."""
    arch = arch or os.environ.get("NYXRA_ARCH", "x86-64")
    if kind == "esp":
        return "esp"
    base, _, rest = kind.partition("-")
    return f"{base}-{arch}" + (f"-{rest}" if rest else "")


def partition_extent(image: Path, part_type: str) -> tuple[int, int]:
    """Return (byte offset, byte size) of the first partition of the given type."""
    guid = PART_TYPES[part_type]
    out = subprocess.run(["sfdisk", "--json", str(image)], capture_output=True, text=True, check=True).stdout
    table = json.loads(out)["partitiontable"]
    sector = table.get("sectorsize", 512)
    for p in table["partitions"]:
        if p["type"].upper() == guid:
            return p["start"] * sector, p["size"] * sector
    raise KeyError(f"no {part_type} partition in {image}")


def _copy(image: Path, out: Path) -> Path:
    subprocess.run(["cp", "--sparse=always", str(image), str(out)], check=True)
    return out


def corrupt_partition(image: Path, part_type: str, out: Path, offset: int = 0, length: int = 4096) -> Path:
    """Copy image to out and overwrite `length` bytes at `offset` inside the partition with random data."""
    start, size = partition_extent(image, part_type)
    if offset + length > size:
        raise ValueError("corruption range exceeds partition")
    _copy(image, out)
    with out.open("r+b") as f:
        f.seek(start + offset)
        original = f.read(length)
        f.seek(start + offset)
        data = os.urandom(length)
        while data == original:
            data = os.urandom(length)
        f.write(data)
    return out


def _esp_ref(image: Path) -> str:
    start, _ = partition_extent(image, "esp")
    return f"{image}@@{start}"


def list_ukis(image: Path) -> list[str]:
    """Paths of the UKIs in the ESP's EFI/Linux directory."""
    out = subprocess.run(["mdir", "-b", "-i", _esp_ref(image), "::/EFI/Linux"],
                         capture_output=True, text=True, check=True).stdout
    return sorted("/" + line.strip().lstrip(":/") for line in out.splitlines() if line.strip().lower().endswith(".efi"))


def replace_uki_with_unsigned(image: Path, out: Path) -> Path:
    """Copy image to out and strip the Secure Boot signature from every UKI in the ESP."""
    _copy(image, out)
    ref = _esp_ref(out)
    ukis = list_ukis(out)
    if not ukis:
        raise RuntimeError("no UKIs found in ESP")
    with tempfile.TemporaryDirectory() as td:
        for uki in ukis:
            local = Path(td) / Path(uki).name
            subprocess.run(["mcopy", "-n", "-i", ref, f"::{uki}", str(local)], check=True)
            subprocess.run([shutil.which("sbattach") or "sbattach", "--remove", str(local)], check=True)
            subprocess.run(["mcopy", "-o", "-i", ref, str(local), f"::{uki}"], check=True)
    return out
