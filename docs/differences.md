# How this system differs

The result of this project is Fedora Asahi Remix 45 Minimal, encrypted on the first boot,
plus KDE Plasma and the packages and settings of my Arch notebook reference configuration (profile `nb`), installed by `configure-system`. This page compares it with the
official Fedora Asahi Remix KDE image and with my Arch installation. Details are in
[packages.md](packages.md) (the package mapping) and the [install guide](install-guide.md).

As of 2026-12-21, I have tested in an emulated aarch64 guest and installed twice on
my MacBook Air M2, reaching Plasma. The second installation needed help at two
`configure-system` steps; [phase 2](phase-2.md) records readings, fixes and open tests.

## Against the official KDE image

### What this system has in addition

| Item | This system | Official KDE image |
|---|---|---|
| Disk encryption | LUKS2 on the root partition, from the first boot; `/boot` and the EFI partition stay unencrypted | unencrypted install |
| First user | asked for on the console by `first-boot-user.service`; ID 1000, primary group `users`, in `wheel`, `audio`, `video`, `games`, `dialout` | created by a setup dialog, with a group of its own |
| Console keymap | `de-latin1-nodeadkeys`, fixed in the image, used for the disk passphrase | not checked (the Minimal initramfs has `us`) |
| Built-in keyboard | `hid_apple.swap_fn_leftctrl=1 hid_apple.fnmode=2` (F1 to F12 first) on the kernel command line | not in the Minimal image |
| NVRAM | `configure-system` writes `BootPreference` with `asahi-nvram`, so lid and power do not switch the Mac on | not written |
| Packages | my Arch selection on top of the KDE groups, see the counts below | the KDE groups only |
| Boot screen | text on the first boot; after `configure-system` the Asahi logo with an entry field; `boot-screen text` or `graphical` switches | not checked |

`configure-system` also sets things the Arch profile sets: root password and git identity
if needed, host name, time zone, keyboard layout `at` (nodeadkeys) for Plasma,
`ipv6.disable=1 vt.global_cursor_default=0`, chronyd with `-4`, the public firewall zone
without mDNS (ssh and dhcpv6-client stay), `noatime` in `/etc/fstab`, and a
`127.0.1.1 <host name>` entry in `/etc/hosts`. The kernel parameters stay in the boot
entries, `/etc/kernel/cmdline` and `/etc/default/grub`. It disables systemd-resolved so
NetworkManager writes `/etc/resolv.conf`, sets the XDG base directory variables in
`pam_env.conf`, enables sshd, sets zsh as login shell with Oh My Zsh, its plugins and
Powerlevel10k, adds the user to `dialout`, and copies the files under `configure/home`
(Konsole profile, keyboard and locale settings of Plasma, git config, `.zprofile`, and
the link enabling the user unit `ssh-agent.socket`).
Whether the official KDE image has any of these was not checked.

### What the official KDE image has that this system leaves out or does differently

- The three KDE games of `@kde-apps` (kmahjongg, kmines, kpat) are excluded: the Mac is
  not used for games.
- The guest tools for virtual machines that the desktop groups bring (open-vm-tools,
  qemu-guest-agent, spice-vdagent, the Hyper-V daemons) are excluded.
- `loglevel=3` on the kernel command line: without it the driver messages of the Mac
  push the passphrase prompt off the screen in text mode.
- The first run wizard: the KDE packages of Fedora 45 bring `plasma-setup`.
  `configure-system` creates `/etc/plasma-setup-done`, so the login screen comes up
  directly. `initial-setup.service` of the Minimal image is switched off in the image.
- Release identity: Minimal ships `fedora-asahi-remix-release-identity-basic`.
  `configure-system` swaps it for `fedora-asahi-remix-release-identity-kde-desktop`, which
  brings the desktop presets of the services, so the identity ends up as on the KDE image.
  A Fedora 45 aarch64 container check observed the swap selecting identity 45-0.16
  and downgrading `fedora-asahi-remix-release`, `-common` and `-kde-desktop`
  from 45-0.17 to 45-0.16 after the initial upgrade; the next `dnf upgrade`
  restored them, but this script upgrades before the swap and can finish with
  those downgrades, leaving the next run's upgrade or later updates to decide
  the version, with the selection cause and behavior on the Mac unverified.

