"""Unit tests for the image tampering helpers, on a small synthetic GPT image (no VM)."""
import json
import shutil
import subprocess

import pytest

import imgtools

pytestmark = pytest.mark.skipif(not all(shutil.which(t) for t in ("sfdisk", "mkfs.vfat", "mcopy")),
                                reason="needs sfdisk, dosfstools, mtools")

ESP_GUID = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
USR_X86_64_GUID = "8484680C-9521-48C6-9C11-B0720656F69E"


@pytest.fixture
def gpt_image(tmp_path):
    img = tmp_path / "img.raw"
    subprocess.run(["truncate", "-s", "64M", str(img)], check=True)
    layout = f"label: gpt\nsize=32M, type={ESP_GUID}\nsize=16M, type={USR_X86_64_GUID}\n"
    subprocess.run(["sfdisk", "-q", str(img)], input=layout, text=True, check=True)
    start, size = imgtools.partition_extent(img, "esp")
    esp = tmp_path / "esp.fat"
    subprocess.run(["truncate", "-s", str(size), str(esp)], check=True)
    subprocess.run(["mkfs.vfat", "-F", "32", str(esp)], check=True, capture_output=True)
    subprocess.run(["mmd", "-i", str(esp), "::/EFI", "::/EFI/Linux"], check=True)
    (tmp_path / "k.efi").write_bytes(b"MZ-fake-uki")
    subprocess.run(["mcopy", "-i", str(esp), str(tmp_path / "k.efi"), "::/EFI/Linux/nyxra.efi"], check=True)
    with img.open("r+b") as f:
        f.seek(start)
        f.write(esp.read_bytes())
    return img


def test_partition_extent_finds_usr(gpt_image):
    start, size = imgtools.partition_extent(gpt_image, "usr-x86-64")
    table = json.loads(subprocess.run(["sfdisk", "--json", str(gpt_image)], capture_output=True, text=True).stdout)
    second = table["partitiontable"]["partitions"][1]
    assert start == second["start"] * 512 and size == second["size"] * 512


def test_partition_extent_unknown_type(gpt_image):
    with pytest.raises(KeyError):
        imgtools.partition_extent(gpt_image, "root-x86-64")


def test_corrupt_partition_changes_only_that_partition(gpt_image, tmp_path):
    out = imgtools.corrupt_partition(gpt_image, "usr-x86-64", tmp_path / "bad.raw", offset=0, length=4096)
    start, _ = imgtools.partition_extent(gpt_image, "usr-x86-64")
    a, b = gpt_image.read_bytes(), out.read_bytes()
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    assert diff and min(diff) >= start and max(diff) < start + 4096
    assert gpt_image.read_bytes() == a  # original untouched


def test_list_ukis(gpt_image):
    assert imgtools.list_ukis(gpt_image) == ["/EFI/Linux/nyxra.efi"]
