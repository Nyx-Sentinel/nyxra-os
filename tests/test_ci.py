"""The GitHub Actions workflow: x86-64 + arm64 matrix and the Fusion artifacts (read as text, no VM)."""
import re
from pathlib import Path

WF = (Path(__file__).resolve().parent.parent / ".github/workflows/build.yml").read_text()


def test_matrix_has_arm_runner():
    assert "ubuntu-24.04-arm" in WF and "NYXRA_ARCH: ${{ matrix.arch }}" in WF


def test_arm_job_runs_core_only_with_enough_time():
    assert "core or not vm" in WF
    assert int(re.search(r"timeout-minutes: (\d+)", WF).group(1)) >= 180


def test_arm_artifact_contents():
    for f in ("nyxra-TEST-ONLY-image-arm64", "nyxra-test-arm64.vmdk", "nyxra-secureboot.der", "retention-days: 7"):
        assert f in WF, f


def test_vmdk_is_grown_before_conversion():
    assert WF.index("qemu-img resize") < WF.index("qemu-img convert") and "+8G" in WF


def test_der_exported_in_same_job_as_image():
    job = WF[WF.index("  test:"):WF.index("  release-image:")]
    assert "openssl x509" in job and "-outform DER" in job and "keys/db.crt" in job


def test_x86_artifact_name_unchanged():
    assert "name: nyxra-TEST-ONLY-image\n" in WF
