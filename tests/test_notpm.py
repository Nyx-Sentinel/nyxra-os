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
    assert "*\" notpm \"*)" in fin and "no-tpm-root.sh" in fin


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


def _run_finalize(tmp_path: Path, profiles: str) -> tuple[int, str]:
    """Run mkosi.finalize on a fake tree with PROFILES exactly as mkosi v26 sets it (space-joined)."""
    import os
    root = tmp_path / "root"
    (root / "etc").mkdir(parents=True)
    (root / "usr/lib/repart.d").mkdir(parents=True)
    (root / "usr/lib/repart.d/50-root.conf").write_text(ROOT_CONF)
    (tmp_path / "art").mkdir()
    env = dict(os.environ, BUILDROOT=str(root), SRCDIR=str(REPO), ARTIFACTDIR=str(tmp_path / "art"),
               PROFILES=profiles)
    rc = subprocess.run(["sh", str(REPO / "mkosi.finalize")], env=env).returncode
    return rc, (root / "usr/lib/repart.d/50-root.conf").read_text()


def test_mkosi_profiles_are_space_joined():
    """Guard the assumption below: mkosi passes PROFILES as 'a b', not 'a,b'."""
    import glob
    src = glob.glob("/root/.local/share/pipx/venvs/mkosi/lib/python3*/site-packages/mkosi/__init__.py")
    if not src:
        pytest.skip("mkosi source not installed here")
    assert 'env["PROFILES"] = " ".join(' in Path(src[0]).read_text()


def test_finalize_test_notpm_turns_encryption_off(tmp_path):
    rc, conf = _run_finalize(tmp_path, "test notpm")
    assert rc == 0 and re.search(r"^Encrypt=off$", conf, re.M)


def test_finalize_test_alone_keeps_tpm(tmp_path):
    rc, conf = _run_finalize(tmp_path, "test")
    assert rc == 0 and re.search(r"^Encrypt=tpm2$", conf, re.M)


def test_finalize_notpm_without_test_refused(tmp_path):
    rc, conf = _run_finalize(tmp_path, "notpm")
    assert rc != 0 and re.search(r"^Encrypt=tpm2$", conf, re.M)


def test_finalize_test_notpm_still_gets_diagnostics(tmp_path):
    rc, _ = _run_finalize(tmp_path, "test notpm")
    data = (tmp_path / "art/io.mkosi.initrd/50-nyxra.cpio").read_bytes()
    assert rc == 0 and b"nyxra-tpm-diag.service" in data


def test_notpm_does_not_wait_for_a_tpm():
    """arm64 sets systemd.tpm2_wait=1; with no TPM that wait times out (~90 s) and the boot ends in
    emergency mode right after first-boot partitioning. The notpm profile must switch it off, and
    its setting must come last on the command line (systemd uses the last value)."""
    import shutil
    conf = (REPO / "mkosi.profiles/notpm/mkosi.conf").read_text()
    assert re.search(r"^KernelCommandLine=.*\bsystemd\.tpm2_wait=0\b", conf, re.M)
    mkosi = shutil.which("mkosi") or str(Path.home() / ".local/bin/mkosi")
    if not Path(mkosi).exists():
        pytest.skip("mkosi not installed here")
    out = subprocess.run([mkosi, "--profile", "test,notpm", "--architecture=arm64", "summary"],
                         cwd=REPO, capture_output=True, text=True).stdout
    waits = re.findall(r"systemd\.tpm2_wait=(\d)", out)
    assert waits and waits[-1] == "0", waits


DROPIN = b"systemd-repart.service.d/10-nyxra-tpm.conf"


def test_finalize_test_notpm_leaves_out_the_tpm_wait_dropin(tmp_path):
    """CI run #33: with only systemd.tpm2_wait=0 on the command line the initrd still waited 90 s
    for /dev/tpmrm0, because our repart drop-in has Wants=tpm2.target (which Wants=dev-tpmrm0.device)."""
    rc, _ = _run_finalize(tmp_path, "test notpm")
    data = (tmp_path / "art/io.mkosi.initrd/50-nyxra.cpio").read_bytes()
    assert rc == 0 and DROPIN not in data


def test_finalize_test_keeps_the_tpm_wait_dropin(tmp_path):
    rc, _ = _run_finalize(tmp_path, "test")
    data = (tmp_path / "art/io.mkosi.initrd/50-nyxra.cpio").read_bytes()
    assert rc == 0 and DROPIN in data
