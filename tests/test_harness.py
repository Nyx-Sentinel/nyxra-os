"""Unit tests for the VM harness against a local interactive bash (no VM)."""
import os
import subprocess
from pathlib import Path

import pexpect

import vm as vm_mod


def local_shell_vm():
    env = dict(os.environ, PS1="root@test:~# ", TERM="dumb")
    child = pexpect.spawn("sh", ["-i"], env=env, encoding="utf-8", timeout=20)
    return vm_mod.VM(child, Path("/dev/null"), timeout=20)


def test_first_run_output_is_exact():
    v = local_shell_vm()
    code, out = v.run("echo kept")
    assert (code, out.strip()) == (0, "kept")


def test_run_reports_exit_code():
    v = local_shell_vm()
    code, _ = v.run("false", check=False)
    assert code == 1


def test_prepare_disk_adds_free_space(tmp_path):
    img = tmp_path / "img.raw"
    subprocess.run(["truncate", "-s", "10M", str(img)], check=True)
    out = vm_mod.prepare_disk(img, tmp_path / "disk.raw")
    assert out.stat().st_size == 10 * 2**20 + vm_mod.EXTRA_DISK_BYTES
    assert vm_mod.EXTRA_DISK_BYTES >= 4 * 2**30


def test_negative_timeout_scales_with_vm_timeout():
    v = vm_mod.VM(None, Path("/dev/null"), timeout=1500)
    assert vm_mod.must_not_boot_timeout(v) >= 1500


def test_settle_step_cannot_hang(tmp_path):
    """On hosts whose boot never 'finishes' (e.g. CI runners), the settle step must not block run()."""
    fake = tmp_path / "systemctl"
    fake.write_text("#!/bin/sh\nsleep 1000\n")
    fake.chmod(0o755)
    env = dict(os.environ, PS1="root@test:~# ", TERM="dumb", PATH=f"{tmp_path}:{os.environ['PATH']}")
    child = pexpect.spawn("sh", ["-i"], env=env, encoding="utf-8", timeout=20)
    v = vm_mod.VM(child, Path("/dev/null"), timeout=20)
    code, out = v.run("echo kept")
    assert (code, out.strip()) == (0, "kept")


def test_emergency_journal_collected_on_failed_boot(tmp_path):
    """When a boot ends in emergency mode, the harness grabs the journal into the console log."""
    script = tmp_path / "fake-emergency"
    script.write_text(
        "#!/bin/sh\n"
        "echo 'You are in emergency mode.'\n"
        "echo 'Press Enter to continue.'\n"
        "read _\n"
        "exec env PS1='sh-5.2# ' sh -i\n"
    )
    script.chmod(0o755)
    fake_journal = tmp_path / "journalctl"
    fake_journal.write_text("#!/bin/sh\necho 'sysroot-usr.mount: Mount point does not exist'\n")
    fake_journal.chmod(0o755)
    env = dict(os.environ, TERM="dumb", PATH=f"{tmp_path}:{os.environ['PATH']}")
    log = vm_mod._Log(tmp_path / "console.log")
    child = pexpect.spawn(str(script), env=env, encoding="utf-8", timeout=20)
    child.logfile_read = log
    v = vm_mod.VM(child, Path("/dev/null"), timeout=20)
    assert not vm_mod.reached_shell(v, timeout=3)
    assert "Mount point does not exist" in v.console_log


def test_emergency_journal_with_sulogin_force_wording(tmp_path):
    """With SYSTEMD_SULOGIN_FORCE=1 sulogin says 'Press Enter for system maintenance'."""
    script = tmp_path / "fake-emergency"
    script.write_text(
        "#!/bin/sh\n"
        "echo 'You are in emergency mode.'\n"
        "echo 'Press Enter for system maintenance'\n"
        "echo '(or press Control-D to continue): '\n"
        "read _\n"
        "exec env PS1='sh-5.2# ' sh -i\n"
    )
    script.chmod(0o755)
    fake_journal = tmp_path / "journalctl"
    fake_journal.write_text("#!/bin/sh\necho 'device-mapper: verity: data block 0 is corrupted'\n")
    fake_journal.chmod(0o755)
    env = dict(os.environ, TERM="dumb", PATH=f"{tmp_path}:{os.environ['PATH']}")
    child = pexpect.spawn(str(script), env=env, encoding="utf-8", timeout=20)
    child.logfile_read = vm_mod._Log(tmp_path / "console.log")
    v = vm_mod.VM(child, Path("/dev/null"), timeout=20)
    assert not vm_mod.reached_shell(v, timeout=3)
    assert "is corrupted" in v.console_log


def test_marker_matches_serial_line_endings():
    """QEMU serial + pty turns '\\n' into '\\r\\r\\n'; the completion marker must still match."""
    import re as _re
    pat = vm_mod.marker_pattern("__RC_abcd1234__")
    for ending in ("\n", "\r\n", "\r\r\n"):
        m = _re.search(pat, f"output\r\r\n__RC_abcd1234__7{ending}__NYXRA__# ")
        assert m and m.group(1) == "7", repr(ending)


def test_tests_after_a_failed_boot_fail_instead_of_running_in_the_emergency_shell(tmp_path):
    """A VM whose boot ended in emergency mode must not let later tests run in that shell."""
    script = tmp_path / "fake-emergency"
    script.write_text(
        "#!/bin/sh\n"
        "echo 'Press Enter for system maintenance'\n"
        "read _\n"
        "exec env PS1='root@nyxra:~# ' sh -i\n"
    )
    script.chmod(0o755)
    env = dict(os.environ, TERM="dumb", PATH=f"{tmp_path}:{os.environ['PATH']}")
    child = pexpect.spawn(str(script), env=env, encoding="utf-8", timeout=20)
    child.logfile_read = vm_mod._Log(tmp_path / "console.log")
    v = vm_mod.VM(child, Path("/dev/null"), timeout=3)
    import pytest as _pytest
    with _pytest.raises(vm_mod.BootTimeout):
        v.run("true")                     # first test: boot never reached a login
    with _pytest.raises(vm_mod.BootTimeout, match="earlier boot failed"):
        v.run("cat /sys/kernel/security/lockdown")   # later test: must not run in the emergency shell


