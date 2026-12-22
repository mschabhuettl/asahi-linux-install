# Installing on the MacBook Air M2

The published first release was installed on my MacBook Air M2 with the
one-line command. First-boot encryption, user creation and a full
`sudo configure-system` through the Plasma login ran with earlier scripts.
Later COPR font, pin, marker and check changes have only the emulated guest
and offline results listed in [phase 2](phase-2.md). Hardware validation of
the current scripts is pending. Read "If the first boot stops" before starting.

## Before

- A backup of the Mac. The Asahi installer shrinks the macOS volume.
- A current macOS; the Fedora Asahi Remix documentation names the minimum
  version. Free space: the installer asks for at least twice the image size
  (about 12 GB), the desktop takes about 15 GB on top of the image, so plan
  40 GB or more for Linux.
- A network for the Mac in macOS (the installer downloads its parts) and
  later for Linux: the configuration step needs the Wi-Fi name and its
  password.
- Decide on the disk passphrase, user password and root password. The first
  disk passphrase and user password prompts use the text console keymap
  `de-latin1-nodeadkeys`; kmscon login and graphical input are configured with
  XKB `at(nodeadkeys)`. Avoid the acute-accent key to the right of `ß` and
  AltGr+E (`€`) in the disk passphrase and user password. Those keys produce
  different characters: text console `'` and `¤`, XKB `´` and `€`.
  Fn and left Control are swapped from the first prompt on.
- Only one installation of this project per Mac. Remove the old installation
  before installing another build; the check cannot detect every older
  encrypted installation. See below.
- `configure-system` writes the NVRAM variable `BootPreference` with the
  value `%00`, see step 4. `asahi-nvram`, the tool it uses, warns in its
  README: "May or may not result in you having to perform a dfu restore."

Install only one copy of this project per Mac. Remove the old installation
before installing another build. The first-boot check detects matching LUKS
UUIDs from the same build and duplicate visible plain-text file system UUIDs.
An older encrypted build can evade that check: its LUKS UUID differs and its
root UUID is hidden while locked. Builds using the same official image still
share the `/boot` UUID and the root file system UUID once unlocked.

## 1. Download and start (macOS)

