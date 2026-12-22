# Phase 1: feasibility of encrypting on the first boot

Tested with the official `fedora-45-minimal-202611011600.zip` (kernel
7.2.12-402.asahi.fc45.aarch64+16k, systemd 262.1, dracut 111, cryptsetup
2.8.8) in an emulated aarch64 guest: QEMU 10.2 `virt` machine, `neoverse-n1`,
TCG, AAVMF firmware, virtio disk with 4096-byte sectors, serial console. The
guest boots through shim and GRUB exactly as shipped; m1n1 and U-Boot are not
part of it.

## What the patched image does

See the README for the changes to the image. On the first boot:

1. `first-boot-encrypt.service` runs in the initrd, ordered before
   `cryptsetup-pre.target`, `initrd-root-device.target` and `sysroot.mount`.
   The root file system is still visible under its UUID at that point, so the
   ordering is what keeps systemd from mounting the plain partition.
2. The script finds the partition through the UUIDs on the kernel command
   line (`rd.luks.uuid=`, `root=UUID=`), checks that 32 MiB are free behind
   the file system and asks twice through `systemd-ask-password`, which
   reaches Plymouth. Plymouth owns the console in the initrd; reading the
   console directly gets no input.
3. `cryptsetup reencrypt --encrypt --type luks2 --reduce-device-size 32M
   --uuid <chosen>` encrypts in place. The script then opens the device as
   `luks-<uuid>`. `systemd-cryptsetup@luks-<uuid>.service`, generated from
   `rd.luks.uuid=`, finds it open and the boot goes on.
4. In the real root `systemd-growfs` grows btrfs to the size of the LUKS
   device (`x-systemd.growfs` in the stock fstab).

The early cpio stays in the initramfs of the shipped kernel. On later boots
the script sees a finished LUKS header and exits. A kernel update builds a
new initramfs without it.

## Results

Each test passed, and its counter-test, with one thing flipped, failed with
the message shown.

| Test | Proves | Counter-test | Counter result |
| --- | --- | --- | --- |
| `stock` | unmodified image boots, root is plain btrfs on the partition | assertions of an encrypted system on the same boot | `FAIL: root is not btrfs on the LUKS device` |
| `encrypt` | first boot asks twice, encrypts, opens, reaches the running system; btrfs fills the LUKS device; no job timed out; offline: LUKS2, chosen UUID, no pending reencryption, passphrase opens the header, no btrfs magic and no SELinux label strings left in the partition | assertion of a plain system on the encrypted one | `FAIL: root is not a plain file system on the partition` |
| `second-boot` | next boot asks for the passphrase and boots with it | `wrong-passphrase` | see next row |
| `wrong-passphrase` | a wrong passphrase is refused and the prompt comes back | the correct passphrase | `FAIL: no second prompt: the passphrase was accepted` |
| `mismatch` | two different passphrases: message, power off, root partition bit-identical to the image (SHA-256 of the whole partition) | two equal passphrases | `FAIL: the encryption started` |
| `power-loss` | QEMU killed 3 s after the start of the encryption (no LUKS header yet: the next boot asks for a new passphrase as before) and again at 52 % (the header shows a pending reencryption; the next boot asks once, finishes, boots); `btrfs scrub` finds no error; offline checks as in `encrypt` | image without the resume branch, second cut only | `FAIL: the encryption is unfinished` |
| `script-failure` | the script is killed before the prompt: the unit's `FailureAction=poweroff-force` powers off, root partition bit-identical | none | |
| `slow-typing` | first boot with 231 s on the guest clock at the two prompts and one second per key, later unlock with the prompt open for 289 s: console and journal show no timed out job | image without the device timeout drop-in | `FAIL: a job timed out: 'Timed out waiting for device'` |
| `kernel-update` | `dnf upgrade kernel*` from 7.2.12-402 to 7.3.9-400; the new boot entry carries `rd.luks.uuid=`, the new kernel asks for the passphrase and runs on the LUKS root | `rd.luks.uuid=` and crypttab removed before the update | `FAIL: the new kernel does not ask for the passphrase` (dracut: `Could not boot`) |

The plain text needles of the offline check are real: in the stock root
partition `grep -c` counts 4 lines with the btrfs magic and 86891 lines with
`system_u:object_r`, in the encrypted one none.

### Notes on single results

