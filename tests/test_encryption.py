"""Task 4: first boot creates a LUKS2 root bound to the TPM2 via a signed PCR 11 policy."""
import pytest
import json
import re

from vm import boot, reached_shell

ROOT_DEV = "$(cryptsetup status $(findmnt -no SOURCE /) | awk '/device:/{print $2}')"


@pytest.mark.tpm
@pytest.mark.core
def test_root_is_luks2_with_tpm2_token(vm):
    _, dump = vm.run(f"cryptsetup luksDump {ROOT_DEV}")
    version = next(l.split(":", 1)[1].strip() for l in dump.splitlines() if l.startswith("Version:"))
    assert version == "2"
    assert "systemd-tpm2" in dump


@pytest.mark.tpm
@pytest.mark.core
def test_tpm2_policy_is_signed_pcr11(vm):
    _, dump = vm.run(f"cryptsetup luksDump --dump-json-metadata {ROOT_DEV}")
    tok = next(t for t in json.loads(dump)["tokens"].values() if t["type"] == "systemd-tpm2")
    assert tok.get("tpm2_pubkey") and 11 in tok.get("tpm2_pubkey_pcrs", [])


@pytest.mark.core
def test_root_not_volatile(vm):
    _, out = vm.run("findmnt -no FSTYPE /")
    assert out.strip() == "ext4"


@pytest.mark.core
def test_root_persists_across_reboot(fresh_vm):
    fresh_vm.run("echo kept > /var/nyxra-persist && sync")
    fresh_vm.reboot()
    _, out = fresh_vm.run("cat /var/nyxra-persist")
    assert out.strip() == "kept"


def test_no_tpm_refuses_unencrypted_root(test_image):
    with boot(test_image, tpm=False) as v:
        assert not reached_shell(v)
        log = v.console_log
        # repart must have failed and the boot must be stuck without a root — not merely slow.
        assert re.search(r"failed.*repartition", log, re.I), "systemd-repart did not fail visibly"
        assert re.search(r"timed out waiting for device|emergency mode|root account is locked", log, re.I)
