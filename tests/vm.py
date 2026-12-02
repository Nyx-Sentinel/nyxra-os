"""Boot Nyxra images in QEMU (OVMF Secure Boot firmware + swtpm) and drive them over the serial console."""
from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Iterator

import pexpect

# (code with Secure Boot, code without, empty variable store = Setup Mode) per architecture.
FIRMWARE = {
    "x86-64": ("/usr/share/OVMF", "OVMF_CODE_4M.secboot.fd", "OVMF_CODE_4M.fd", "OVMF_VARS_4M.fd"),
    "arm64": ("/usr/share/AAVMF", "AAVMF_CODE.secboot.fd", "AAVMF_CODE.no-secboot.fd", "AAVMF_VARS.fd"),
}


def default_arch() -> str:
    return os.environ.get("NYXRA_ARCH", "x86-64")


def firmware(arch: str, secure_boot: bool) -> tuple[Path, Path]:
    """(read-only code image, variable-store template) for the architecture."""
    directory, secboot, plain, vars_ = FIRMWARE[arch]
    d = Path(os.environ.get("NYXRA_FW_DIR", directory))
    return d / (secboot if secure_boot else plain), d / vars_

KVM_TIMEOUT = 300
TCG_TIMEOUT = 1500
LOGIN_PROMPT = r"root@[^\r\n]*[#$] "
PROMPT = "__NYXRA__# "
# Written split in the setup line so its echo can never match PROMPT.
PROMPT_SETUP = "__NYX''RA__# "
EXTRA_DISK_BYTES = 8 * 2**30  # free space for the first-boot encrypted root


def marker_pattern(marker: str) -> str:
    """Completion marker + exit code; serial consoles end lines with any number of \\r before \\n."""
    return rf"{marker}(\d+)\r*\n"


class BootTimeout(AssertionError):
    pass


def kvm_usable() -> bool:
    return os.access("/dev/kvm", os.R_OK | os.W_OK)


def qemu_args(image: Path, vars_fd: Path, *, secure_boot: bool, tpm_sock: Path | None,
              arch: str = "x86-64") -> tuple[list[str], int]:
    kvm = kvm_usable()
    code, _ = firmware(arch, secure_boot)
    if arch == "arm64":
        # No SMM on ARM: AAVMF's Secure Boot doesn't need it, and cfi.pflash01 secure=on doesn't apply.
        args = [
            "qemu-system-aarch64",
            "-machine", f"virt,accel={'kvm' if kvm else 'tcg'}",
            # pauth-impdef: QEMU's fast pointer-authentication algorithm (QARMA5 is much slower under TCG).
            "-cpu", "host" if kvm else "max,pauth-impdef=on",
        ]
        tpm_device = "tpm-tis-device"
    else:
        args = [
            "qemu-system-x86_64",
            "-machine", f"q35,smm=on,accel={'kvm' if kvm else 'tcg'}",
            "-cpu", "host" if kvm else "max",
            "-global", "driver=cfi.pflash01,property=secure,value=on",
        ]
        tpm_device = "tpm-tis"
    args += [
        "-m", "2048", "-smp", "2",
        "-nographic", "-nodefaults",
        "-serial", "stdio",
        "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={code}",
        "-drive", f"if=pflash,format=raw,unit=1,file={vars_fd}",
        "-drive", f"if=virtio,format=raw,file={image}",
        "-device", "virtio-rng-pci",
    ]
    if tpm_sock is not None:
        args += [
            "-chardev", f"socket,id=chrtpm,path={tpm_sock}",
            "-tpmdev", "emulator,id=tpm0,chardev=chrtpm",
            "-device", f"{tpm_device},tpmdev=tpm0",
        ]
    return args, KVM_TIMEOUT if kvm else TCG_TIMEOUT


