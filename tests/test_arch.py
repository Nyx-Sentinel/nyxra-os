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


def test_test_console_per_arch():
    x86, arm = read("mkosi.conf.d/20-test-console-x86-64.conf"), read("mkosi.conf.d/20-test-console-arm64.conf")
    assert "Profiles=test" in x86 and "Architecture=x86-64" in x86 and "console=ttyS0" in x86
    assert "Profiles=test" in arm and "Architecture=arm64" in arm
    # Fusion has no PL011: tty0 keeps messages on screen; ttyAMA0 last stays /dev/console for the harness.
    assert "console=tty0 console=ttyAMA0" in arm
    assert "console=" not in read("mkosi.profiles/test/mkosi.conf")


def test_autologin_on_arm_serial():
    t = read("mkosi.profiles/test/extra/usr/lib/systemd/system/serial-getty@ttyAMA0.service.d/autologin.conf")
    assert "--autologin root" in t and "ExecStart=\n" in t


import pytest  # noqa: E402

import imgtools  # noqa: E402
import vm  # noqa: E402


def collect(*args: str) -> set[str]:
    out = subprocess.run(["python3", "-m", "pytest", "--collect-only", "-q", *args], cwd=REPO,
                         capture_output=True, text=True).stdout
    return {l.split("::")[-1] for l in out.splitlines() if "::" in l}


def test_arm_qemu_args(monkeypatch):
    monkeypatch.setattr(vm, "kvm_usable", lambda: False)
    args, t = vm.qemu_args(Path("x.raw"), Path("v.fd"), secure_boot=True, tpm_sock=Path("s"), arch="arm64")
    j = " ".join(args)
    assert args[0] == "qemu-system-aarch64" and "virt" in j and "tpm-tis-device" in j
    assert "smm=on" not in j and "cfi.pflash01" not in j and "AAVMF_CODE.secboot.fd" in j and t == 1500


def test_arm_firmware_without_secure_boot():
    code, vars_ = vm.firmware("arm64", secure_boot=False)
    assert code.name == "AAVMF_CODE.no-secboot.fd" and vars_.name == "AAVMF_VARS.fd"


def test_x86_args_unchanged(monkeypatch):
    monkeypatch.setattr(vm, "kvm_usable", lambda: True)
    args, _ = vm.qemu_args(Path("x.raw"), Path("v.fd"), secure_boot=True, tpm_sock=None)
    assert args[0] == "qemu-system-x86_64" and "smm=on" in " ".join(args)


def test_arm_partition_guids():
    assert imgtools.PART_TYPES["usr-arm64"] == "B0E01050-EE5F-4390-949A-9101B17104E9"
    assert imgtools.PART_TYPES["root-arm64"] == "B921B045-1DF0-41C3-AF44-4C6F280D3FAE"
    assert imgtools.PART_TYPES["usr-arm64-verity"] == "6E11A4E7-FBCA-4DED-B9E9-E1A512BB664E"
    assert imgtools.PART_TYPES["usr-arm64-verity-sig"] == "C23CE4FF-44BD-4B00-B2D4-B41B3419E02A"


def test_part_follows_arch(monkeypatch):
    monkeypatch.setenv("NYXRA_ARCH", "arm64")
    assert imgtools.part("usr-verity") == "usr-arm64-verity"
    monkeypatch.delenv("NYXRA_ARCH")
    assert imgtools.part("usr") == "usr-x86-64"


def test_core_marker_selects_the_core_set():
    names = collect("-m", "core")
    assert {"test_boots_to_shell", "test_verity_verified", "test_root_is_luks2_with_tpm2_token"} <= names
    assert "test_tampered_usr_does_not_boot" not in names
    assert "test_root_persists_across_reboot" in names  # second boot: unlock via the signed TPM policy
    assert len(names) == 12, sorted(names)


def test_test_image_follows_arch(monkeypatch):
    import conftest
    monkeypatch.setenv("NYXRA_ARCH", "arm64")
    assert conftest.test_image_path().name == "nyxra-test-arm64.raw"
    monkeypatch.delenv("NYXRA_ARCH")
    assert conftest.test_image_path().name == "nyxra-test.raw"