### What is the same

- Kernel (`kernel-16k` from the Asahi COPR), firmware, Mesa and the Asahi audio stack
  (asahi-audio, speakersafetyd).
- Boot chain m1n1, U-Boot, GRUB, initramfs built by dracut. The build adds a small cpio in
  front of the stock initramfs and changes no binary.
- Fedora repositories: fedora, updates, fedora-cisco-openh264, the Asahi hotfixes
  repo and the Asahi COPRs are retained. The two own font COPRs are additional
  sources, as described below. Nothing from RPM Fusion or Flathub is installed. Updates go through `dnf`
  as usual; a kernel update keeps asking for the passphrase (test `kernel-update`).
- The KDE groups themselves (named in `packages.txt` to match the KDE image definition),
  with the login manager plasma-login-manager and power management by tuned with
  tuned-ppd.
- SELinux as Fedora ships it: the build keeps the labels of all files and labels new ones
  like existing files; the `user` test finds no denial. The mode itself was not checked.

## Against my Arch installation (profile nb)

My Mac gets the same packages and settings as my Arch profile `nb`. The only differences
are what the platform requires, the gaming set (`GAMING_PKGS` and lib32),
and what Fedora's own repositories do not have. The two own font packages
are installed from my COPRs.
I exclude or remove only things Fedora brings that my Arch profile does not have.

Over the 171 mapped Arch packages ([packages.md](packages.md)):

- **name: 77.** Installed by name from `configure/packages.txt`.
- **group: 10.** Installed through the desktop groups or their dependencies.
- **Minimal: 38.** Already installed in the Minimal image.
- **platform: 17.** Replaced or left out because of the platform or distribution.
- **gaming: 10.** Not requested for the Mac; vulkan-tools still comes with kinfocenter.
- **own fonts: 1.** My Meslo font package is installed from my own COPR.
- **not in Fedora: 18.** No installable counterpart in Fedora 45 aarch64; sources are
  listed below, and Powerlevel10k is cloned by `setup-zsh.sh`.

