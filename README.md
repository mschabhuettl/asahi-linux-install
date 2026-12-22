# asahi-linux-install

Fedora Asahi Remix on an Apple Silicon Mac (built for a MacBook Air M2) with
full disk encryption from the very first boot, my own user and my own package
selection instead of the setup dialog.

The official installer writes an unencrypted system. This project changes the
official Minimal OS package so that its first boot encrypts the root
partition in the initrd, before the root file system is mounted for the
first time. User accounts, SSH host keys and everything else personal come
into existence on the encrypted disk only.

The published first release was installed on my MacBook Air M2 with the
one-line command. First-boot encryption, user creation and a full
`sudo configure-system` through the Plasma login ran there with earlier scripts.
Later changes, including COPR fonts, pins, markers and added checks, have only
the emulated guest and offline results recorded in [phase 2](docs/phase-2.md).
A hardware run of the current scripts is pending.
Guest results and pending runs are in
[docs/phase-1.md](docs/phase-1.md) and [docs/phase-2.md](docs/phase-2.md).
[docs/install-guide.md](docs/install-guide.md) has the steps and Mac readings.
[docs/differences.md](docs/differences.md) says how the result differs from
the official KDE image and from my Arch installation.

This is not an official Fedora or Asahi Linux project. The package it builds
is a modified copy of Fedora Asahi Remix Minimal; the official one is at
<https://fedora-asahi-remix.org/>. This software is not provided or supported
by the Fedora Project. Official Fedora software is available at
<https://fedoraproject.org/>. See [docs/distribution.md](docs/distribution.md)
for the distribution decision and the remaining branding conditions.

## Install (macOS)

