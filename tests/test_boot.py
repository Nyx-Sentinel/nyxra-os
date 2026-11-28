"""Task 1: the image boots, is branded from mkosi.env, and builds refuse to run without keys."""
import pytest
import subprocess
from pathlib import Path

import vm as vm_mod

REPO = Path(__file__).resolve().parent.parent


def read_env(path: Path) -> dict[str, str]:
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k] = v.strip('"')
    return env


@pytest.mark.core
def test_boots_to_shell(vm):
    _, out = vm.run("systemctl is-system-running --wait", check=False)
    assert out.strip().splitlines()[-1] in ("running", "degraded")


@pytest.mark.core
def test_os_release_branding(vm):
    _, out = vm.run(". /usr/lib/os-release; echo $ID:$NAME:$VERSION_ID")
    assert out.strip() == "nyxra:Nyxra OS:0.1"


def test_imageid_matches_branding():
    env = read_env(REPO / "mkosi.env")
    assert f"ImageId={env['NYXRA_ID']}" in (REPO / "mkosi.conf").read_text()


def test_build_requires_keys(tmp_path):
    r = subprocess.run([str(REPO / "tools/check-keys.sh"), str(tmp_path)],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "make keys" in r.stderr


def test_check_keys_passes_when_present(tmp_path):
    for name in ("db.key", "db.crt", "verity.key", "verity.crt", "pcr.key", "pcr.crt"):
        (tmp_path / name).write_text("x")
    r = subprocess.run([str(REPO / "tools/check-keys.sh"), str(tmp_path)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_harness_tcg_fallback(monkeypatch):
    monkeypatch.setattr(vm_mod, "kvm_usable", lambda: False)
    args, timeout = vm_mod.qemu_args(Path("x.raw"), Path("vars.fd"), secure_boot=True, tpm_sock=None)
    assert "tcg" in " ".join(args) and timeout == 1500


def test_harness_kvm_when_available(monkeypatch):
    monkeypatch.setattr(vm_mod, "kvm_usable", lambda: True)
    args, timeout = vm_mod.qemu_args(Path("x.raw"), Path("vars.fd"), secure_boot=True, tpm_sock=None)
    assert "kvm" in " ".join(args) and timeout == 300


def test_check_keys_requires_pcr_certificate(tmp_path):
    for name in ("db.key", "db.crt", "verity.key", "verity.crt", "pcr.key"):
        (tmp_path / name).write_text("x")
    r = subprocess.run([str(REPO / "tools/check-keys.sh"), str(tmp_path)], capture_output=True, text=True)
    assert r.returncode != 0 and "pcr.crt" in r.stderr


def test_each_signing_key_has_certificate():
    """mkosi refuses SignExpectedPcr/SecureBoot/Verity keys without a matching certificate."""
    conf = (REPO / "mkosi.conf").read_text()
    settings = dict(l.split("=", 1) for l in conf.splitlines() if "=" in l and not l.startswith("#"))
    for prefix in ("SecureBoot", "Verity", "SignExpectedPcr"):
        assert f"{prefix}Key" in settings, prefix
        assert f"{prefix}Certificate" in settings, f"{prefix}Key= has no {prefix}Certificate="


def test_uki_is_built_locally_and_signed_with_our_key():
    """mkosi: 'yes'/'signed' means a prebuilt distro-signed UKI (Debian ships none);
    'unsigned' builds the UKI locally, then SecureBoot= signs it with keys/db.key."""
    conf = (REPO / "mkosi.conf").read_text()
    assert "UnifiedKernelImages=unsigned" in conf
    assert "SecureBoot=yes" in conf


def _cmdline(path: Path) -> list[str]:
    """Kernel command-line words from a config file (for the test profile: plus its per-arch drop-ins)."""
    paths = [path]
    if path.parent.name == "test":
        paths += sorted((REPO / "mkosi.conf.d").glob("20-test-console-*.conf"))
    words = []
    for line in (l for p in paths for l in p.read_text().splitlines()):
        if line.startswith("KernelCommandLine="):
            words += line.split("=", 1)[1].split()
    return words


def test_root_is_mounted_writable():
    """The first-boot root holds /etc, /var, /home; /usr stays read-only via verity."""
    words = _cmdline(REPO / "mkosi.conf")
    assert "rw" in words and "ro" not in words and "mount.usrflags=ro" in words


def test_emergency_shell_only_unlocked_in_test_images():
    assert "systemd.setenv=SYSTEMD_SULOGIN_FORCE=1" in _cmdline(REPO / "mkosi.profiles/test/mkosi.conf")
    assert not any("SULOGIN" in w for w in _cmdline(REPO / "mkosi.conf"))


def test_hostname_from_branding():
    env = read_env(REPO / "mkosi.env")
    assert f"Hostname={env['NYXRA_ID']}" in (REPO / "mkosi.conf").read_text()


def test_test_profile_autologins_on_serial_console():
    """mkosi's Autologin= covers hvc0/tty1/console but not ttyS0, which the harness uses."""
    dropin = REPO / "mkosi.profiles/test/extra/usr/lib/systemd/system/serial-getty@ttyS0.service.d/autologin.conf"
    text = dropin.read_text()
    assert "--autologin root" in text and "ExecStart=\n" in text
    assert "ExtraTrees=extra" in (REPO / "mkosi.profiles/test/mkosi.conf").read_text()


def test_test_profile_shows_kernel_errors():
    """Kernel errors (KERN_ERR=3), e.g. dm-verity corruption, must reach the console: loglevel > 3."""
    words = _cmdline(REPO / "mkosi.profiles/test/mkosi.conf")
    level = int(next(w.split("=")[1] for w in words if w.startswith("loglevel=")))
    assert level >= 4


def test_mkosi_env_is_literal_key_value():
    """mkosi's parse_environment() takes mkosi.env lines literally: no quotes, no comments."""
    for line in (REPO / "mkosi.env").read_text().splitlines():
        assert line and not line.startswith("#"), f"comment/blank line in mkosi.env: {line!r}"
        key, sep, value = line.partition("=")
        assert sep and key.isidentifier(), line
        assert not (value[:1] in "\"'" or value[-1:] in "\"'"), f"quoted value would keep its quotes: {line!r}"