- **Timeouts.** systemd waits 90 s for the LUKS device named by
  `rd.luks.uuid=`. On the first boot that device appears only after the
  typing and the encryption. The early cpio therefore carries a drop-in for
  exactly that device unit with `JobTimeoutSec=infinity` and
  `JobRunningTimeoutSec=infinity`, and the script calls
  `systemd-ask-password --timeout=0` (its default is also 90 s).
  Without the drop-in the boot still reaches the running system, because the
  script opens the device itself, but the journal shows the device job timed
  out and `systemd-cryptsetup@luks-<uuid>.service` and `cryptsetup.target`
  failed as dependencies. systemd prints no status lines while a prompt
  waits, so the console alone hides this; the test reads the journal. A
  normal boot needs no fix: the device is there at once and the prompt of
  systemd-cryptsetup has no timeout.
- **Power loss.** cryptsetup keeps the reencryption state in the LUKS2
  header, so an interrupted run can be continued. The script runs
  `cryptsetup repair` and `cryptsetup reencrypt --resume-only` before the
  device is opened. Without that branch systemd-cryptsetup opens the
  half-encrypted device anyway and the system runs, with the rest of the
  partition still in plain text; that is what the counter-test catches.
  Killing QEMU keeps every write the guest had already submitted. That is
  weaker than a real power cut, where the drive may lose writes it had
  acknowledged.
- **Kernel update.** The initramfs that dracut builds for the new kernel
  contains `etc/crypttab` and `systemd-cryptsetup` and neither the first boot
  script nor the `cryptsetup` command. `grub2-mkconfig`, run by the update,
  rewrites the options of all boot entries from `/etc/kernel/cmdline` and
  `/etc/default/grub`; that is why the patch has to change those two files
  and not only the boot entry. The counter-test removes them together with
  crypttab; which of the three alone would be enough was not separated.
- **Power cut windows.** Tested: before the header exists, at 26 %, 45 % to
  52 %, and two cuts in one run. The initial preparation is unprotected:
  cryptsetup keeps a temporary header in initrd RAM, moves the first 16 MiB
  of the partition to its end, then writes the 16 MiB header at the start in
  one operation. A cut during that fraction of a second can leave neither
  the old file system nor resumable LUKS. Reinstall that fresh system.
- **Wrong passphrase on a normal boot.** That is stock systemd-cryptsetup
  behaviour: it asks again. Only the first boot has the "abort and power off"
  rule.
- **Mismatch.** After the power off the disk is unchanged, so switching the
  machine on again simply starts the first boot again. No reinstallation is
  needed after a typo.
- **Noise.** `dracut-initqueue: Failed to start systemd-cryptsetup@luks\\x2d...
  Unit ... not found` appears once on boots with a LUKS device. dracut's udev
  rule escapes the unit name twice; the correctly named unit from
  systemd-cryptsetup-generator does the work. `dracut-crypt-generator failed
  with exit status 2` appears on the stock image as well.

## "Failed to preset all unit ...: Read-only file system"

The lines come from PID 1 of the real root, once, on the first boot only, in
the stock image and in the patched one:

```
systemd[1]: Detected first boot.
systemd[1]: Applying preset policy.
systemd[1]: Failed to preset all unit /etc/systemd/system/default.target: Read-only file system
systemd[1]: Failed to preset all unit /etc/systemd/system/multi-user.target.wants/initial-setup.service: Read-only file system
...
systemd[1]: Starting systemd-remount-fs.service - Remount Root and Kernel File Systems...
```

- The image ships `/etc/machine-id` with the content `uninitialized`. systemd
  takes that as a first boot and calls `manager_preset_all()` during startup
  (`src/core/manager.c`, v262.1, line 2086, called from line 2193). Fedora
  builds systemd so that this is a full preset: units are enabled and
  disabled according to the preset files.
- At that moment `/` is still mounted read-only, as the initrd mounted it.
  `systemd-remount-fs.service` makes it writable a moment later (the time
  stamps above are 14.293 s and 14.317 s). Every symlink the preset wants to
  create or remove in `/etc/systemd/system` fails with `EROFS`. The message
  is printed by `install_changes_dump()` (`src/shared/install.c` line 508)
  and the manager goes on.
- Nothing is retried. `systemd-machine-id-commit.service` writes the machine
  ID later in the same boot, so the next boot is no first boot and the lines
  never come back (0 occurrences on the second boot).