The official image, metadata and installer archive have pinned checksums;
see the [distribution notes](docs/distribution.md#trust-anchors).

In Terminal:

```sh
curl --proto '=https' --tlsv1.2 -fsSL https://raw.githubusercontent.com/mschabhuettl/asahi-linux-install/main/installer/install.sh | sh
```

The installation's [trust anchors and unsigned checksums](docs/distribution.md#trust-anchors) are described in the distribution notes.

Install only one copy of this project per Mac. Remove the old installation
before installing another build. The first-boot check detects matching LUKS
UUIDs from the same build and duplicate visible plain-text file system UUIDs.
An older encrypted build can evade that check: its LUKS UUID differs and its
root UUID is hidden while locked. Builds using the same official image still
share the `/boot` UUID and the root file system UUID once unlocked.

For the disk passphrase and user password, avoid the acute-accent key to the
right of `ß` and AltGr+E (`€`): the text console and graphical layouts produce
different characters for those keys.

On each push to `main` (or a manual run), the GitHub workflow builds and tests the
package from the official `fedora-45-minimal-202611011600.zip` and its JSON
at <https://fedora-asahi-remix.org/os/>. Only runs still matching the current `main` head publish the zip,
`installer_data.json` and `SHA256SUMS` as flat assets of the rolling release
`latest`. The bootstrap downloads these files and verifies the SHA-256 of both
the zip and `installer_data.json` before starting the official installer. The
official JSON supplies no checksum for the input zip; `repack/ci-build.sh`
verifies pinned SHA-256 values for both official inputs before unpacking.
The official installer archive is version-pinned and checksum-checked before
extraction by both the bootstrap and build tests. The release checksums cover
this project's output. Other branches keep downloadable build artifacts.

Alternatively, build on Linux as described below, copy the output directory
to the Mac, and run `sh out/install.sh` or `sh installer/install.sh out`.
Local directories retain `installer_data.json` and `os/<package>.zip`.
An explicit HTTPS source (`sh install.sh https://example.org/package`)
must use the flat release layout, including `SHA256SUMS`. HTTP is allowed only
for localhost and 127.0.0.1; redirects require HTTPS.

## The steps

1. GitHub builds the package with `repack/build-package.sh` and publishes it
   in release `latest`; building locally remains an alternative.
2. On the Mac, in macOS: the command above downloads and checks the package,
   fetches the official Asahi installer and runs it with that package.
3. First boot: the initrd asks for the disk passphrase twice and encrypts
   the root partition. The system then asks for the password of the user and
   creates the user.
4. After the login: `sudo configure-system` installs KDE Plasma and the
   packages of my Arch notebook profile, applies its settings and switches
   to the graphical boot screen: the Asahi logo with an entry field for the
   passphrase. `sudo boot-screen text` and `sudo boot-screen graphical`
   switch between that and the text prompt later.

## What the build changes

`repack/patch-image.sh` works on the unpacked package (`esp/`, `boot.img`,
`root.img`) with a LUKS UUID chosen in advance and the values of
`settings.env`:

- `boot.img`: a small uncompressed cpio archive is put in front of the stock
  initramfs. It holds the `cryptsetup` command and three libraries, taken from
  `root.img` itself, the script `initrd/first-boot-encrypt.sh`, its unit and
  a drop-in that takes the start timeout off the LUKS device unit. The boot
  entry gets `rd.luks.uuid=`, `vconsole.keymap=` and the two `hid_apple`
  parameters.
- `root.img`: the same parameters in `/etc/kernel/cmdline` and
  `/etc/default/grub`; a new `/etc/crypttab`; the keymap in
  `/etc/vconsole.conf`; `initial-setup.service` switched off;
  `first-boot-user.service`; the commands `configure-system` and
  `boot-screen` with their files under `/usr/local/share/asahi-linux-install`.

Nothing is rebuilt: no dracut run, no chroot, no emulation. Existing files are
rewritten in place and keep their SELinux labels, new files get the label of
an existing file of the same kind.

## First boot

The script in the initrd asks for a passphrase twice and runs
`cryptsetup reencrypt --encrypt --type luks2 --reduce-device-size 32M` on the
root partition, opens the result and lets the boot continue. `systemd-growfs`
then grows the file system on the LUKS device. On every later boot the script
finds a finished LUKS device and does nothing.

- Different passphrases, an empty passphrase or any other error: message,
  power off. Nothing is written before both passphrases match. If the script
  itself dies, the unit powers the machine off.
- The unit runs before dracut's main loop, which otherwise gives up on the
  missing root device while the encryption is still running.
- The root partition needs 32 MiB behind the file system for the LUKS header,
  so it has to be larger than `root.img`. The script refuses otherwise.
- The first text prompt uses `de-latin1-nodeadkeys` from `settings.env`;
  graphical input is configured with XKB `at(nodeadkeys)`. See the character
  restriction above. The keyboard parameters swap Fn and left Control
  already at this prompt.
- The LUKS header stores the flags for discards and for skipping the dm-crypt
  work queues.
- Passphrase only. `/boot` and the EFI system partition stay unencrypted.

Power loss during ongoing encryption is covered by the power-loss test: the next
boot asks for the passphrase and resumes. The short preparation before that is
unprotected: cryptsetup keeps a temporary LUKS header file in initrd RAM, moves
the partition's first 16 MiB to its end, then writes the 16 MiB header at the
start in one operation. A power cut during that fraction of a second can leave
neither the old file system nor resumable LUKS. Only the freshly installed
system is there, so reinstall in that case. Keep the charger connected.

`first-boot-user.service` then asks for the password of the user twice on the
console, creates the user (ID 1000, primary group `users`, member of `wheel`
and the other groups of `settings.env`, as on my Arch machines), writes
`/var/lib/asahi-linux-install/user-created` and disables itself. With that marker,
starting the unit or script again exits successfully without changing the account.
Logins are
held back until then. Different or empty passwords: message, power off, no
user, and the next boot asks again.

## configure-system

Asks for a root password and git identity if needed, then runs unattended:
enables the two own font COPRs, checks package availability, upgrades the system,
installs and verifies the packages of `configure/packages.txt`, verifies MesloLGS NF,
swaps to the KDE release identity,
enables the services and applies my Arch settings, including host name,
time zone, keyboard layout, the public firewall zone without mDNS, `noatime`,
the kernel parameters
`ipv6.disable=1 vt.global_cursor_default=0`, the host entry in `/etc/hosts`,
DNS through NetworkManager with systemd-resolved disabled, the ssh-agent
socket, zsh with Oh My Zsh and its plugins, and the files under
`configure/home`. Powerlevel10k is cloned but not selected: a new `.zshrc` uses
the Oh My Zsh template's theme, and an existing theme selection is preserved.
No Powerlevel10k configuration file is shipped. It ends with the graphical boot
screen, stops at the first error and can be run again. Missing Microsoft font
files stop it like any missing package. An interrupted switch away from
systemd-resolved (resolved inactive, `resolv.conf` missing or still pointing at
resolved) stops the next run with the command that finishes it. The LUKS header backup in `/root/luks-backups/` is written to a temporary
file, checked against the device UUID and renamed into place, keeping mode 0400.
Existing backups are also checked before they are retained.
[docs/packages.md](docs/packages.md) maps every package of the Arch profile to
its Fedora counterpart. Every Arch package Fedora has is installed, except
for platform differences and the gaming set. The two own font packages come
from my COPRs. Everything left out is listed with the reason.
Installing the Microsoft font package accepts Microsoft's licence terms;
use requires a valid Windows licence and permitted use, with no redistribution.

`asahi-nvram` gets installed. `configure/boot-preference.sh` writes the one
NVRAM variable `BootPreference` with it, so that the Mac does not switch on
when the lid opens or power is connected. It reads first and writes where the
variable already is; otherwise it writes only what `NVRAM_BOOT_PREFERENCE` in
`settings.env` names, and nothing while that is empty. `tests/nvram.sh` checks
these rules against a stand-in for `asahi-nvram`.

## Build

The pinned inputs are described in the
[distribution notes](docs/distribution.md#trust-anchors).
The `&&` chain stops before the build if a download or checksum fails.

Needed: Bash, `unzip`, `zip`, `cpio`, `uuidgen` (`uuid-runtime` on Ubuntu),
Python 3, standard GNU file utilities, and sudo for loop mounts (ext4 and
btrfs). No ARM binaries are executed during the build, so an ARM host is
not required.

```sh
curl --proto '=https' --proto-redir '=https' -fLO https://fedora-asahi-remix.org/os/fedora-45-minimal-202611011600.zip &&
curl --proto '=https' --proto-redir '=https' -fLO https://fedora-asahi-remix.org/os/fedora-45-minimal-202611011600.json &&
printf '%s  %s\n' 61998fc2b9fc6356c70ccdead12c671a48e1bd91a9ef706d1ae54c5ec76d8670 fedora-45-minimal-202611011600.zip | sha256sum --check &&
printf '%s  %s\n' 18e6bd2698b932c7d40ea4caa61694a62cd1e56925cb45481c0f409dfcc5ff57 fedora-45-minimal-202611011600.json | sha256sum --check &&
repack/build-package.sh fedora-45-minimal-202611011600.zip fedora-45-minimal-202611011600.json out
```

The two inputs are at `https://fedora-asahi-remix.org/os/`. Each build chooses
a random LUKS UUID unless `ASAHI_LUKS_UUID` is set. That UUID
changes the boot entries, crypttab, kernel configuration and initrd drop-in.
With fixed inputs, settings and UUID, the file contents follow the same build
steps, but the images still differ in bytes because mounting them leaves file
system timestamps.
`repack/ci-build.sh work` runs the workflow's downloads, build, package and installer tests
and checksum generation locally, without publishing. Its host packages are
listed in `.github/workflows/build.yml`; it requires 10 GiB of free space.

## Tests

Before publishing a changed image, run this manual guest suite from the source
and `settings.env` used for that image, using its `ASAHI_LUKS_UUID`. Require
the normal runs and the package rejection checks to pass. Require the mutation
counter-tests listed in
[phase 2](docs/phase-2.md#not-tested-or-tested-only-in-part) to fail for their
stated reasons. Record which image was tested and the results before publication.
The GitHub workflow runs static, package and bootstrap checks only; it does not
run QEMU, and a published release is not evidence that these guest tests passed.

The tests boot the image in QEMU (aarch64, TCG) with AAVMF firmware and talk
to it over the serial console and SSH, some over a screen and a USB keyboard.
Needed: `qemu-system-aarch64`, `qemu-img`, AAVMF, `cryptsetup`, `btrfs-progs`, `sfdisk`,
`mtools`, `dosfstools`, Python 3 with `pexpect`.

```sh
export ASAHI_WORK=/path/to/work/dir          # about 80 GB with the chain
export ASAHI_LUKS_UUID=$(uuidgen)
mkdir -p $ASAHI_WORK/base

unzip fedora-45-minimal-202611011600.zip -d $ASAHI_WORK/pkg
tests/make-disk.sh $ASAHI_WORK/pkg $ASAHI_WORK/stock.raw
qemu-img convert -O qcow2 $ASAHI_WORK/stock.raw $ASAHI_WORK/base/stock.qcow2
# Save the stock initramfs before patching; the official image has one.
mkdir -p "$ASAHI_WORK/stock-boot"
sudo mount -o loop,ro "$ASAHI_WORK/pkg/boot.img" "$ASAHI_WORK/stock-boot"
sudo cp "$ASAHI_WORK"/stock-boot/initramfs-*.img "$ASAHI_WORK/stock-initramfs.img"
sudo umount "$ASAHI_WORK/stock-boot"

sudo repack/patch-image.sh $ASAHI_WORK/pkg $ASAHI_LUKS_UUID
tests/make-disk.sh $ASAHI_WORK/pkg $ASAHI_WORK/patched.raw
qemu-img convert -O qcow2 $ASAHI_WORK/patched.raw $ASAHI_WORK/base/patched.qcow2
tests/make-disk.sh $ASAHI_WORK/pkg $ASAHI_WORK/root-space.raw 0
qemu-img convert -O qcow2 $ASAHI_WORK/root-space.raw $ASAHI_WORK/base/root-space.qcow2
tests/make-disk.sh $ASAHI_WORK/pkg $ASAHI_WORK/patched.raw 20480
qemu-img convert -O qcow2 $ASAHI_WORK/patched.raw $ASAHI_WORK/base/patched-big.qcow2

# Every variant uses the saved, unmodified stock initramfs.
for variant in two-installations no-timeout no-resume crash short-retry \
    short-retry-unordered display display-us noise noise-loud; do
    tests/make-variant.sh "$ASAHI_WORK/pkg" "$ASAHI_WORK/stock-initramfs.img" \
        "$ASAHI_LUKS_UUID" "$variant" "$ASAHI_WORK/base/$variant.qcow2"
done

tests/run.py stock
tests/run.py encrypt            # leaves base/encrypted.qcow2 for the tests below
tests/run.py second-boot        # --counter is rejected; no counter-test
tests/run.py second-installation
tests/run.py root-space         # full partition refused; --counter uses an ordinary disk and fails
tests/run.py wrong-passphrase
tests/run.py mismatch
tests/run.py power-loss
tests/run.py script-failure
tests/run.py slow-typing
tests/run.py long-encrypt
tests/run.py keymap
tests/run.py kernel-update
tests/run.py user
tests/run.py user-repeat
tests/run.py user-ids
tests/run.py user-leftover       # --counter is rejected; no counter-test
tests/run.py quiet-prompt
tests/run.py user-mismatch

export ASAHI_MEM=4096
tests/run.py chain              # leaves base/chain-user.qcow2
tests/run.py configure          # many hours; leaves base/configured.qcow2
tests/run.py desktop
tests/run.py boot-screen

ASAHI_OUT=out ASAHI_INSTALLER=/path/to/unpacked/installer tests/installer.py
tests/nvram.sh
python3 tests/configure.py      # offline stand-ins: grubby, LUKS flags, repos/fonts, package postcheck
python3 tests/repack.py         # offline: pinned input, copy permissions and links
python3 tests/installer.py --offline  # bootstrap with local download stand-ins
tests/setup-zsh.sh              # offline: fresh setup and stops after an interruption
tests/package.sh out            # built zip; tests/package.sh --counter <official zip> must exit 10
```

Mutation counter-tests (`--counter`) flip one thing and must fail their normal
assertions. The package rejection checks `configure --counter` and
`configure --counter-packages` instead pass with status 0 only after proving
the expected package rejection. Some tests need a disk with one thing
changed; `tests/make-variant.sh` builds those from the patched package and
the stock initramfs. The header of `tests/run.py` lists the disks,
`tests/guest.py` the environment variables.

The font repositories, verification and Microsoft licence conditions are described
in the [install guide](docs/install-guide.md#4-configure).
