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
