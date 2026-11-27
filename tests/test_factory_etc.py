"""Unit tests for tools/factory-etc.sh on a fake image root (no VM)."""
import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools/factory-etc.sh"


def make_root(tmp_path):
    root = tmp_path / "root"
    (root / "etc/pam.d").mkdir(parents=True)
    (root / "etc/pam.d/login").write_text("auth required pam_unix.so\n")
    (root / "etc/passwd").write_text("root:x:0:0::/root:/bin/bash\n")
    (root / "etc/machine-id").write_text("abc\n")
    wants = root / "etc/systemd/system/multi-user.target.wants"
    wants.mkdir(parents=True)
    os.symlink("/usr/lib/systemd/system/foo.service", wants / "foo.service")
    (root / "usr/lib/systemd/system").mkdir(parents=True)
    return root


def test_factory_copy_created(tmp_path):
    root = make_root(tmp_path)
    subprocess.run([str(SCRIPT), str(root)], check=True)
    assert (root / "usr/share/factory/etc/pam.d/login").exists()
    assert (root / "usr/share/factory/etc/passwd").exists()


def test_machine_id_not_in_factory(tmp_path):
    root = make_root(tmp_path)
    subprocess.run([str(SCRIPT), str(root)], check=True)
    assert not (root / "usr/share/factory/etc/machine-id").exists()


def test_enablement_moved_to_usr(tmp_path):
    root = make_root(tmp_path)
    subprocess.run([str(SCRIPT), str(root)], check=True)
    link = root / "usr/lib/systemd/system/multi-user.target.wants/foo.service"
    assert link.is_symlink() and os.readlink(link) == "/usr/lib/systemd/system/foo.service"


def test_restore_unit_runs_before_sysusers():
    unit = (SCRIPT.parent.parent / "mkosi.extra/usr/lib/systemd/system/nyxra-factory-etc.service").read_text()
    assert "DefaultDependencies=no" in unit
    before = next(l for l in unit.splitlines() if l.startswith("Before="))
    for u in ("systemd-sysusers.service", "systemd-firstboot.service", "systemd-tmpfiles-setup.service"):
        assert u in before
    assert "cp -an" in unit or "--no-clobber" in unit
