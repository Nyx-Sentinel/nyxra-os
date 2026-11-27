"""Task 2: signed UKI, Secure Boot enforced, kernel lockdown and module signing."""
from imgtools import replace_uki_with_unsigned
from vm import boot, reached_shell

SB_WARNING = "NYXRA WARNING: Secure Boot is disabled — this system's boot chain is not verified."


def test_secure_boot_enabled(vm):
    _, out = vm.run("bootctl status 2>/dev/null | grep -i 'secure boot'")
    assert "enabled" in out.lower() and "disabled" not in out.lower()


def test_lockdown_integrity(vm):
    _, out = vm.run("cat /sys/kernel/security/lockdown")
    assert "[integrity]" in out


def test_module_signatures_enforced(vm):
    _, out = vm.run("cat /sys/module/module/parameters/sig_enforce")
    assert out.strip() == "Y"


def test_no_warning_when_secure_boot_on(vm):
    _, out = vm.run("journalctl -b -u nyxra-secureboot-check --no-pager -o cat")
    assert "NYXRA WARNING" not in out


def test_unsigned_uki_refused(test_image, tmp_path):
    bad = replace_uki_with_unsigned(test_image, tmp_path / "bad.raw")
    with boot(bad) as v:
        assert not reached_shell(v, timeout=240)


def test_secure_boot_off_warns(test_image):
    with boot(test_image, secure_boot=False) as v:
        _, out = v.run("journalctl -b -u nyxra-secureboot-check --no-pager -o cat")
        assert SB_WARNING in out
        _, motd = v.run("cat /run/motd.d/50-nyxra-secureboot")
        assert SB_WARNING in motd
