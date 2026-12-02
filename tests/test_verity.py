"""Task 3: /usr is a read-only erofs protected by signed dm-verity; tampering stops the boot."""
import pytest
import re

from imgtools import corrupt_partition, part, partition_extent
from vm import boot, reached_shell


@pytest.mark.core
def test_usr_is_verity_and_readonly(vm):
    _, out = vm.run("findmnt -no SOURCE,FSTYPE,OPTIONS /usr")
    src, fstype, opts = out.split()
    assert src == "/dev/mapper/usr" and fstype == "erofs" and "ro" in opts.split(",")


@pytest.mark.core
def test_verity_verified(vm):
    _, out = vm.run("veritysetup status usr")
    assert "status:      verified" in out


@pytest.mark.core
def test_usr_not_writable(vm):
    code, _ = vm.run("touch /usr/nyxra-test", check=False)
    assert code != 0


def test_usrhash_in_cmdline(vm):
    _, out = vm.run("cat /proc/cmdline")
    assert "usrhash=" in out


def test_etc_populated_from_factory(vm):
    # Files only the factory copy provides (sysusers/PID 1 create passwd and machine-id themselves).
    _, out = vm.run("test -s /etc/pam.d/login && cat /etc/hostname")
    assert out.strip() == "nyxra"


def test_image_has_signed_verity_partitions(test_image):
    for kind in ("usr", "usr-verity", "usr-verity-sig", "esp"):
        partition_extent(test_image, part(kind))  # raises KeyError if missing


def test_tampered_usr_does_not_boot(test_image, tmp_path):
    bad = corrupt_partition(test_image, part("usr"), tmp_path / "bad.raw", offset=0, length=4096)
    with boot(bad) as v:
        assert not reached_shell(v)
        assert re.search(r"verity.*(corrupt|fail|error|invalid)", v.console_log, re.I | re.S)