The official image, metadata and installer archive have pinned checksums;
see the [distribution notes](distribution.md#trust-anchors).

In Terminal:

```sh
curl --proto '=https' --tlsv1.2 -fsSL https://raw.githubusercontent.com/mschabhuettl/asahi-linux-install/main/installer/install.sh | sh
```

Each push to `main`, or a manual workflow run, builds and tests the official Minimal
package on GitHub with `repack/build-package.sh`. Only runs from `main` publish;
other refs keep downloadable artifacts. The rolling release `latest`
holds the zip, `installer_data.json` and `SHA256SUMS`. The bootstrap downloads
them, verifies the SHA-256 of both the zip and `installer_data.json` and starts
the official Asahi installer. A missing checksum or mismatch stops before the
installer starts.

The pinned inputs are described in the
[distribution notes](distribution.md#trust-anchors).
The `&&` chain stops before the build if a download or checksum fails.

Alternatively, build on a Linux machine:

```sh
curl --proto '=https' --proto-redir '=https' -fLO https://fedora-asahi-remix.org/os/fedora-45-minimal-202611011600.zip &&
curl --proto '=https' --proto-redir '=https' -fLO https://fedora-asahi-remix.org/os/fedora-45-minimal-202611011600.json &&
printf '%s  %s\n' 61998fc2b9fc6356c70ccdead12c671a48e1bd91a9ef706d1ae54c5ec76d8670 fedora-45-minimal-202611011600.zip | sha256sum --check &&
printf '%s  %s\n' 18e6bd2698b932c7d40ea4caa61694a62cd1e56925cb45481c0f409dfcc5ff57 fedora-45-minimal-202611011600.json | sha256sum --check &&
repack/build-package.sh fedora-45-minimal-202611011600.zip fedora-45-minimal-202611011600.json out
```

Takes a few minutes and asks for the sudo password once. `out/` then holds
`install.sh`, `installer_data.json` and `os/encrypted-fedora-45-minimal-202611011600.zip`
(about 1.2 GB). Copy the directory to a USB stick (exFAT or APFS; FAT32
works too, the zip is below 4 GB) or to the Mac itself, then run in macOS:

```sh
sh /Volumes/<stick>/out/install.sh
```

Local directories use `os/<package>.zip`. An HTTP(S) source argument must
instead hold the zip, JSON and `SHA256SUMS` together in a flat directory.

## 2. Follow the installer (macOS)

Answer as for a normal Fedora Asahi installation:

- the macOS password for sudo,
- resize the macOS volume, choose the size for Linux,
- the one OS in the list: "Asahi Linux, encrypted on first boot",
- a name for the boot entry,
- then follow the installer through the shutdown, hold the power button for
  the startup options, choose the new entry and finish the two steps in
  recovery (macOS user password twice). This part is unchanged Asahi.

## 3. First boot: disk passphrase

Do not use the acute-accent key or AltGr+E (`€`) in the disk passphrase or
the user password chosen below. The initrd text prompt and `first-boot-user`
on `/dev/console` use `de-latin1-nodeadkeys`, also set for later text unlocks.
The image supplies XKB `at(nodeadkeys)` in `/etc/vconsole.conf` for kmscon
and graphical Plymouth; `configure-system` and the Plasma settings use that
XKB layout for the graphical login and session. The two keys differ between
these layouts as described under "Before".

Text mode, between the boot messages:

```
first-boot-encrypt: This first boot encrypts /dev/nvme0n1p<N>. Choose the passphrase for the disk.
New passphrase for the disk encryption: 
Repeat the passphrase: 
first-boot-encrypt: Encrypting /dev/nvme0n1p<N>. Do not switch off.
... Progress:  37.8%, ETA 04m34s, ...
first-boot-encrypt: Encryption finished.
```

Stars appear while typing. Leave the charger connected. The whole partition
is rewritten once. Measured on a MacBook Air M2 with the 512 GB disk and all
free space given to Linux: 383 GiB in 11 minutes. Every ten seconds a line
shows the progress and the estimated remaining time.

Power loss during ongoing encryption is covered by the power-loss test: the next
boot asks for the passphrase and resumes. The short preparation before that is
unprotected: cryptsetup keeps a temporary LUKS header file in initrd RAM, moves
the partition's first 16 MiB to its end, then writes the 16 MiB header at the
start in one operation. A power cut during that fraction of a second can leave
neither the old file system nor resumable LUKS. Only the freshly installed
system is there, so reinstall in that case. Keep the charger connected.

Then, at the bottom of the boot messages, before any login prompt
(`<username>` means `USERNAME` from `settings.env`):

```
first-boot-user: Choose the password for the user <username>.
New password for <username>
Repeat the password
first-boot-user: User <username> created. Log in, connect to a network and run: sudo configure-system
```

## 4. Configure

Log in with `USERNAME` from `settings.env` on the console.

```sh
nmcli device wifi connect "<network>" --ask
sudo configure-system
```

The questions come first. If root has no password yet:

```
New password for root:
Repeat the password:
```

If `~/.config/git/config` lacks an author name or email, the missing values
are requested:

```
Git commit author name for <username> (Enter to configure later):
Git commit email (Enter to skip both):
```

The prompt uses `USERNAME` from `settings.env`. Enter at either git prompt skips
the identity; the email is only asked for if a name was entered. After these
questions the rest runs unattended. It enables the two font COPRs, checks package
availability and, after dnf finishes, checks that every named package in `configure/packages.txt`
is installed. Missing packages stop the run with their names. Fix the cause
shown in the last lines and run `sudo configure-system` again.

It installs about 1900 packages (4 GiB to download, 10 GiB on the disk) and
ends with "Done". The first installation took about eight minutes on a wired
line. An earlier full run reached the Plasma login; a full run of the current
scripts on hardware is pending. It leaves a copy of the LUKS header in
`/root/luks-backups/`, mode 0400. The backup is written to a temporary file,
verified with `luksDump` and the device UUID, then renamed into place. A rerun
removes a stale temporary file and verifies the completed backup before keeping
it. A damaged or mismatched backup stops the run. Copy it to
encrypted storage off the Mac, and replace it after changing the passphrase.
Then `systemctl reboot`. From
now on every boot asks for the disk passphrase on the graphical boot screen
(step 5) and ends at the graphical login.

After the packages the command handles `BootPreference`. Apple describes the
values for macOS (<https://support.apple.com/en-us/120622>): `%00` means
neither opening the lid nor connecting power turns the Mac on, `%01` only the
lid does not, `%02` only power does not. The step prints the value before and
after and touches no other variable. It writes into the NVRAM partition in
which the variable already is. If it is in neither, it writes what
`NVRAM_BOOT_PREFERENCE` in `settings.env` names, by default
`common:BootPreference=%00`, and nothing when that is empty. The installed
copy of the file is `/usr/local/share/asahi-linux-install/settings.env`.
Undo: `sudo asahi-nvram delete <partition>:BootPreference` with the partition
the step printed, or in macOS `sudo nvram -d BootPreference`.

The two own COPRs `mschabhuettl/ttf-meslo-nerd-font-powerlevel10k` and
`mschabhuettl/ttf-ms-win11-auto` supply packages with the same names.
`configure-system` enables them before checking package availability, also on
reruns, then verifies both packages and the `MesloLGS NF` font family.
The Microsoft package downloads about 450 MiB from Microsoft and checks each
font with SHA-256; it bundles no Microsoft fonts. Installing it accepts
Microsoft's licence terms: a valid Windows licence and permitted use are
required, and the fonts must not be redistributed.

The package fetches the fonts while it is installed. If Calibri or Segoe UI
are missing afterwards, `configure-system` stops like for any missing package.
Look at the cause, and run `sudo configure-system` again once the fonts are
there:

```sh
fc-list : family | grep -E 'Calibri|Segoe UI'
journalctl -u ttf-ms-win11-auto
```

## 5. The boot screen

`configure-system` ends by switching to the graphical boot screen: from the
second boot on the Asahi logo shows with an entry field for the passphrase.
`sudo boot-screen text` brings the text prompt back, `sudo boot-screen
graphical` the logo. The text command rebuilds the initramfs of every installed
kernel. The graphical command checks every installed kernel and rebuilds if an expected
initramfs is missing or lacks the theme,
so running `configure-system` again skips the rebuild when it is already there.
A rebuild takes a few minutes. It uses `dracut --force --regenerate-all`,
replacing the initramfs for every installed kernel without keeping an old
initramfs fallback. dracut reports image generation failures and returns an error;
its image is assembled before replacing an existing output, rather than treating
a partial build as successful. Read its output and correct the cause before
rebooting. If the rebuilt images cannot unlock the disk, use a rescue boot to
repair them or reinstall.

The logo is shrunk to `BOOT_LOGO_HEIGHT` of `settings.env` (160, a fifth of
the height of the 1280 x 800 screen of the test guest). Plymouth doubles all
pictures on a screen it takes as high density, which it decides from the
resolution and the physical size the panel reports. On 2026-12-21, the
160-pixel logo looked right on the MacBook Air M2 panel. To change its size,
change the number in
`/usr/local/share/asahi-linux-install/settings.env` and run
`sudo boot-screen graphical` again, then `sudo dracut --force --regenerate-all`
to put the changed logo into the initramfs.

## If the first boot stops

A first-boot abort before the first encryption write leaves the Linux root
partition unchanged. Holding the power button at startup is the expected way
to return to startup options and macOS. This does not guarantee recovery from
partitioning failures or NVRAM changes; see the backup and DFU note above.

- **"the passphrases do not match" or "empty passphrase", then power off.**
  Nothing was written. Switch on again and type them again.
- **Power lost or forced off during "Encrypting".** During ongoing encryption,
  boot again and answer "Passphrase to continue the disk encryption" to resume.
  The preparation window described in step 3 is unprotected. If it no longer
  finds a usable file system or LUKS header, reinstall.
- **"less than 32 MiB free behind the file system".** The Linux partition was
  made as small as the image. Remove the installation and install again with
  more space.
- **"N partitions belong to an installation of this package ... Remove the other installation first."**
  Remove the other installation before continuing. This check covers the same
  build and visible plain-text duplicates; it does not make parallel installs
  from different encrypted builds safe.
- **The keyboard does not type at the prompt.** Nothing was written; hold the
  power button to switch off. Connect a USB keyboard and try again. If that
  works, the built-in keyboard driver did not come up in the initrd: note what
  the screen showed.
- **A wrong passphrase on a later boot** brings the prompt back; nothing is
  lost.
- **"the passwords do not match" at the user step, then power off.** No user
  was created. The next boot asks for the disk passphrase and then again for
  the user password.
- **The user step dies in another way.** The Mac powers off, and the next
  boot removes a half-made user and asks again. Once setup succeeds,
  `/var/lib/asahi-linux-install/user-created` protects the account and its home:
  the unit skips the prompt and a direct script call exits successfully. An
  existing account without the pending setup marker, or a home directory
  without its account, is left in place and the run stops.
- **configure-system stops.** Read the last lines, fix the cause (usually the
  network) and run it again. If the switch away from systemd-resolved stopped
  with a missing `resolv.conf` or a remaining resolved symlink, the rerun
  stops and prints the command that finishes the switch. A missing persistent LUKS flag is reported with
  the exact command to store it:
  `sudo cryptsetup refresh --allow-discards --perf-no_read_workqueue --perf-no_write_workqueue --persistent luks-<UUID>`.
  Use the UUID printed by the error and rerun `sudo configure-system` afterwards.
- **Start over.** In macOS, remove the installation as the Asahi
  documentation describes (delete the three partitions and the stub volume
  with `diskutil`, or use the cleanup script linked there), then run step 1
  again.
- **The disk has to be read from another system.** It is plain LUKS2:
  `cryptsetup open /dev/<partition> root` with the passphrase, then mount the
  btrfs subvolumes `root` and `home`.

## What the Mac has shown and what is still open

On 2026-12-21, two installations on my MacBook Air M2 (512 GB, macOS 27.3,
U-Boot 2026.07) reached Plasma. The installer and boot chain worked, as did
the built-in keyboard in the initrd. Encryption took 10 min 59 s for 383 GiB.
The second installation showed both prompts, progress every ten seconds and
a working German console login. After reboot, the graphical passphrase
prompt had the right layout, the 160-pixel logo looked right, and Plasma ran
on Wayland. Fn mode was 2 and NVRAM read `BootPreference=%00`.
Wi-Fi networks were visible; sound, brightness, keyboard backlight, trackpad
and lid close and open worked.

The published first release was installed with the one-line command.
First-boot encryption, user creation and a full `sudo configure-system`
through the Plasma login ran on this Mac with earlier scripts. The second
installation described above needed help at the firewall and user steps.
Later COPR font, pin, marker and check changes are covered only by the emulated
guest and offline results listed in [phase 2](phase-2.md). A hardware run of
the current scripts and the listed guest reruns are pending.
