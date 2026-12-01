"""tools/initrd-overlay.py: the extra initrd mkosi appends to its default one (no VM)."""
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "tools/initrd-overlay.py"
DROPIN = "usr/lib/systemd/system/systemd-repart.service.d/10-nyxra-tpm.conf"


def read_newc(data: bytes) -> dict[str, bytes]:
    """Minimal newc ("070701") cpio reader."""
    files, off = {}, 0
    while True:
        hdr = data[off:off + 110]
        assert hdr[:6] == b"070701", hdr[:6]
        f = [int(hdr[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
        mode, size, namesize = f[1], f[6], f[11]
        name = data[off + 110:off + 110 + namesize - 1].decode()
        off = (off + 110 + namesize + 3) & ~3
        body = data[off:off + size]
        off = (off + size + 3) & ~3
        if name == "TRAILER!!!":
            return files
        files[name] = (mode, body)


def build(tmp_path):
    out = tmp_path / "io.mkosi.initrd" / "50-nyxra.cpio"
    subprocess.run(["python3", str(TOOL), str(out)], check=True)
    return read_newc(out.read_bytes())


def test_repart_waits_for_the_tpm(tmp_path):
    files = build(tmp_path)
    mode, body = files[DROPIN]
    text = body.decode()
    assert "After=tpm2.target" in text and "Wants=tpm2.target" in text
    assert mode & 0o170000 == 0o100000 and mode & 0o777 == 0o644


def test_parent_directories_are_listed(tmp_path):
    files = build(tmp_path)
    for d in ("usr", "usr/lib", "usr/lib/systemd", "usr/lib/systemd/system",
              "usr/lib/systemd/system/systemd-repart.service.d"):
        assert files[d][0] & 0o170000 == 0o040000, d


def test_finalize_writes_the_overlay_into_the_artifact_dir():
    script = (REPO / "mkosi.finalize").read_text()
    assert 'tools/initrd-overlay.py" $DIAG "$ARTIFACTDIR/io.mkosi.initrd/' in script
    assert "factory-etc.sh" in script


def test_arm_waits_for_the_tpm_device():
    assert "systemd.tpm2_wait=1" in (REPO / "mkosi.conf.d/10-arm64.conf").read_text()


DIAG = "usr/lib/systemd/system/nyxra-tpm-diag.service"
DIAG_WANT = "usr/lib/systemd/system/initrd.target.wants/nyxra-tpm-diag.service"


def build_args(tmp_path, *args):
    out = tmp_path / "o.cpio"
    subprocess.run(["python3", str(TOOL), *args, str(out)], check=True)
    return read_newc(out.read_bytes())


def test_tpm_diagnostics_only_in_test_builds(tmp_path):
    assert DIAG not in build_args(tmp_path)
    files = build_args(tmp_path, "--test-diagnostics")
    unit = files[DIAG][1].decode()
    assert "Before=systemd-repart.service" in unit and "DefaultDependencies=no" in unit
    assert "StandardOutput=journal+console" in unit and "NYXRA-DIAG" in unit
    assert "modprobe" in unit and "/sys/firmware/acpi/tables" in unit and "/dev/tpm" in unit


def test_tpm_diagnostics_are_enabled_in_the_initrd(tmp_path):
    mode, target = build_args(tmp_path, "--test-diagnostics")[DIAG_WANT]
    assert mode & 0o170000 == 0o120000 and target == b"../nyxra-tpm-diag.service"


def test_finalize_adds_diagnostics_for_the_test_profile():
    script = (REPO / "mkosi.finalize").read_text()
    assert "PROFILES" in script and "--test-diagnostics" in script


def test_diag_unit_escapes_dollars_and_is_valid_shell(tmp_path):
    unit = build_args(tmp_path, "--test-diagnostics")[DIAG][1].decode()
    line = next(l for l in unit.splitlines() if l.startswith("ExecStart="))
    cmd = line[len("ExecStart=/bin/sh -c '"):-1]
    import re
    assert not re.search(r"(?<!\$)\$(?!\$)", cmd), "unescaped $ would be expanded by systemd"
    shell = cmd.replace("$$", "$").replace('\\"', '"')
    assert subprocess.run(["sh", "-n", "-c", shell]).returncode == 0