Is the set of enabled units right anyway? It stays exactly as the image
builder left it, and that is the intended state. `systemctl list-unit-files`
in the guest shows state and preset for the units named in the messages:

| Unit | State in the image | Preset |
| --- | --- | --- |
| `initial-setup.service` | enabled | disabled |
| `asahi-extras-firstboot.service` | enabled | disabled |
| `asahi-setup-swap-firstboot.service` | enabled | disabled |
| `systemd-resolved-monitor.socket`, `systemd-resolved-varlink.socket` | enabled | disabled |
| `default.target` | `multi-user.target` (symlink in `/etc`) | vendor default `graphical.target` |
| `lvm-devices-import.path`, `lvm-devices-import.service` | disabled | enabled |
| `remote-integritysetup.target` | disabled | enabled |
| `systemd-report-sign-tpm2.socket`, `systemd-sysupdate-notify-*.socket`, `systemd-tpm2-clear.service` | disabled | enabled |

So the failure is harmless, and more than that: had the preset succeeded, it
would have switched off `initial-setup` and both Asahi first boot services
and removed the `multi-user.target` default. Consequence for this project:
the root must stay read-only until systemd has started (no `rw` on the kernel
command line), or the image's unit selection is lost on the first boot. `systemctl --failed` was empty in the boot where this was checked.

## Emulation notes

- AAVMF hangs with `-cpu max`; `neoverse-n1` works.
- Under multi-threaded TCG on a busy host the guest clock runs ahead of the
  guest's work. udev coldplug in the real root then takes longer than 90 s of
  guest time and the device jobs for `/boot`, `/boot/efi`, `/home` and zram
  time out, on the stock image too; the boot ends in emergency mode. The
  tests therefore run with `-icount shift=0`: the guest clock advances with
  the executed instructions. Those boots are slow in host time but have
  honest timeouts. The encryption of the 4.5 GiB test partition takes about
  10 minutes of host time and about 50 s on the guest clock.
- A test that waits for a console line needs one that exists. "Switching
  root" is never printed on this image; the tests use the prompts, the
  script's own lines and SSH.
- SSH access for the tests comes from a systemd credential passed through
  SMBIOS (`ssh.authorized_keys.root`); the image is not changed for it.

## Open after phase 1

These are historical questions from phase 1. The installer, built-in keyboard,
encryption speed and subsequent graphical boot were later exercised on the
MacBook Air M2; see [phase 2](phase-2.md) for results and remaining gaps.
The image now fixes the text console keymap at build time. Its text console
and XKB layouts still differ for the acute-accent key and AltGr+E, as documented
in the [install guide](install-guide.md#before).

At that stage, only the real machine could show:

- the installer run on macOS with a repackaged zip, and the m1n1, U-Boot,
  GRUB chain with the larger initramfs;
- the internal keyboard at the prompt (the drivers `apple-dockchannel` and
  `dockchannel-hid` are in the stock initramfs, typing is untested), and the
  prompt on the built-in display: the image boots without `rhgb`, so Plymouth
  shows it in text mode between kernel messages;
- speed and behaviour on Apple NVMe: time for a full partition, the memory
  and time cost of argon2id calibrated on the M2 (the emulated guest
  calibrates to tiny values), a real power cut;
- the keymap: the early experiments used the stock initramfs's `KEYMAP=us`.
  The current image pins `de-latin1-nodeadkeys` through `vconsole.keymap=`
  from the first prompt. Serial input cannot test that layout. The later
  screen tests and Mac observations are in phase 2; avoid the two differing
  text and XKB keys identified in the guide;
- two installations of the same image on one machine share file system UUIDs.
  The current check catches matching LUKS UUIDs from the same build and visible
  plain-text duplicates, but can miss older encrypted builds. Remove the old
  installation before installing another build;
- the encryption time against dracut's initqueue: with a missing root device
  dracut gives up after about 200 s ("Could not boot"). Its loop counts
  rounds, not seconds, so emulation says little: the encryption took about
  50 s on the instruction-counted clock, and 421 s in a run with the host's
  clock, both without dracut giving up. A waiting passphrase prompt (289 s)
  did not trigger it either;
- the installer option that makes the root partition exactly as small as the
  image: the script then refuses, because no 32 MiB are left for the header.
