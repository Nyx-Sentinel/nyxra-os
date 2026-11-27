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