These count profile rows, not RPMs. Members of the Arch meta packages have their own
mapping in [packages.md](packages.md#members-of-the-arch-meta-packages).

### Arch item -> state on the Mac

The tables describe a completed `configure-system` run and the next boot. `same` means
that the stated setting or package selection is carried over, not that every package
build is identical. `not established` means the files do not determine the runtime value.
Commands are checks on the installed Mac, as the user named by `USERNAME` in `settings.env`, with root access where needed.
For commands below, set `USERNAME` to the configured login name.
Existing home files are kept; the home settings below describe a fresh account.

#### Disk and file systems

| Arch item | On the Mac | State |
|---|---|---|
| GPT: BIOS boot partition, 1 GiB ESP, rest for Linux | Asahi's layout with a separate `/boot` and EFI partition; `lsblk -f` | different: Asahi layout |
| LUKS2, passphrase unlock | LUKS2 on the root partition; `lsblk -f` and `/etc/crypttab` | same |
| Persistent discards and no read/write work queues | Same flags in the LUKS header; `sudo cryptsetup luksDump <root-partition>` | same |
| LVM `vg`, ext4 root (512 GiB) and home, 256 MiB VG reserve | Btrfs subvolumes `root` and `home`, no LVM layout; `findmnt /`, `findmnt /home` and `sudo vgs` | different: btrfs without LVM |
| 64 GiB swap LV and hibernation | 8 GiB swap file of the image with zswap, no `resume=`; the Mac only offers `s2idle`; `swapon --show`, `cat /sys/power/mem_sleep` | different: no hibernation on this platform |
| `noatime` in fstab | Added to btrfs, ext4 and vfat entries; `findmnt -no OPTIONS /` after reboot | same |
| ESP at `/boot`, `fmask=0137,dmask=0027` | Separate unencrypted `/boot` (ext4) and ESP at `/boot/efi` with `umask=0077` from the image; `findmnt -t vfat` | different: Asahi layout, stricter mask |
| Header backup under `/root/luks-backups` | Written by `configure-system` as `luks-<UUID>.img`, mode 0400, after verifying the temporary file and its UUID; `sudo ls -l /root/luks-backups` | same location; read-only backup |

#### Boot

| Arch item | On the Mac | State |
|---|---|---|
| systemd-boot and two UKIs | m1n1, U-Boot, GRUB, separate kernel and initramfs; `ls /boot/loader/entries /boot/initramfs-*` | different: Asahi boot chain |
| `linux` and `linux-lts` fallback | `kernel-16k`, older versions retained by dnf; `rpm -q kernel-16k` | different: no separate LTS kernel |
| mkinitcpio with systemd, keyboard, microcode, kms, sd-encrypt and lvm2 hooks | dracut with Asahi support; `lsinitrd` | different: dracut initramfs |
| Plymouth `arch-os`, scale 1 | `asahi-passphrase`, Asahi logo resized to 160 pixels before display scaling; `plymouth-set-default-theme` | different: Asahi theme |
| Graphical passphrase prompt | Text on first boot, graphical after configuration; `cat /proc/cmdline` and inspect the next boot | different: first boot is text |
| systemd-boot menu timeout 1, editor disabled | GRUB menu with `GRUB_TIMEOUT=5` from the image, entries can be edited; `grep TIMEOUT /etc/default/grub` | different: GRUB as the image has it |

#### Kernel command line

| Arch item | On the Mac | State |
|---|---|---|
| `ipv6.disable=1` | Same parameter; `cat /proc/cmdline` | same |
| `vt.global_cursor_default=0` | Same parameter; `cat /proc/cmdline` | same |
| `rd.luks.name=...=cryptlvm`, `root=/dev/vg/root` | `rd.luks.uuid=luks-...` plus the image's root selection; `cat /proc/cmdline` | different: direct LUKS root |
| `resume=UUID=...` | No resume parameter added; `cat /proc/cmdline` | different: no swap LV |
| `rd.luks.options=timeout=0`, `rootflags=x-systemd.device-timeout=0` | On the first boot a drop-in switches the device timeout off while the disk is encrypted (test `slow-typing`); later boots use the defaults of Fedora | different: Fedora defaults after the first boot |
| `splash quiet` | `rhgb quiet` after configuration, both removed in text mode; `cat /proc/cmdline` | different: Fedora splash switch |
| No explicit log level in nb | `loglevel=3` keeps driver messages from displacing the prompt; `cat /proc/cmdline` | different: quieter driver output |
| Console keymap through sd-vconsole | `vconsole.keymap=de-latin1-nodeadkeys` and `/etc/vconsole.conf`; `cat /proc/cmdline` | different: keymap also on command line |
| No Apple keyboard parameters | `hid_apple.swap_fn_leftctrl=1 hid_apple.fnmode=2`; `cat /proc/cmdline` | different: built-in keyboard |
| Command line embedded in UKIs | Kept in boot entries, `/etc/kernel/cmdline` and `/etc/default/grub`; inspect all three | different: GRUB boot entries |

#### Locale, time, host

| Arch item | On the Mac | State |
|---|---|---|
| System `LANG=en_US.UTF-8`, generated en_US and de_AT locales | `LANG=en_US.UTF-8` from the image, de_AT from the language packs of the desktop groups; `localectl status`, `locale -a` (seen on the Mac) | same |
| Time zone Europe/Vienna | Europe/Vienna; `timedatectl show -p Timezone` | same |
| Hardware clock written as UTC | UTC as the image has it; `timedatectl` (seen on the Mac) | same |
| Console keymap `de-latin1-nodeadkeys` | Fixed in the image; `cat /etc/vconsole.conf` | same |
| Host name of the Arch notebook | `HOSTNAME` from `settings.env`; `hostnamectl hostname` | different: machine name |
| `127.0.1.1` with the local host name | Same entry for `HOSTNAME` from `settings.env`; `cat /etc/hosts` | same |

#### Users and sudo

| Arch item | On the Mac | State |
|---|---|---|
| `USERNAME` from `settings.env`, UID 1000, primary group `users` | Same account and group name; `id "$USERNAME"` | same |
| Numeric GID of `users` not set by the installer | 100 on Fedora, allocated on Arch; `getent group users` | different: each system keeps its number |
| Groups `wheel,audio,video,games,power,uucp,gamemode` | `wheel,audio,video,games,dialout`; no `power` or `gamemode` membership; `id "$USERNAME"` | different: platform and gaming groups |
| User password set during installation | Set by `first-boot-user.service`, which then disables itself; `sudo passwd -S "$USERNAME"` | different: first boot setup |
| Root password set during installation | Asked for by `configure-system` if unset; `sudo passwd -S root` | same |
| `%wheel ALL=(ALL:ALL) ALL` in `10-wheel` | `%wheel ALL=(ALL) ALL` in the `/etc/sudoers` of Fedora; `sudo -l` | same in effect |
| No timeout for the pacman sudo password prompt | No pacman-specific sudo rule added; inspect `sudo -l` | different: no pacman |

#### Packages

Per-package names, meta members and repository evidence are in
[packages.md](packages.md). Use `rpm -q <Fedora-name>` for each mapped name.

| Arch item | On the Mac | State |
|---|---|---|
| Base system and base-devel | Minimal plus the mapped development packages, including full gdb | different: Fedora base packages |
| Plasma and the five KDE component meta packages | KDE groups plus explicitly named missing members; only telly-skout lacks a counterpart | different: groups instead of metas |
| Common applications and Matthias additions | Every available counterpart installed; missing packages listed below | different: repository availability |
| `mesa`, `vulkan-radeon` | `mesa-dri-drivers`, `mesa-vulkan-drivers` (Honeykrisp); `rpm -q mesa-dri-drivers mesa-vulkan-drivers` | different: Asahi GPU |
| `linux-firmware` | Vendor firmware retained; Apple firmware comes from macOS through asahi-fwupdate | different: Apple firmware source |
| `fwupd`, `fwupd-efi` | Both in Minimal; `rpm -q fwupd fwupd-efi` | same |
| GAMING_PKGS and lib32 packages | Not requested; vulkan-tools still required by kinfocenter | different: no gaming set |
| AUR applications and own fonts | Available Fedora counterparts installed, other sources and fonts listed below | different: no AUR |
| `unrar` from RARLAB | Fedora `unrar` wraps unrar-free; `unar` also installed; `rpm -q unrar unrar-free unar` | different: RAR implementation |
| `cdrtools` | cdrkit: `wodim`, `genisoimage`, `icedax`; `rpm -q wodim genisoimage icedax` | different: cdrkit fork |
| `wget` | wget2 through `wget2-wget`; `rpm -q wget2-wget` | different: wget2 |
| VLC and Qt FFmpeg multimedia | Fedora builds with restricted codec sets; `rpm -q vlc qt6-qtmultimedia ffmpeg-free` | different: Fedora codecs |
| `cc65-git` | `cc65`; `rpm -q cc65` | different: release build |
| `arch-audit` | Fedora advisories through `dnf advisory list` | different: distribution advisories |

#### Services

For enabled state use `systemctl is-enabled <unit>`; for current state use
`systemctl is-active <unit>`. Enabled does not mean continuously running.

| Arch item | On the Mac | State |
|---|---|---|
| sshd.service enabled | Enabled, packaged SSH configuration | same |
| NetworkManager.service enabled | Enabled | same |
| fstrim.timer enabled | Enabled | same |
| avahi-daemon.service enabled | Enabled | same |
| cups.service enabled | Enabled explicitly, with Fedora's socket activation | same |
| bluetooth.service enabled | Enabled | same |
| firewalld.service enabled | Enabled | same |
| plasmalogin.service enabled | Enabled and graphical.target selected; `systemctl get-default` | same |
| chronyd.service enabled with `-4` | Enabled, `-4` in `/etc/sysconfig/chronyd` | same |
| systemd-timesyncd.service disabled | chrony used, timesyncd disabled as the image has it; `systemctl is-enabled systemd-timesyncd` (seen on the Mac) | same |
| systemd-resolved.service disabled | Disabled and stopped, NetworkManager writes `/etc/resolv.conf` | same |
| paccache.timer enabled, weekly cache cleanup | No paccache; dnf does not keep downloads by default | different: dnf cache |
| reflector.service and daily reflector.timer | No reflector; dnf uses metalink/MirrorManager | different: mirror selection |
| pkgfile-update.timer enabled | No pkgfile database; PackageKit-command-not-found installed | different: PackageKit lookup |
| systemd-boot-update.service enabled | Not used by the Asahi boot chain | different: GRUB boot chain |

#### Network and firewall

| Arch item | On the Mac | State |
|---|---|---|
| NetworkManager connections left to the user on nb | No connection profiles installed; `nmcli connection show` | same |
| No explicit Wi-Fi MAC policy in the nb files | No override here either, so the Fedora default holds: a stable random address per network, where Arch uses the hardware address; `nmcli connection show <name>` | different: Fedora default kept, my decision |
| mDNS through avahi and nss-mdns | Same components; inspect `hosts:` in `/etc/nsswitch.conf` | same |
| Public firewall zone, no mDNS allowance for nb | Public zone required, mDNS removed; ssh and dhcpv6-client stay; `sudo firewall-cmd --list-all` | same |
| NetworkManager OpenConnect integration | `NetworkManager-openconnect`, `plasma-nm-openconnect`; `rpm -q NetworkManager-openconnect plasma-nm-openconnect` | same |
| NetworkManager vpnc integration | Retired in Fedora 45; only `vpnc` installed; `rpm -q vpnc NetworkManager-vpnc` | different: retired VPN plugin |

#### Audio

| Arch item | On the Mac | State |
|---|---|---|
| PulseAudio, Bluetooth audio and JACK2 | PipeWire APIs and WirePlumber; `rpm -q pipewire-pulseaudio pipewire-jack-audio-connection-kit wireplumber` | different: Asahi audio stack |
| No Asahi speaker DSP or protection | asahi-audio and speakersafetyd from Minimal; `rpm -q asahi-audio speakersafetyd` | different: speaker protection |
| PulseAudio GStreamer whitelist and separate registry | No `~/.config/systemd/user/pulseaudio.service.d/90-gstreamer-audio.conf` copied | different: PipeWire |
| `app-pulseaudio@autostart.service` masked in the user home | No such mask copied; `systemctl --user is-enabled app-pulseaudio@autostart.service` | different: PipeWire |

#### Power

| Arch item | On the Mac | State |
|---|---|---|
| TLP enabled | tuned with tuned-ppd from the KDE dependency set; `rpm -q tuned tuned-ppd` and `systemctl status tuned.service tuned-ppd.service` | different: Fedora power profiles |
| systemd-rfkill.service and .socket masked | Not masked; `systemctl is-enabled systemd-rfkill.socket` | different: the mask belongs to TLP, which is not used |
| No lid/power boot preference configured | `BootPreference=%00` written with asahi-nvram; read `common:BootPreference` and `system:BootPreference` with `asahi-nvram read` | different: Apple NVRAM |

#### Shell and home files

| Arch item | On the Mac | State |
|---|---|---|
| zsh login shell | zsh; `getent passwd "$USERNAME"` | same |
| Oh My Zsh, existing `.zshrc` kept | Same setup; inspect `~/.zshrc` and `~/.oh-my-zsh` | same |
| Oh My Zsh `archlinux` plugin | `dnf`; all other plugin names and order match; inspect `~/.zshrc` | different: package manager plugin |
| Packaged autosuggestions and syntax highlighting | Fedora packages loaded through wrappers; inspect `~/.oh-my-zsh/custom/plugins` | same |
| `command-not-found` backed by pkgfile | PackageKit-command-not-found; `rpm -q PackageKit-command-not-found` | different: Fedora has no pkgfile |
| Powerlevel10k linked to its AUR package | Upstream clone in `~/.oh-my-zsh/custom/themes/powerlevel10k` | different: upstream checkout |
| Fresh `.zshrc` uses the upstream theme, own prompt restored by hand | Same; setup does not select Powerlevel10k; inspect `ZSH_THEME` in `~/.zshrc` | same |
| XDG config, cache, data and state variables in PAM | Same four defaults; inspect `/etc/security/pam_env.conf` | same |
| XDG user directories generated with en_US.UTF-8 | Same locale supplied; inspect `~/.config/user-dirs.dirs` | same |
| Git default branch main, identity prompted | Same file and prompt, identity can be skipped; `git config --global --list` | same |
| User `ssh-agent.socket` enabled by a symlink | Same link to `/usr/lib/systemd/user/ssh-agent.socket`; `systemctl --user is-enabled ssh-agent.socket` | same |
| `.zprofile` prefers the systemd SSH agent socket | Identical file; inspect `~/.zprofile` and `printenv SSH_AUTH_SOCK` | same |
| yay config: clean All, diff None, keep build dependencies | No `~/.config/yay/config.json` copied | different: no AUR |
| makepkg jobs from nproc, debug packages disabled | No `/etc/makepkg.conf.d/90-jobs.conf` or `no-debug.conf` installed | different: no makepkg |

#### Desktop settings

| Arch item | On the Mac | State |
|---|---|---|
| Plasma keyboard at, pc105, nodeadkeys | `~/.config/kxkbrc` with the model `applealu_iso` (Apple Aluminium ISO), also set for the system by `localectl`; `localectl status` | different: keyboard of the Mac |
| Plasma language en_US, regional formats de_AT | Identical `~/.config/plasma-localerc` | same |
| Konsole default Profile 1, `/bin/zsh`, MesloLGS NF 16 | Identical konsolerc and `~/.local/share/konsole/Profile 1.profile`; MesloLGS NF installed system-wide from my COPR | same |
| `kernel.split_lock_mitigate=0` | No `/etc/sysctl.d/75-kernelsplitlock.conf` installed | different: x86 setting omitted |
| `vm.max_map_count=2147483642` | No gaming sysctl installed; inherited value not established; `sysctl vm.max_map_count` | different: gaming setting omitted |
| User created without a desktop setup wizard | initial-setup disabled, plasma-setup bypassed by `/etc/plasma-setup-done`; `test -e /etc/plasma-setup-done` | different: Fedora setup bypass |

#### Things only the Arch installer has

| Arch item | On the Mac | State |
|---|---|---|
| Local package cache | No pacman cache setup; inspect `/etc/dnf/dnf.conf` and `/etc/yum.repos.d` | different: pacman-specific cache |
| Own UEFI Secure Boot keys, signed UKIs and fwupd loader | No sbctl setup; Apple boot policy is set by macOS, with no UEFI Secure Boot; `rpm -q sbctl sbsigntools efitools` | different: Apple boot policy |
| Replace all UEFI boot entries with systemd-boot | No such step; `/boot/loader/entries` contains GRUB entries | different: Apple boot selection |
| NVMe hardware erase before partitioning | No erase step in the scripts under `/usr/local/share/asahi-linux-install`; prior hardware erase history not established | different: no hardware erase step |
| Separate encrypted games drive | Not part of nb either, only pc; no games mount configured here; `findmnt --mountpoint /data/games` | same |
| Local package cache helpers | Not carried over; python3-paramiko remains installed; `rpm -q python3-paramiko` | different: helpers not carried over |

### Not installed although Arch has it

#### Platform

The 17 platform rows are reflector, mkinitcpio, amd-ucode, linux-lts, pacman-contrib,
pulseaudio, pulseaudio-bluetooth, efibootmgr, efitools, sbsigntools, sbctl, jack2, tlp,
arch-audit, pkgfile, vulkan-radeon and yay. Their replacements are in the tables above:
dnf, dracut, the Asahi kernel and GPU drivers, PipeWire, tuned and PackageKit.
The base meta also loses pacman and archlinux-keyring; Fedora packages carry their own
licenses, and systemd supplies the sysvinit links.

#### Gaming set

I do not request gamescope, gamemode, lib32-gamemode, mangohud, lib32-mangohud,
ntsync-autoload, vulkan-tools, xorg-fonts-misc, lib32-mesa or lib32-vulkan-radeon.
vulkan-tools still comes as a dependency of kinfocenter, on both distributions.
The Asahi kernel contains ntsync, but no ntsync-autoload package is installed.
Steam is not installed here and is not named in the Arch nb package lists either.

### Own fonts installed from COPR

`ttf-meslo-nerd-font-powerlevel10k` and `ttf-ms-win11-auto` are installed from the
own COPRs `mschabhuettl/ttf-meslo-nerd-font-powerlevel10k` and
`mschabhuettl/ttf-ms-win11-auto`. The Microsoft package is outside the Arch profile
counts. MesloLGS NF is verified system-wide, including the family requested by
Konsole. Calibri and Segoe UI are verified too; the package downloads
about 450 MiB from Microsoft and checks each font with SHA-256, bundling none.
Installation accepts Microsoft's licence terms: a valid Windows licence and
permitted use are required, and redistribution is not allowed. See the
[font checks](install-guide.md#4-configure).

#### Not in Fedora's own repositories

These are availability hints from
[packages.md](packages.md#not-installed-and-where-it-exists-instead), not additional
installation steps. The only extra package sources enabled by this project
are the two own font COPRs above.
The Powerlevel10k package is absent, but its source checkout is made by `setup-zsh.sh`.
telly-skout is a meta member outside the 171 rows; RARLAB unrar is a different build of
an installed counterpart.

| Arch package | Where it can be had |
|---|---|
| zsh-completions | Upstream git or a personal COPR such as clarlok/zsh-users. |
| networkmanager-vpnc | Nowhere for Fedora 45: retired and obsoleted by NetworkManager; vpnc itself is installed. |
| scrcpy | Build from source; no aarch64 binary in the checked sources. |
| libdvdcss | RPM Fusion free-tainted, aarch64. |
| libaacs | RPM Fusion free, aarch64; libbdplus is there too. |
| code | Flathub com.visualstudio.code-oss, com.vscodium.codium or com.visualstudio.code; Microsoft also has aarch64 RPMs in its vendor repo. |
| arduino-cli | Upstream Linux_ARM64 tarball or personal COPRs. |
| vice | RPM Fusion nonfree or Flathub net.sf.VICE, aarch64. |
| prismlauncher | Flathub org.prismlauncher.PrismLauncher, upstream aarch64 AppImage or tarball, personal COPRs. |
| discord | No aarch64 Discord build; web client. Third-party clients are different programs. |
| Printer driver from AUR | Vendor driver, x86 only; driverless printing is not established. |
| plymouth-theme-arch-os | Arch AUR only; the Mac uses asahi-passphrase instead. |
| zsh-theme-powerlevel10k-git | Upstream git, cloned by setup-zsh.sh. |
| arduino-ide-bin | IDE 2 has no aarch64 build; the old IDE 1.8 is on Flathub as cc.arduino.arduinoide. |
| code-features | Arch-specific patch; the Microsoft build on Flathub already has these features. |
| code-marketplace | Arch-specific patch; the Microsoft build on Flathub uses its marketplace. |
| orca-slicer-bin | Flathub com.orcaslicer.OrcaSlicer, upstream aarch64 AppImage or flatpak bundle, personal COPRs. |
| ventoy-bin | Upstream tarball with aarch64 tools or personal COPRs. |
| telly-skout | Flathub org.kde.telly-skout, aarch64. |
| unrar (RARLAB build) | RPM Fusion nonfree, aarch64; Fedora unrar and unar are installed instead. |

### Excluded or removed: Fedora brings it, Arch does not

These are all the exclusion lines of `configure/packages.txt`. The proof in
[packages.md](packages.md#excluded-fedora-brings-it-arch-does-not) uses the hard dependency
closure of nb, including its meta members. Check absence with `rpm -q <name>`; for the
wildcards use `rpm -qa 'hyperv*'` and `rpm -qa 'abrt*'`.

| Excluded packages | Short proof on Arch |
|---|---|
| kmahjongg, kmines, kpat | No kde-games-meta; none in the nb dependency closure. |
| open-vm-tools, open-vm-tools-desktop, qemu-guest-agent, spice-vdagent, hyperv* | No VM guest packages in the closure. |
| kde-connect | kdeconnect is absent; kde-network-meta is deliberately not selected. |
| akregator, kaddressbook, kleopatra, kmail, kontact, korganizer | No kde-pim-meta; none in the closure. Akonadi and akonadi-contacts stay because kgpg needs them. |
| digikam | Not a kde-graphics-meta member or another nb dependency. |
| kdevelop | Not a kde-sdk-meta member or another nb dependency. |
| toolbox | Neither toolbox nor podman in the closure. |
| abrt* | Fedora crash reporter; not in the closure. |
| ibus-anthy, ibus-chewing, ibus-hangul, ibus-libpinyin, ibus-m17n, ibus-table-chinese-cangjie, ibus-typing-booster | No ibus in the Arch closure; only the engines are excluded here, because plasma-desktop needs ibus-libs. |

`configure-system` also removes these packages from Minimal when present. Its removal
list identifies them as absent from Arch nb and unneeded here. Check with `rpm -q`.

| Removed packages | Purpose |
|---|---|
| fprintd, fprintd-pam, libfprint | Fingerprint reader. |
| tpm2-tools | TPM commands; tpm2-tss stays. |
| sssd-kcm | Kerberos credential cache. |
| device-mapper-multipath | Multipath storage. |
| b43-openfwwf, b43-fwcutter | Broadcom b43 firmware and extraction. |

These units are disabled because Fedora enables them and the Arch installer does not.
Their packages stay: Arch has them too, or other packages need them. Check with
`systemctl is-enabled <unit>`; disabling is not masking and does not prevent activation.

| Disabled unit | Package kept and Arch dependency |
|---|---|
| ModemManager.service | ModemManager; modemmanager-qt through plasma-nm. |
| mdmonitor.service | mdadm; libblockdev-mdraid through udisks2 and fwupd. |
| smartd.service | smartmontools; plasma-disks. |
| lm_sensors.service | lm_sensors; mesa. |
| pcscd.socket | pcsc-lite; pcsclite through keepassxc on Arch. |

### Fedora brings it, Arch does not, and it stays

The following extras recorded in [packages.md](packages.md) stay for the same reason:
member or dependency of the desktop groups, harmless. Their presence can be checked
with `rpm -q <name>`.

| Packages | Note |
|---|---|
| krusader, kmouth | From kde-apps. |
| cmake | From kde-software-development. |
| NetworkManager VPN plugins for L2TP, Libreswan, OpenVPN and PPTP, with their plasma-nm parts | Additional VPN plugins. |
| firewall-config | Firewall GUI. |
| colord-kde | Colour management integration. |
| xwaylandvideobridge | Desktop integration. |
| PackageKit | Package management integration, including command lookup. |
| plasma-setup | Installed but switched off by `/etc/plasma-setup-done`; its autologin configuration is removed. |
| qcom-firmware | Firmware from the Fedora selection. |
| ibus, ibus-libs, ibus-gtk2/3/4, ibus-panel, ibus-setup | Framework retained; plasma-desktop requires ibus-libs. |

These may look like extras, but Arch nb has them too. They stay for that reason.
The dependency evidence is in [packages.md](packages.md#fedora-brings-it-arch-has-it-too).

| Fedora packages | Why Arch has them |
|---|---|
| plasma-welcome | Member of plasma-meta. |
| ModemManager | modemmanager-qt through plasma-nm. |
| NetworkManager-wwan | Arch networkmanager has WWAN built in and depends on libmm-glib. |
| akonadi-server, akonadi-contacts | kgpg through kde-utilities-meta. |
| lm_sensors | mesa dependency. |
| smartmontools | plasma-disks dependency. |
| mdadm | libblockdev-mdraid through udisks2 and fwupd. |
| pcsc-lite | pcsclite through keepassxc. |
| tpm2-tss | fwupd dependency. |
| intel-gpu-firmware, iwlwifi-dvm-firmware, iwlwifi-mvm-firmware, iwlwifi-mld-firmware, iwlegacy-firmware, iwlbluetooth-firmware | linux-firmware-intel through linux-firmware. |
| nvidia-gpu-firmware | linux-firmware-nvidia through linux-firmware. |
| amd-gpu-firmware | linux-firmware-amdgpu through linux-firmware. |
| vulkan-tools | kinfocenter through plasma-meta. |

### Settings that differ on purpose

- Repositories: Fedora and the repositories supplied with Asahi Remix, plus only
  the two own font COPRs named above. No Flathub or RPM Fusion.
- SELinux: Fedora's own, labels kept by the build. The Arch scripts use neither SELinux
  nor AppArmor.
