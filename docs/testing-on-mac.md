# Try Nyxra OS on a Mac

The x86 test image runs on Apple-chip Macs by **emulating** an Intel PC. It works, but it's
slow: the first boot takes a few minutes. An ARM64 build for full speed in VMware Fusion is
on the roadmap.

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
tools/run-mac.sh ~/Downloads/nyxra-test.raw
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
