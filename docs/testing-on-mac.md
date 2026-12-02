# Try Nyxra OS on a Mac

Two ways to run Nyxra on an Apple-chip Mac:

- **ARM64 image, full speed:** in **VMware Fusion** with Secure Boot and TPM, see
  [`testing-on-fusion.md`](testing-on-fusion.md), or with the script below
  (`nyxra-test-arm64.raw` from the **nyxra-TEST-ONLY-image-arm64** download). The script uses
  Apple's hypervisor; Secure Boot depends on Homebrew's firmware, and Fusion is the sure way.
- **x86-64 image, emulated:** works, but slow. The first boot takes a few minutes.

> **Test image only.** It uses throwaway development keys and logs in as root automatically.
> Use it to try Nyxra, never for real data.

## 1. Download the image

1. Open the repo's **Actions** tab and click the newest green **build** run.
2. Scroll to **Artifacts** and download **nyxra-TEST-ONLY-image** (kept for 7 days).
3. Unzip it: you get `nyxra-test.raw`.

## 2. Run it (Terminal)

```sh
brew install qemu swtpm                                   # once
cd ~/Documents/nyxra-os && git pull                       # get tools/run-mac.sh
tools/run-mac.sh ~/Downloads/nyxra-test-arm64.raw            # ARM64, fast
tools/run-mac.sh ~/Downloads/nyxra-test.raw                  # x86-64, slow
```

- **First boot:** Nyxra enrolls its Secure Boot keys and reboots once by itself, then creates
  the encrypted disk. Wait for `root@nyxra:~#`.
- **Quit:** press `Ctrl-a`, then `x`.
- **Run again:** the same command continues the same VM, and your files are kept.
- **Start fresh:** add `--reset`.

## 3. Things to try

```sh
bootctl status | grep -i "secure boot"     # Secure Boot: enabled (user)
cat /sys/kernel/security/lockdown          # [integrity]
veritysetup status usr | grep status       # status: verified  (tamper-checked /usr)
touch /usr/test                            # Read-only file system
lsblk -f                                   # crypto_LUKS = the encrypted root
systemd-cryptenroll --tpm2-device=list     # the virtual TPM chip
```

v0.1 is a text console only. The desktop arrives with the Home edition (v0.4).
