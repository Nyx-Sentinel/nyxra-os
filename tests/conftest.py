import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vm import boot  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def test_image_path() -> Path:
    """mkosi.output/nyxra-test.raw (x86-64) or nyxra-test-arm64.raw, by NYXRA_ARCH."""
    suffix = "-arm64" if os.environ.get("NYXRA_ARCH", "x86-64") == "arm64" else ""
    return REPO / "mkosi.output" / f"nyxra-test{suffix}.raw"


def resolve_test_image() -> Path:
    """NYXRA_TEST_IMAGE if set and non-empty (CI sets it to '' on x86-64), else test_image_path()."""
    override = os.environ.get("NYXRA_TEST_IMAGE", "")
    return Path(override) if override else test_image_path()


@pytest.fixture(scope="session")
def test_image() -> Path:
    image = resolve_test_image()
    if not image.exists():
        subprocess.run(["make", "-C", str(REPO), "build-test", f"ARCH={os.environ.get('NYXRA_ARCH', 'x86-64')}"], check=True)
    return image


@pytest.fixture(scope="module")
def vm(test_image):
    """One booted test VM shared by a module's read-only checks."""
    with boot(test_image) as v:
        yield v


@pytest.fixture
def fresh_vm(test_image):
    """A dedicated VM for tests that change state (reboots, writes)."""
    with boot(test_image) as v:
        yield v


VM_FIXTURES = {"vm", "fresh_vm", "test_image"}


def pytest_collection_modifyitems(items):
    for item in items:
        if VM_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.vm)
