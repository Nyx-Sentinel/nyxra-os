"""ARM64 support: build parameter, test console, harness and image tools (no VM)."""
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def read(rel: str) -> str:
    return (REPO / rel).read_text()


def conf_lines(rel: str) -> list[str]:
    return [l.strip() for l in read(rel).splitlines()]


def make_n(*args: str) -> str:
    return subprocess.run(["make", "-n", "-C", str(REPO), *args], capture_output=True, text=True, check=True).stdout


def test_no_architecture_pinned_in_main_conf():
    assert not any(l.startswith("Architecture=") for l in conf_lines("mkosi.conf"))


def test_kernel_package_per_arch():
    x86, arm = read("mkosi.conf.d/10-x86-64.conf"), read("mkosi.conf.d/10-arm64.conf")
    assert "linux-image-amd64" in x86 and "Architecture=x86-64" in x86
    assert "linux-image-arm64" in arm and "Architecture=arm64" in arm
    assert "linux-image-amd64" not in read("mkosi.conf")


def test_make_passes_arch_and_suffix():
    out = make_n("build-test", "ARCH=arm64")
    assert "--architecture=arm64" in out and "--output=nyxra-test-arm64" in out
    assert "--output=nyxra-test " in make_n("build-test") + " "


def test_power_commands_available():
    assert "systemd-sysv" in read("mkosi.conf")
