"""The Fusion guide keeps the steps that matter for Secure Boot (no VM)."""
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def read(rel):
    return (REPO / rel).read_text()


def test_fusion_guide_warns_before_first_start():
    g = read("docs/testing-on-fusion.md").lower()
    assert "do not start" in g and g.index("do not start") < g.index("start the vm")


def test_fusion_guide_has_vmx_lines():
    g = read("docs/testing-on-fusion.md")
    assert 'uefi.secureBoot.kekDefault.file0 = "nyxra-secureboot.der"' in g
    assert 'uefi.secureBoot.dbDefault.file0 = "nyxra-secureboot.der"' in g


def test_fusion_guide_names_the_artifact_files():
    g = read("docs/testing-on-fusion.md")
    for f in ("nyxra-TEST-ONLY-image-arm64", "nyxra-test-arm64.vmdk", "nyxra-secureboot.der", "Trusted Platform Module"):
        assert f in g, f


def test_readme_links_fusion_guide():
    assert "docs/testing-on-fusion.md" in read("README.md")