class VM:
    def __init__(self, child: pexpect.spawn, image: Path, timeout: int):
        self.child = child
        self.image = image
        self.timeout = timeout
        self._shell_ready = False
        # Set when a boot never reached the login: later commands must not run in the emergency shell.
        self.boot_failed = False

    @property
    def console_log(self) -> str:
        return self.child.logfile_read.getvalue() if self.child.logfile_read else ""

    def wait_for(self, pattern: str, timeout: int | None = None) -> None:
        try:
            self.child.expect(pattern, timeout=timeout or self.timeout)
        except (pexpect.TIMEOUT, pexpect.EOF) as e:
            if not self._shell_ready:
                self.boot_failed = True
                collect_emergency_journal(self)
            raise BootTimeout(f"did not see {pattern!r}; last console output:\n{self.console_log[-4096:]}") from e

    def _enter_shell(self, timeout: int | None = None) -> None:
        # Wait for the login, but stop at once if the boot ends in emergency mode instead of
        # sitting out the whole timeout (25 minutes under emulation).
        try:
            which = self.child.expect([LOGIN_PROMPT, EMERGENCY_PROMPT], timeout=timeout or self.timeout)
        except (pexpect.TIMEOUT, pexpect.EOF) as e:
            self.boot_failed = True
            collect_emergency_journal(self)
            raise BootTimeout(f"did not see {LOGIN_PROMPT!r}; last console output:\n{self.console_log[-4096:]}") from e
        if which == 1:
            self.boot_failed = True
            collect_emergency_journal(self)
            raise BootTimeout(f"boot ended in emergency mode; last console output:\n{self.console_log[-6144:]}")
        self.child.sendline(f"stty -echo cols 500; export PS1='{PROMPT_SETUP}'; export SYSTEMD_PAGER= SYSTEMD_COLORS=0 TERM=dumb")
        self.wait_for(PROMPT, 60)
        self._shell_ready = True
        # Quiet the shared serial console and let boot settle before tests read output.
        settle = max(self.timeout // 2, 5)  # bounded: some hosts never report a finished boot
        self.run(f"dmesg -n 1 2>/dev/null; timeout {settle} systemctl is-system-running --wait >/dev/null 2>&1", check=False)

    def run(self, cmd: str, check: bool = True) -> tuple[int, str]:
        if self.boot_failed:
            raise BootTimeout(f"earlier boot failed; not running {cmd!r} in the emergency shell")
        if not self._shell_ready:
            self._enter_shell()
        marker = f"__RC_{uuid.uuid4().hex[:8]}__"
        self.child.sendline(f"{cmd} 2>&1; echo {marker}$?")
        self.wait_for(marker_pattern(marker), self.timeout)
        code = int(self.child.match.group(1))
        out = self.child.before.replace("\r", "")
        self.wait_for(PROMPT, 60)
        if check and code != 0:
            raise AssertionError(f"command failed ({code}): {cmd}\n{out}")
        return code, out

    def reboot(self) -> None:
        if not self._shell_ready:
            self._enter_shell()
        self._shell_ready = False
        self.child.sendline("systemctl reboot")
        self._enter_shell()


class _Log:
    """Collects console output (pexpect logfile_read) while keeping it inspectable."""

    def __init__(self, path: Path):
        self.parts: list[str] = []
        self.fh = path.open("w")

    def write(self, s: str) -> None:
        self.parts.append(s)
        self.fh.write(s)

    def flush(self) -> None:
        self.fh.flush()

    def getvalue(self) -> str:
        return "".join(self.parts)


def must_not_boot_timeout(vm: VM) -> int:
    """How long a "must not boot" test waits: at least as long as a good boot may take on this host."""
    return vm.timeout


def prepare_disk(image: Path, dest: Path) -> Path:
    """Sparse copy of the image, grown so first boot has room to create the root partition."""
    subprocess.run(["cp", "--sparse=always", str(image), str(dest)], check=True)
    with dest.open("r+b") as f:
        f.truncate(image.stat().st_size + EXTRA_DISK_BYTES)
    return dest


EMERGENCY_PROMPT = r"Press Enter (to continue|for system maintenance)|Give root password for maintenance"
RESCUE_PROMPT = r"[#$] $"


def collect_emergency_journal(vm: VM) -> None:
    """If the boot ended in emergency mode (test images allow a root shell there), dump the journal
    into the console log so failures explain themselves."""
    if not re.search(EMERGENCY_PROMPT, vm.console_log):
        return
    try:
        vm.child.sendline("")
        vm.child.expect(RESCUE_PROMPT, timeout=30)
        vm.child.sendline("journalctl -b --no-pager -o short-monotonic -p info | tail -n 300; echo __JOURNAL_''END__")
        vm.child.expect("__JOURNAL_END__\r?\n", timeout=60)
        # What the kernel saw of the TPM, and whether loading the driver by hand makes it appear.
        vm.child.sendline(
            "echo __DIAG_TPM__; systemctl --failed --no-pager --no-legend 2>&1; "
            "systemctl list-jobs --no-pager --no-legend 2>&1; cat /proc/cmdline; ls -l /dev/tpm* /sys/class/tpm 2>&1; "
            "ls /sys/firmware/acpi/tables 2>&1 | tr '\\n' ' '; echo; "
            "lsmod 2>&1 | grep -i tpm; dmesg 2>&1 | grep -iE 'tpm|tcg|MSFT0101' | tail -n 40; "
            "modprobe -v tpm_tis 2>&1; sleep 3; ls -l /dev/tpm* 2>&1; dmesg 2>&1 | grep -i tpm | tail -n 5; "
            "echo __DIAG_''END__")  # quotes split the marker so the echoed command can't match it
        vm.child.expect("__DIAG_END__\r?\n", timeout=90)
    except (pexpect.TIMEOUT, pexpect.EOF):
        pass


def reached_shell(vm: VM, timeout: int | None = None) -> bool:
    try:
        vm._enter_shell(timeout or must_not_boot_timeout(vm))
        return True
    except BootTimeout:
        collect_emergency_journal(vm)
        return False


@contextlib.contextmanager
def boot(image: Path, *, secure_boot: bool = True, tpm: bool = True, timeout: int | None = None,
         arch: str | None = None,
         log_dir: Path | None = None) -> Iterator[VM]:
    tmp = Path(tempfile.mkdtemp(prefix="nyxra-vm-"))
    swtpm = None
    child = None
    log = None
    try:
        disk = prepare_disk(image, tmp / "disk.raw")
        vars_fd = tmp / "vars.fd"
        arch = arch or default_arch()
        # AAVMF pflash must be exactly the template's size (64 MiB); copying keeps it.
        shutil.copyfile(firmware(arch, secure_boot)[1], vars_fd)
        tpm_sock = None
        if tpm:
            (tmp / "tpm").mkdir()
            tpm_sock = tmp / "swtpm.sock"
            swtpm = subprocess.Popen(["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={tmp / 'tpm'}",
                                      "--ctrl", f"type=unixio,path={tpm_sock}"])
            for _ in range(50):
                if tpm_sock.exists():
                    break
                time.sleep(0.1)
        args, default_timeout = qemu_args(disk, vars_fd, secure_boot=secure_boot, tpm_sock=tpm_sock, arch=arch)
        log_dir = log_dir or (Path(os.environ["NYXRA_LOG_DIR"]) if os.environ.get("NYXRA_LOG_DIR") else tmp)
        log = _Log(log_dir / f"console-{tmp.name}.log")
        child = pexpect.spawn(args[0], args[1:], encoding="utf-8", codec_errors="replace", maxread=65536)
        child.logfile_read = log
        child.delayafter = 0
        yield VM(child, disk, timeout or default_timeout)
    finally:
        if child is not None:
            child.terminate(force=True)
        if log is not None:
            log.fh.close()
        if swtpm is not None:
            swtpm.terminate()
            swtpm.wait(timeout=10)
        if os.environ.get("NYXRA_KEEP_VM") is None:
            shutil.rmtree(tmp, ignore_errors=True)
