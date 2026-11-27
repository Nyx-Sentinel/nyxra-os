import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vm import boot  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TEST_IMAGE = REPO / "mkosi.output" / "nyxra-test.raw"


@pytest.fixture(scope="session")
def test_image() -> Path:
    image = Path(os.environ.get("NYXRA_TEST_IMAGE", TEST_IMAGE))
    if not image.exists():
        subprocess.run(["make", "-C", str(REPO), "build-test"], check=True)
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