def test_failed_boot_report_includes_tpm_diagnostics(tmp_path):
    """When a boot fails, the report also shows what the kernel saw of the TPM."""
    script = tmp_path / "fake-emergency"
    script.write_text(
        "#!/bin/sh\n"
        "echo 'Press Enter for system maintenance'\n"
        "read _\n"
        "exec env PS1='sh-5.2# ' sh -i\n"
    )
    script.chmod(0o755)
    for name, out in {"journalctl": "repart failed", "dmesg": "tpm_tis MSFT0101:00: 2.0 TPM",
                      "lsmod": "tpm_tis 16384 0", "modprobe": ""}.items():
        f = tmp_path / name
        f.write_text(f"#!/bin/sh\necho '{out}'\n")
        f.chmod(0o755)
    env = dict(os.environ, TERM="dumb", PATH=f"{tmp_path}:{os.environ['PATH']}")
    child = pexpect.spawn(str(script), env=env, encoding="utf-8", timeout=20)
    child.logfile_read = vm_mod._Log(tmp_path / "console.log")
    v = vm_mod.VM(child, Path("/dev/null"), timeout=3)
    assert not vm_mod.reached_shell(v, timeout=3)
    log = v.console_log
    assert "__DIAG_TPM__" in log and "tpm_tis MSFT0101:00: 2.0 TPM" in log and "tpm_tis 16384 0" in log


def _slow_emergency_vm(tmp_path, timeout):
    """Emergency shell that echoes input (like the real one) and a journalctl that takes a while."""
    script = tmp_path / "fake-emergency"
    script.write_text(
        "#!/bin/sh\n"
        "echo 'You are in emergency mode.'\n"
        "echo 'Press Enter for system maintenance'\n"
        "read _\n"
        "exec env PS1='root@nyxra:~# ' sh -i\n"
    )
    script.chmod(0o755)
    (tmp_path / "journalctl").write_text("#!/bin/sh\nsleep 2\necho 'repart: /dev/tpmrm0 missing'\n")
    (tmp_path / "dmesg").write_text("#!/bin/sh\nsleep 1\necho 'tpm_tis: probe failed'\n")
    for n in ("journalctl", "dmesg"):
        (tmp_path / n).chmod(0o755)
    env = dict(os.environ, TERM="dumb", PATH=f"{tmp_path}:{os.environ['PATH']}")
    child = pexpect.spawn(str(script), env=env, encoding="utf-8", timeout=30)
    child.logfile_read = vm_mod._Log(tmp_path / "console.log")
    return vm_mod.VM(child, Path("/dev/null"), timeout=timeout)


def test_typed_commands_never_contain_the_marker_they_wait_for(tmp_path):
    """The emergency console echoes typed input; a marker in the echo ends the wait too early."""
    import re as _re

    class Recorder:
        def __init__(self):
            self.sent, self.waited = [], []
        def sendline(self, s=""):
            self.sent.append(s)
        def expect(self, pattern, timeout=None):
            self.waited.append(pattern)
            return 0

    rec = Recorder()
    v = vm_mod.VM(rec, Path("/dev/null"), timeout=5)
    v.child.logfile_read = None
    v.child.logfile_read = vm_mod._Log(tmp_path / "c.log")
    v.child.logfile_read.write("Press Enter for system maintenance")
    vm_mod.collect_emergency_journal(v)
    typed = " ".join(rec.sent)
    end_markers = [p for p in rec.waited if "END" in p]
    assert end_markers, rec.waited
    for p in end_markers:
        assert not _re.search(p, typed + "\n"), f"{p!r} matches the echoed command"


def test_emergency_mode_fails_fast_instead_of_waiting_the_full_timeout(tmp_path):
    import time
    v = _slow_emergency_vm(tmp_path, timeout=120)
    start = time.monotonic()
    assert not vm_mod.reached_shell(v)          # default: the VM's full (long) timeout
    assert time.monotonic() - start < 60


def test_failed_boot_report_lists_failed_units(tmp_path):
    """A failed boot names the units that failed or are still waiting, even when the journal tail
    doesn't show why emergency mode was entered."""
    script = tmp_path / "fake-emergency"
    script.write_text(
        "#!/bin/sh\n"
        "echo 'Press Enter for system maintenance'\n"
        "read _\n"
        "exec env PS1='sh-5.2# ' sh -i\n"
    )
    script.chmod(0o755)
    stubs = {"journalctl": "", "dmesg": "", "lsmod": "", "modprobe": "",
             "systemctl": "dev-tpmrm0.device loaded failed failed /dev/tpmrm0"}
    for name, out in stubs.items():
        f = tmp_path / name
        f.write_text(f"#!/bin/sh\necho '{out}'\n")
        f.chmod(0o755)
    env = dict(os.environ, TERM="dumb", PATH=f"{tmp_path}:{os.environ['PATH']}")
    child = pexpect.spawn(str(script), env=env, encoding="utf-8", timeout=20)
    child.logfile_read = vm_mod._Log(tmp_path / "console.log")
    v = vm_mod.VM(child, Path("/dev/null"), timeout=3)
    assert not vm_mod.reached_shell(v, timeout=3)
    assert "dev-tpmrm0.device loaded failed failed" in v.console_log
