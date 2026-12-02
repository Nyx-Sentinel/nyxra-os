# Run Nyxra OS ARM64 in VMware Fusion

On Apple-chip Macs, VMware Fusion runs ARM64 systems at full speed, with Secure Boot and a
virtual TPM. This guide sets up a Fusion VM that trusts Nyxra's signing key, so Nyxra boots
with Secure Boot **on**, just as the automated tests check.

This is also the only place the ARM64 TPM-encrypted disk gets tested: the automated ARM64 tests
run in an emulator whose TPM Debian's ARM64 kernel can't use, so they boot a CI-only copy with an
unencrypted disk. If the `lsblk -f` check below shows no `crypto_LUKS`, please send the output.

> **Test image only.** It uses throwaway development keys from that build and logs in as root
> automatically. Use it to try Nyxra, never for real data.

## 1. Download

1. Open the repo's **Actions** tab and click the newest green **build** run.
2. Under **Artifacts**, download **nyxra-TEST-ONLY-image-arm64** (kept for 7 days) and unzip it.
   You get:
   - `nyxra-test-arm64.vmdk`: the disk for Fusion
   - `nyxra-secureboot.der`: the certificate of the key that signed *this* build
   - `nyxra-test-arm64.raw`: the same image for `tools/run-mac.sh`

Always use the `.vmdk` and `.der` from the **same** download: each build has its own test key.

## 2. Create the VM

1. In Fusion: **File → New → Create a custom virtual machine → Continue**.
2. Operating system: **Linux → Debian 13.x 64-bit Arm**.
3. Choose **Use an existing virtual disk** and select `nyxra-test-arm64.vmdk`. When asked, pick
   **Make a separate copy of the virtual disk**.
4. Click **Customize Settings** (not *Finish*), name the VM `Nyxra`, and save.
5. **Processors & Memory:** at least 2 cores and 4096 MB.
6. **Encryption:** turn it on and choose **Only the files needed to support a TPM**. Set a password.
7. **Add Device… → Trusted Platform Module → Add**.
8. **Hard Disk (NVMe)** → **Advanced options** → **Bus type: NVMe**. Nyxra's startup system has
   drivers for NVMe and SATA, not for Fusion's SCSI controllers.
9. **Advanced** (under *Other*): check **Enable UEFI Secure Boot**.
10. Close the settings window.

**Do not start the VM yet.** If it starts before the key is imported, its Secure Boot store is
created without Nyxra's key and you'll have to recreate the VM.

## 3. Import Nyxra's key

1. In the **Virtual Machine Library**, right-click **Nyxra → Show in Finder**.
2. Right-click `Nyxra.vmwarevm` **→ Show Package Contents**, and copy `nyxra-secureboot.der` into it.
3. Back in the library, hold **Option**, right-click **Nyxra → Open Config File in Editor**, and
   add these two lines at the end:

   ```
   uefi.secureBoot.kekDefault.file0 = "nyxra-secureboot.der"
   uefi.secureBoot.dbDefault.file0 = "nyxra-secureboot.der"
   ```

4. Save and close the editor.

## 4. Start the VM

Start the VM. The first boot creates the encrypted disk, bound to the virtual TPM, which takes
a moment. The screen then shows `root@nyxra:~#`.

Try:

```sh
bootctl status | grep -i "secure boot"     # Secure Boot: enabled
cat /sys/kernel/security/lockdown          # [integrity]
veritysetup status usr | grep status       # status: verified
touch /usr/test                            # Read-only file system
lsblk -f                                   # crypto_LUKS = the encrypted root
poweroff                                   # shuts the VM down
```

## Troubleshooting

- **The first boot shows a black screen for a minute or more:** Fusion checks the signed boot
  files first. Give it up to 3 minutes.
- **`bootctl status` says Secure Boot is disabled** (or `journalctl -u nyxra-secureboot-check`
  shows "NYXRA WARNING"): the key wasn't imported before the first start, or the `.der` came
  from a different download. Delete the VM and repeat sections 2–3.
- **The VM shows a firmware error and won't boot:** check the two `.vmx` lines and that the
  `.der` file sits inside the `.vmwarevm` package.
- **It boots to an emergency shell:** the TPM device is missing (step 2.7) or the disk isn't on NVMe (step 2.8). Nyxra refuses to
  create an unencrypted disk without one.
