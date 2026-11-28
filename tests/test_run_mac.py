"""tools/run-mac.sh: start a test image on a Mac (Homebrew QEMU + swtpm). Checked via its dry-run mode."""
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "tools/run-mac.sh"


def dry_run(tmp_path, *args):
    share = tmp_path / "share"
    share.mkdir(exist_ok=True)
    for f in ("edk2-x86_64-secure-code.fd", "edk2-i386-vars.fd"):
        (share / f).write_bytes(b"\0" * 16)
    img = tmp_path / "nyxra-test.raw"
    img.write_bytes(b"\0" * 1024)
    env = dict(os.environ, NYXRA_DRY_RUN="1", NYXRA_QEMU_SHARE=str(share), NYXRA_VM_DIR=str(tmp_path / "vm"))
    return subprocess.run([str(SCRIPT), str(img), *args], capture_output=True, text=True, env=env), tmp_path


def test_boots_with_secure_boot_firmware_and_tpm(tmp_path):
    r, _ = dry_run(tmp_path)
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "qemu-system-x86_64" in out and "smm=on" in out
    assert "edk2-x86_64-secure-code.fd" in out and "readonly=on" in out
    assert "tpm-tis" in out and "swtpm socket --tpm2" in out


def test_works_on_a_copy_not_the_download(tmp_path):
    r, tmp = dry_run(tmp_path)
    assert f"file={tmp / 'vm' / 'disk.raw'}" in r.stdout
    assert f"file={tmp / 'nyxra-test.raw'}" not in r.stdout


def test_requires_an_image_argument():
    r = subprocess.run([str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode != 0 and "usage" in r.stderr.lower()


def test_ci_uploads_test_image_clearly_labelled():
    wf = (REPO / ".github/workflows/build.yml").read_text()
    assert "name: nyxra-TEST-ONLY-image" in wf
    assert "mkosi.output/nyxra-test.raw" in wf
    assert "retention-days: 7" in wf


ARM_FW = ("edk2-aarch64-code.fd", "edk2-arm-vars.fd")


def dry_run_named(tmp_path, name, env=None, vm_dir="vm"):
    share = tmp_path / "share"
    share.mkdir(exist_ok=True)
    for f in ("edk2-x86_64-secure-code.fd", "edk2-i386-vars.fd", *ARM_FW):
        (share / f).write_bytes(b"\0" * 16)
    img = tmp_path / name
    img.write_bytes(b"\0" * 1024)
    e = dict(os.environ, NYXRA_DRY_RUN="1", NYXRA_QEMU_SHARE=str(share), HOME=str(tmp_path))
    e.pop("NYXRA_ARCH", None)
    if vm_dir:
        e["NYXRA_VM_DIR"] = str(tmp_path / vm_dir)
    e.update(env or {})
    return subprocess.run([str(SCRIPT), str(img)], capture_output=True, text=True, env=e)


def test_arm_image_uses_native_virtualization(tmp_path):
    r = dry_run_named(tmp_path, "nyxra-test-arm64.raw")
    assert r.returncode == 0, r.stderr
    for s in ("qemu-system-aarch64", "-accel hvf", "-cpu host", "edk2-aarch64-code.fd", "tpm-tis-device"):
        assert s in r.stdout, s
    assert "smm=on" not in r.stdout


def test_arch_mismatch_is_refused(tmp_path):
    r = dry_run_named(tmp_path, "nyxra-test-arm64.raw", env={"NYXRA_ARCH": "x86-64"})
    assert r.returncode != 0 and "arm64" in r.stderr


def test_vm_dirs_are_per_arch(tmp_path):
    arm = dry_run_named(tmp_path, "nyxra-test-arm64.raw", vm_dir=None).stdout
    x86 = dry_run_named(tmp_path, "nyxra-test.raw", vm_dir=None).stdout
    assert ".nyxra-vm-arm64/" in arm and ".nyxra-vm-x86-64/" in x86
