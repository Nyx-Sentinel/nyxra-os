"""CI-only `notpm` profile (no VM).

Debian's arm64 kernel has no tpm_tis driver, and QEMU's arm64 `virt` machine only offers a
TIS TPM, so an emulated arm64 guest can never see a TPM. The arm64 CI leg therefore boots a
variant whose root is not TPM-encrypted and skips the `tpm` tests; TPM on arm64 is covered by
the Fusion test image, which is built from the normal test profile.
"""
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "tools/no-tpm-root.sh"
WF = (REPO / ".github/workflows/build.yml").read_text()
ROOT_CONF = (REPO / "mkosi.extra/usr/lib/repart.d/50-root.conf").read_text()


def _tree(tmp_path: Path, conf: str | None = ROOT_CONF) -> Path:
    d = tmp_path / "usr/lib/repart.d"
    d.mkdir(parents=True)
    if conf is not None:
        (d / "50-root.conf").write_text(conf)
    return tmp_path


def test_tool_turns_root_encryption_off(tmp_path):
    root = _tree(tmp_path)
    subprocess.run([str(TOOL), str(root)], check=True)
    out = (root / "usr/lib/repart.d/50-root.conf").read_text()
    assert re.search(r"^Encrypt=off$", out, re.M)
    assert not re.search(r"^Encrypt=tpm2$", out, re.M)
    assert re.search(r"^Type=root$", out, re.M) and re.search(r"^Format=ext4$", out, re.M)


def test_tool_fails_loudly_when_nothing_to_change(tmp_path):
    root = _tree(tmp_path, conf="[Partition]\nType=root\n")
    assert subprocess.run([str(TOOL), str(root)]).returncode != 0


def test_tool_fails_when_root_definition_missing(tmp_path):
    root = _tree(tmp_path, conf=None)
    assert subprocess.run([str(TOOL), str(root)]).returncode != 0


def test_finalize_runs_tool_only_for_notpm_profile():
    fin = (REPO / "mkosi.finalize").read_text()
    assert "*,notpm,*)" in fin and "no-tpm-root.sh" in fin


def test_notpm_profile_requires_test_profile():
    """A notpm image must never be a release image: the profile only builds on top of `test`."""
    assert (REPO / "mkosi.profiles/notpm/mkosi.conf").exists()
    fin = (REPO / "mkosi.finalize").read_text()
    assert "notpm profile requires the test profile" in fin


def test_release_build_never_uses_notpm():
    mk = (REPO / "Makefile").read_text()
    build = mk[mk.index("\nbuild:"):mk.index("\nbuild-test:")]
    assert "notpm" not in build
    assert "notpm" not in WF[WF.index("  release-image:"):]


def test_makefile_has_notpm_target():
    mk = (REPO / "Makefile").read_text()
    assert "build-test-notpm:" in mk and "--profile test,notpm" in mk and "nyxra-test-notpm$(SUFFIX)" in mk


def test_tpm_marker_registered_and_used():
    assert re.search(r"^\s+tpm:", (REPO / "pytest.ini").read_text(), re.M)
    enc = (REPO / "tests/test_encryption.py").read_text()
    for name in ("test_root_is_luks2_with_tpm2_token", "test_tpm2_policy_is_signed_pcr11"):
        assert re.search(rf"@pytest\.mark\.tpm\n(@pytest\.mark\.\w+\n)*def {name}", enc), name


def test_arm_ci_boots_notpm_image_and_skips_tpm_tests():
    assert "make build-test-notpm ARCH=${{ matrix.arch }}" in WF
    assert "NYXRA_TEST_IMAGE" in WF and "nyxra-test-notpm-arm64.raw" in WF
    assert "(core or not vm) and not tpm" in WF


def test_fusion_bundle_is_from_tpm_image():
    """The Fusion bundle is prepared from the TPM test image, before the notpm build."""
    assert WF.index("Prepare Fusion bundle") < WF.index("make build-test-notpm")
    bundle = WF[WF.index("Prepare Fusion bundle"):WF.index("Upload test image for Fusion")]
    assert "notpm" not in bundle


def test_x86_runs_full_suite_on_tpm_image():
    assert re.search(r"arch: x86-64\n\s+runner: ubuntu-24.04\n\s+suite: \"\"", WF)


def test_empty_image_override_falls_back(monkeypatch):
    """CI passes NYXRA_TEST_IMAGE='' on x86-64; that must mean the default image, not '.'."""
    import conftest
    monkeypatch.setenv("NYXRA_ARCH", "x86-64")
    monkeypatch.setenv("NYXRA_TEST_IMAGE", "")
    assert conftest.resolve_test_image() == conftest.test_image_path()
    monkeypatch.setenv("NYXRA_TEST_IMAGE", "mkosi.output/nyxra-test-notpm-arm64.raw")
    assert conftest.resolve_test_image() == Path("mkosi.output/nyxra-test-notpm-arm64.raw")


def test_x86_image_uploaded_only_after_boot_tests():
    assert WF.index("python3 -m pytest tests/ -v ${{ matrix.suite }}") < WF.index("name: nyxra-TEST-ONLY-image\n")
