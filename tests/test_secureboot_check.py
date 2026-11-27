"""Unit tests for the Secure Boot warning script, using a fake efivar (no VM)."""
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "mkosi.extra/usr/libexec/nyxra/secureboot-check"
MSG = "NYXRA WARNING: Secure Boot is disabled"


def run_with_var(tmp_path, value):
    src = SCRIPT.read_text()
    var = tmp_path / "SecureBoot"
    if value is not None:
        var.write_bytes(b"\x06\x00\x00\x00" + bytes([value]))
    src = src.replace("/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c", str(var))
    src = src.replace("/run/motd.d", str(tmp_path / "motd.d"))
    script = tmp_path / "check"
    script.write_text(src)
    script.chmod(0o755)
    return subprocess.run([str(script)], capture_output=True, text=True)


def test_warns_when_disabled(tmp_path):
    r = run_with_var(tmp_path, 0)
    assert r.returncode == 0 and MSG in r.stdout
    assert MSG in (tmp_path / "motd.d/50-nyxra-secureboot").read_text()


def test_warns_when_variable_missing(tmp_path):
    r = run_with_var(tmp_path, None)
    assert MSG in r.stdout


def test_silent_when_enabled(tmp_path):
    r = run_with_var(tmp_path, 1)
    assert r.returncode == 0 and r.stdout == ""
    assert not (tmp_path / "motd.d/50-nyxra-secureboot").exists()
