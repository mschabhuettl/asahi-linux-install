# Package mapping: Arch profile nb to Fedora Asahi Remix 45 (aarch64, KDE Plasma)

The source is my Arch notebook reference configuration, called profile `nb`.
It includes AMD graphics (mesa), TLP power management (tlp), Chrony time sync
(chrony), a local package cache (python-paramiko), AMD microcode (amd-ucode),
Plymouth and UEFI Secure Boot. Its base package selection includes plymouth,
sbctl, sbsigntools and efitools. The tables here record that reference selection;
its original configuration files are not part of this project.

The rule: the Mac gets the same packages as my Arch notebook. Not installed are only the
gaming set, what the platform forces and what Fedora does not have.
The two own font packages are installed from my COPRs. Every Arch package that Fedora 45 aarch64 has in its normal
repositories is installed.

Target: official Fedora Asahi Remix 45 Minimal image (815 packages in its rpm database) with
the repos fedora, updates, fedora-cisco-openh264, the Asahi hotfixes repo and the Asahi COPRs
(@asahi/kernel, mesa, steam, u-boot, fedora-remix-branding, fedora-remix-scripts),
plus only the own COPRs mschabhuettl/ttf-meslo-nerd-font-powerlevel10k and
mschabhuettl/ttf-ms-win11-auto.

How it was checked:

- Fedora names with `dnf repoquery` against those repos, from the root file system of the
  Minimal image (`dnf --installroot`).
- That a name is really installed: from a dry run of the full install line as
  configure-system builds it (`dnf install --exclude=<the - lines> <all other lines>`, run as
  one transaction together with the upgrade that comes first) in that root. Every
  non-group name of configure/packages.txt is in that transaction. Where a table says
  "group", the package is in the same transaction without being named.
- Arch: the members of the meta packages from the Arch package database
  (archlinux.org/packages/.../json), and "Arch has it" or "Arch does not have it" from the
  hard dependency closure of all nb packages over core, extra and multilib (optional
  dependencies are not installed by pacman and do not count).
- RPM Fusion with query-only repo definitions (free, nonfree, free-tainted, nonfree-tainted;
  releases and updates for 45 aarch64). Flathub with
  `https://flathub.org/api/v2/summary/<app-id>` (field arches) and the Flathub search API.
  COPR with the COPR search API. Upstream with the assets of the latest GitHub release.

Repo names: "fedora" and "updates" are the Fedora repos (the newest build is named),
"copr:@asahi/<name>" are the Asahi COPRs, "Minimal" means already in the Minimal rpm
database.

Status values:

- name: installed by name from configure/packages.txt.
- group: installed through the comps groups in configure/packages.txt (as a group member or
  as a dependency in the same transaction).
- Minimal: already installed in the Minimal image.
- gaming: not installed, part of the gaming set (GAMING_PKGS, lib32 and the like).
- platform: not installed, forced by the platform (pacman and AUR tooling, x86 only, Secure
  Boot and systemd-boot tools, mkinitcpio, microcode, AMD GPU drivers, TLP, PulseAudio).
- own fonts: installed from my own font COPRs.
- not in Fedora: not installed, Fedora 45 aarch64 does not have it (or cannot install it).
  The note says where it exists instead.

## Arch packages of the nb profile

### PACSTRAP_PKGS (plus the microcode package)

| Arch package | Fedora counterpart(s) | Repo | Status | Note |
|---|---|---|---|---|
| base | filesystem, systemd, glibc, coreutils, ... | Minimal | Minimal | The Minimal image is the base system. Members: see "Members of the Arch meta packages". |
| base-devel | gcc gcc-c++ make autoconf automake libtool bison flex patch fakeroot debugedit groff gdb (gettext, binutils, m4 come along; pkgconf is in Minimal) | fedora, updates | name | Members: see "Members of the Arch meta packages". gdb is named because Arch debugedit requires the full gdb. |
| linux | kernel-16k | Minimal (copr:@asahi/kernel) | Minimal | Asahi kernel with 16K pages. |
| linux-firmware | linux-firmware | Minimal | Minimal | Apple firmware itself is extracted from macOS by asahi-fwupdate (Minimal). The vendor firmware packages that Arch linux-firmware pulls (intel, nvidia, amdgpu, atheros, broadcom, ...) come from @hardware-support or Minimal; see "Fedora brings it, Arch has it too". |
| lvm2 | lvm2 | Minimal | Minimal | |
| networkmanager | NetworkManager, NetworkManager-wifi, NetworkManager-wwan | Minimal, updates | Minimal | NetworkManager-wwan comes with the groups; Arch networkmanager has WWAN built in (it depends on libmm-glib). |
| openssh | openssh-server, openssh-clients | Minimal | Minimal | |
| tmux | tmux | updates | name | |
| nano | nano | Minimal | Minimal | nano-default-editor is also in Minimal. |
| ex-vi-compat | vim-minimal (provides vi) | Minimal | Minimal | |
| vim | vim-enhanced | updates | name | |
| man-db | man-db | Minimal | Minimal | |
| man-pages | man-pages | Minimal | Minimal | |
| texinfo | texinfo (requires info) | fedora | name | |
| reflector | none | | platform | Mirror ranking for pacman; dnf uses metalink/MirrorManager. |
| bash-completion | bash-completion | Minimal | Minimal | |
| zsh | zsh | fedora | name | |
| zsh-completions | none | | not in Fedora | Not in Fedora or RPM Fusion. Only a personal COPR (clarlok/zsh-users, fedora-45-aarch64). Upstream git (noarch shell functions). |
| zsh-autosuggestions | zsh-autosuggestions | fedora | name | |
| zsh-syntax-highlighting | zsh-syntax-highlighting | fedora | name | |
| nvme-cli | nvme-cli | updates | name | Apple ANS NVMe supports only part of the commands. |
| mkinitcpio | dracut, dracut-asahi | Minimal | platform | Fedora builds the initramfs with dracut. |
| iptables | iptables-nft | Minimal | Minimal | |
| amd-ucode | none | | platform | x86 microcode. |

### COMMON_PKGS

| Arch package | Fedora counterpart(s) | Repo | Status | Note |
|---|---|---|---|---|
| linux-lts | none | | platform | Asahi has only kernel-16k; dnf keeps the previous kernels (installonly) as fallback. |
| fwupd | fwupd | Minimal | Minimal | |
| fwupd-efi | fwupd-efi | Minimal | Minimal | Little to do on Apple Silicon (no UEFI capsules); already in Minimal. |
| pacman-contrib | none | | platform | pacman tooling (paccache); dnf does not keep downloaded packages by default. |
| plasma-meta | @kde-desktop-environment (with @kde-desktop) plus the members named in the list | fedora, updates | group | All members installed; see "Members of the Arch meta packages". |
| kde-graphics-meta | @kde-media, @kde-apps plus the members named in the list | fedora, updates | group | All members installed. |
| kde-multimedia-meta | @kde-media, @kde-desktop plus the members named in the list | fedora, updates | group | All members installed. |
| kde-sdk-meta | @kde-software-development plus the members named in the list | fedora, updates | group | All members installed. The group also brings kdevelop (excluded) and cmake. |
| kde-system-meta | @kde-desktop plus kcron, ksystemlog | fedora, updates | group | All members installed. |
| kde-utilities-meta | @kde-desktop, @kde-apps, @kde-software-development plus the members named in the list | fedora, updates | group | All members installed except telly-skout (not in Fedora). |
| ttf-dejavu | dejavu-sans-fonts dejavu-serif-fonts dejavu-sans-mono-fonts | fedora | name | |
| breeze | plasma-breeze | updates | group | From @kde-desktop. |
| xdg-user-dirs | xdg-user-dirs | fedora | name | |
| plasma-login-manager | plasma-login-manager | updates | group | Mandatory in @kde-desktop; kcm-plasmalogin and kde-settings-plasmalogin come with it. |
| xorg-xwayland | xorg-x11-server-Xwayland | updates | name | |
| pulseaudio | pipewire-pulseaudio (Minimal); pulseaudio exists in fedora | Minimal | platform | Fedora Asahi needs PipeWire: the speaker safety (speakersafetyd, asahi-audio) depends on PipeWire/WirePlumber. pipewire-pulseaudio provides the PulseAudio API. |
| pulseaudio-bluetooth | pipewire-libs (bluez5 SPA plugin), wireplumber | Minimal | platform | Bluetooth audio is part of PipeWire. |
| firewalld | firewalld | Minimal | Minimal | |
| ipset | ipset | Minimal | Minimal | |
| thunderbird | thunderbird | updates | name | |
| firefox | firefox (@firefox) | updates | group | widevine-installer comes with it on Asahi. |
| keepassxc | keepassxc | updates | name | |
| bluez | bluez | updates | name | |
| bluez-utils | bluez (bluetoothctl is in bluez) | updates | name | |
| networkmanager-vpnc | none installable; vpnc | fedora | not in Fedora | Fedora 45 retired NetworkManager-vpnc: NetworkManager 1:1.58.1-3 and later carry `Obsoletes: NetworkManager-vpnc < 1:1.4.0-8`, and the repo only has 1:1.4.0-7, so dnf leaves it out without an error. No newer build in updates or updates-testing, not in RPM Fusion or Flathub. vpnc (which Arch openconnect depends on) is installed by name. |
| htop | htop | fedora | name | |
| gimp | gimp | updates | name | |
| vlc | vlc | fedora | name | Fedora's build lacks the patent-encumbered codecs; RPM Fusion free has vlc-plugins-freeworld 3.0.24 for aarch64. |
| libreoffice-fresh | @libreoffice plus libreoffice-draw libreoffice-math libreoffice-base | fedora, updates | name | Language packs (libreoffice-langpack-de) not in the Arch profile either. |
| gparted | gparted | fedora | name | |
| ntfs-3g | ntfs-3g | Minimal | Minimal | |
| ntfsprogs | ntfsprogs | Minimal | Minimal | |
| git | git | updates | name | |
| nm-connection-editor | nm-connection-editor | fedora | name | |
| dbus | dbus-broker, dbus | Minimal | Minimal | |
| avahi | avahi | Minimal | Minimal | |
| cups | cups (@printing) | updates | group | Required group of the KDE environment. |
| nss-mdns | nss-mdns | fedora | name | Also in @printing. |
| qt5-wayland | qt5-qtwayland | fedora | name | |
| android-tools | android-tools | updates | name | |
| scrcpy | none | | not in Fedora | Not in Fedora, RPM Fusion or Flathub (guiscrcpy is x86_64 only and a different program). Upstream releases only linux-x86_64 binaries. COPR: personal projects only, none with fedora-45-aarch64. Build from source possible. |
| system-config-printer | system-config-printer | updates | name | |
| dosfstools | dosfstools | Minimal | Minimal | |
| tree | tree | Minimal | Minimal | |
| xdg-desktop-portal | xdg-desktop-portal (+ xdg-desktop-portal-kde via the KDE group) | Minimal | Minimal | |
| progress | progress | fedora | name | |
| efibootmgr | efibootmgr exists in fedora | | platform | Boot selection on Apple Silicon is done by the Apple boot picker / asahi-bless; U-Boot has no persistent EFI boot entries. |
| plymouth | plymouth | Minimal | Minimal | Theme: plymouth-system-theme (default). |
| rsync | rsync | Minimal | Minimal | |
| networkmanager-openconnect | NetworkManager-openconnect, plasma-nm-openconnect | updates | name | |
| efitools | efitools exists in fedora | | platform | Secure Boot tooling; Apple Silicon has no UEFI Secure Boot (boot policy is set by macOS). |
| sbsigntools | sbsigntools exists in fedora, updates | | platform | Secure Boot tooling. |
| sbctl | none | | platform | Secure Boot tooling; not in Fedora either. |
| tcpdump | tcpdump | Minimal | Minimal | |
| usbutils | usbutils | Minimal | Minimal | |
| cdrtools | wodim, genisoimage, icedax (cdrkit) | fedora | name | Fedora ships cdrkit instead of cdrtools. |
| libisoburn | xorriso (requires libisoburn) | fedora | name | |
| cdrdao | cdrdao | fedora | name | |
| libburn | cdrskin (requires libburn) | fedora | name | |
| dvd+rw-tools | dvd+rw-tools | fedora | name | |
| ccd2iso | ccd2iso | fedora | name | |
| sox | sox | fedora | name | |
| libcdio | libcdio | updates | name | |
| audiocd-kio | audiocd-kio | updates | name | Also in @kde-desktop. |
| k3b | k3b | updates | name | Also in @kde-media. |
| libdvdread | libdvdread | fedora | name | |
| libdvdcss | none | | not in Fedora | RPM Fusion free-tainted: libdvdcss 1.5.0 (aarch64). |
| libdvdnav | libdvdnav | fedora | name | |
| libaacs | none | | not in Fedora | RPM Fusion free: libaacs 0.12.0 and libbdplus 0.2.0 (aarch64). |
| libbluray | libbluray | fedora | name | |
| wget | wget2-wget | Minimal | Minimal | Fedora's wget is wget2. |
| qt6-multimedia-ffmpeg | qt6-qtmultimedia | updates | name | Fedora builds the FFmpeg backend against ffmpeg-free. |
| jack2 | pipewire-jack-audio-connection-kit (Minimal); jack-audio-connection-kit exists in fedora | Minimal | platform | Fedora uses pipewire-jack for the JACK API, and the Asahi audio stack needs PipeWire; JACK2 would replace it. |
| noto-fonts-emoji | google-noto-color-emoji-fonts | fedora | name | |
| cronie | cronie | Minimal | Minimal | |
| tesseract-data-eng | tesseract-langpack-eng | fedora | name | |

### Added by resolve_host_settings for nb

| Arch package | Fedora counterpart(s) | Repo | Status | Note |
|---|---|---|---|---|
| mesa (GPU=amdgpu) | mesa-dri-drivers | Minimal (updates) | Minimal | Asahi GPU driver (asahi) is upstream Mesa. |
| tlp (POWER=tlp) | tuned + tuned-ppd; tlp exists in fedora, updates | updates | platform | tlp conflicts with the KDE default: powerdevil recommends ppd-service, which resolves to tuned-ppd on Fedora 45. |
| chrony (TIMESYNC=chrony) | chrony | Minimal | Minimal | chronyd is Fedora's default. |
| python-paramiko (local package cache) | python3-paramiko | updates | name | Kept from the Arch profile. |

### GAMING_PKGS (GAMING=1)

| Arch package | Fedora counterpart(s) | Repo | Status | Note |
|---|---|---|---|---|
| gamescope | gamescope | updates | gaming | |
| gamemode | gamemode | fedora | gaming | |
| lib32-gamemode | none | | gaming | lib32/multilib, no 32-bit userland on aarch64. |
| mangohud | mangohud | fedora | gaming | |
| lib32-mangohud | none | | gaming | lib32/multilib. |
| ntsync-autoload | none | | gaming | Arch helper; ntsync.ko ships in the Asahi kernel modules (kernel-16k-modules-core). |
| vulkan-tools | vulkan-tools | updates | gaming | It comes anyway as a dependency of kinfocenter (on Arch too). |
| xorg-fonts-misc | xorg-x11-fonts-misc | fedora | gaming | |

### MATTHIAS_PKGS (EXTRA_PKGS of nb)

| Arch package | Fedora counterpart(s) | Repo | Status | Note |
|---|---|---|---|---|
| jq | jq | Minimal | Minimal | |
| nmap | nmap | fedora | name | |
| iw | iw | Minimal | Minimal | |
| python-yaml | python3-pyyaml | Minimal | Minimal | |
| arch-audit | none | | platform | Arch specific; Fedora: `dnf advisory list`. |
| bpf | bpftool | fedora | name | |
| ethtool | ethtool | Minimal | Minimal | |
| lynis | lynis | fedora | name | |
| code | none | | not in Fedora | Arch code is the Code - OSS build. Flathub: com.visualstudio.code-oss (Code - OSS, aarch64 yes), com.vscodium.codium (aarch64 yes), com.visualstudio.code (Microsoft build, aarch64 yes). Vendor repo: packages.microsoft.com/yumrepos/vscode has aarch64 RPMs (Microsoft build). |
| arduino-cli | none | | not in Fedora | Not in Fedora, RPM Fusion or Flathub. Upstream release has a Linux_ARM64 tarball. COPR: personal projects only (for example ilyaas/arduino-cli with fedora-45-aarch64). |
| python-pyserial | python3-pyserial | fedora | name | |
| rpi-imager | rpi-imager | fedora | name | Also Flathub org.raspberrypi.rpi-imager (aarch64). |
| libinput-tools | libinput-utils | updates | name | |
| btrfs-progs | btrfs-progs | Minimal | Minimal | |
| vice | none | | not in Fedora | RPM Fusion nonfree: vice 3.10 (aarch64). Flathub: net.sf.VICE (aarch64 yes). |
| prismlauncher | none | | not in Fedora | Not in Fedora or RPM Fusion. Flathub: org.prismlauncher.PrismLauncher (aarch64 yes). Upstream: aarch64 AppImage and portable tarball. COPR: personal projects only. |
| unrar | unrar (wrapper for unrar-free) and unar | fedora | name | Arch unrar is the non-free RARLAB tool; RPM Fusion nonfree has it as unrar 7.2.7 (aarch64), with the same package name. unar also extracts RAR including RAR5. |
| unzip | unzip | Minimal | Minimal | |
| iperf3 | iperf3 | updates | name | |
| bind | bind-utils | Minimal | Minimal | dig, host, nslookup. |
| openbsd-netcat | netcat | fedora | name | Minimal has nmap-ncat; both resolve together. |
| ioping | ioping | fedora | name | |
| gptfdisk | gdisk | fedora | name | |
| discord | none | | not in Fedora | Discord has no aarch64 build: Flathub com.discordapp.Discord is x86_64 only. Third-party clients on Flathub with aarch64 exist (for example dev.vencord.Vesktop); they are not the Discord client. Web client. |
| pdftk | pdftk-java | fedora | name | |
| fastfetch | fastfetch | fedora | name | |
| dialog | dialog | fedora | name | |
| pkgfile | PackageKit-command-not-found | updates | platform | pacman file database tool. PackageKit-command-not-found (default in @kde-desktop) does the job on Fedora. Whether the Oh My Zsh command-not-found plugin picks it up was not tested. |
| wl-clipboard | wl-clipboard | fedora | name | |
| alligator | alligator | updates | name | |
| angelfish | angelfish | updates | name | |
| falkon | falkon | updates | name | |
| kdenetwork-filesharing | kdenetwork-filesharing | updates | name | Also in @kde-desktop. |
| kget | kget | updates | name | |
| kio-extras | kio-extras | updates | name | |
| kio-gdrive | kio-gdrive | updates | name | Also in @kde-desktop. |
| kio-zeroconf | kdnssd | updates | name | Fedora's kdnssd ships the zeroconf KIO worker (kf6/kio/zeroconf.so). |
| konqueror | konqueror | updates | name | |
| konversation | konversation | updates | name | |
| krdc | krdc | updates | name | Also in @kde-apps. |
| krfb | krfb | updates | name | Also in @kde-desktop. |
| ktorrent | ktorrent | updates | name | Also in @kde-apps. |
| neochat | neochat | updates | name | Also in @kde-apps. |
| tokodon | tokodon | updates | name | |
| jdk-openjdk | java-latest-openjdk, java-latest-openjdk-devel (27) | updates | name | Arch jdk-openjdk is the full JDK; -devel brings javac. |

### EXTRA_PKGS of nb beyond MATTHIAS_PKGS

| Arch package | Fedora counterpart(s) | Repo | Status | Note |
|---|---|---|---|---|
| lib32-mesa | none | | gaming | lib32/multilib. |
| vulkan-radeon | mesa-vulkan-drivers (Honeykrisp) | updates | platform | AMD driver; the Asahi Vulkan driver in mesa-vulkan-drivers is installed by name instead. |
| lib32-vulkan-radeon | none | | gaming | lib32/multilib, AMD driver. |

### MATTHIAS_AUR_PKGS (and the AUR helper)

| Arch package | Fedora counterpart(s) | Repo | Status | Note |
|---|---|---|---|---|
| Printer driver from AUR | none | | not in Fedora | Vendor driver only, with x86 binaries (not checked again here). Possible: driverless printing via @printing (cups, cups-browsed, nss-mdns) if the printer offers IPP/AirPrint; not verified. |
| plymouth-theme-arch-os | none | | not in Fedora | Arch branding from the AUR, nowhere else. The Mac uses the custom asahi-passphrase theme after configure-system. |
| ttf-meslo-nerd-font-powerlevel10k | ttf-meslo-nerd-font-powerlevel10k | copr:mschabhuettl/ttf-meslo-nerd-font-powerlevel10k | own fonts | Installed and MesloLGS NF family verified. |
| zsh-theme-powerlevel10k-git | none | | not in Fedora | Not in Fedora or RPM Fusion; setup-zsh.sh clones upstream powerlevel10k into Oh My Zsh custom/themes. |
| arduino-ide-bin | none | | not in Fedora | IDE 2 has no aarch64 build: Flathub cc.arduino.IDE2 is x86_64 only, upstream only Linux_64bit (x86_64). Flathub cc.arduino.arduinoide (the old IDE 1.8, aarch64 yes). |
| cc65-git | cc65 | fedora | name | Release build instead of git. |
| code-features | none | | not in Fedora | Patch for Arch's code package; nowhere else. The Flathub Microsoft build already has these features. |
| code-marketplace | none | | not in Fedora | Same; the Flathub Microsoft build uses the Microsoft marketplace. |
| orca-slicer-bin | none | | not in Fedora | Not in Fedora or RPM Fusion. Flathub: com.orcaslicer.OrcaSlicer (aarch64 yes). Upstream: aarch64 AppImage and flatpak bundle. COPR: personal projects only. |
| ventoy-bin | none | | not in Fedora | Not in Fedora, RPM Fusion or Flathub. Upstream ventoy-linux.tar.gz contains aarch64 tools (tool/aarch64). COPR: personal projects only (for example karlisk/ventoy with fedora-45-aarch64). |
| yay | none | | platform | AUR helper. |

The additional package `ttf-ms-win11-auto` is outside the 171 profile rows and is
installed from `copr:mschabhuettl/ttf-ms-win11-auto`. It downloads about 450 MiB
from Microsoft and checks each font with SHA-256; no Microsoft fonts are bundled.
Installation accepts Microsoft's licence terms: use requires a valid Windows
licence and permitted use, and redistribution is not allowed. If the files are
missing after the installation, `configure-system` stops. See the
[install guide](install-guide.md#4-configure) for checks.

| Additional package | Repo | Status |
|---|---|---|
| ttf-ms-win11-auto | copr:mschabhuettl/ttf-ms-win11-auto | own fonts, installed; `configure-system` stops without Calibri and Segoe UI |

Counts over the 171 rows above (amd-ucode and yay included): name 77, group 10, Minimal 38,
platform 17, gaming 10, own fonts 1, not in Fedora 18. The Fedora list has a different
number of lines because the KDE meta packages map to groups plus their missing members and
some Arch packages share one Fedora name or need several.

## Members of the Arch meta packages

The Fedora name follows in brackets where it differs. "name" members are lines in
configure/packages.txt, "group" members come with the groups or as their dependencies;
all of them are in the dry-run transaction.

| Arch meta | name | group | Minimal | Not installed |
|---|---|---|---|---|
| base | | gettext | bash bzip2 coreutils file filesystem findutils gawk gcc-libs (libgcc) glibc grep gzip iproute2 (iproute) iputils pciutils procps-ng psmisc sed shadow (shadow-utils) systemd tar util-linux xz | archlinux-keyring, pacman (platform); licenses (Arch license files; Fedora packages carry their own); systemd-sysvcompat (Fedora's systemd has the sysvinit links) |
| base-devel | autoconf automake bison debugedit fakeroot flex gcc groff libtool make patch texinfo | binutils gettext m4 | file findutils gawk grep gzip pkgconf sed sudo which | archlinux-keyring, pacman (platform) |
| plasma-meta | breeze-gtk kup (kup-backup) oxygen (plasma-oxygen) oxygen-sounds plasma-firewall (plasma-firewall-firewalld) | aurorae bluedevil breeze (plasma-breeze) discover (plasma-discover) drkonqi (plasma-drkonqi) flatpak-kcm kactivitymanagerd kde-cli-tools kde-gtk-config kdecoration kdeplasma-addons kglobalacceld kinfocenter kmenuedit knighttime kpipewire krdp kscreen kscreenlocker ksshaskpass ksystemstats kwallet-pam (pam-kwallet) kwayland kwin kwrited layer-shell-qt libkscreen libksysguard libplasma milou (plasma-milou) ocean-sound-theme plasma-activities plasma-activities-stats plasma-browser-integration plasma-desktop plasma-disks plasma-integration plasma-keyboard plasma-login-manager plasma-nm plasma-pa plasma-systemmonitor plasma-thunderbolt plasma-vault plasma-welcome plasma-workspace polkit-kde-agent (polkit-kde) powerdevil print-manager (plasma-print-manager) spectacle systemsettings (plasma-systemsettings) union (plasma-union) xdg-desktop-portal-kde | | |
| kde-graphics-meta | arianna kcolorchooser kgraphviewer kimagemapeditor koko kruler skanlite svgpart | gwenview kamera kdegraphics-thumbnailers kolourpaint okular | | |
| kde-multimedia-meta | audex audiocd-kio audiotube juk k3b kasts kdenlive kmix kwave plasmatube | dragon elisa (elisa-player) ffmpegthumbs kamoso | | |
| kde-sdk-meta | kde-dev-utils kirigami-gallery lokalize massif-visualizer poxml umbrello | dolphin-plugins kapptemplate kcachegrind kde-dev-scripts kdesdk-kio (kdesdk-kioslaves) kdesdk-thumbnailers kompare | | |
| kde-system-meta | kcron ksystemlog | dolphin kde-inotify-survey khelpcenter kio-admin kjournald partitionmanager (kde-partitionmanager) | | |
| kde-utilities-meta | francis isoimagewriter kalk kalm kbackup kclock kdf keepsecret keysmith kgpg kongress krecorder kteatime ktimer ktrip kweather markdownpart sweeper yakuake | ark filelight kate kcalc kcharselect kdebugsettings kdialog keditbookmarks kfind konsole kwalletmanager (kwalletmanager5) qrca skanpage | | telly-skout: not in Fedora or RPM Fusion; Flathub org.kde.telly-skout (aarch64 yes) |

Fedora also has a package named kwalletmanager; it is the old KDE 4 tool (15.04), not the
counterpart. kde-network-meta is not installed on Arch either (it requires kdeconnect); its
other applications are listed by name in MATTHIAS_PKGS.

## Not installed, and where it exists instead

Only the packages with reason "not in Fedora", with every source that has them for
aarch64. The Mac uses Fedora and Asahi repositories plus the two own font COPRs;
no RPM Fusion or Flathub is enabled. Nothing from the sources in this table is
installed, except the Powerlevel10k source checkout described below.

| Arch package | RPM Fusion (45 aarch64) | Flathub (aarch64) | Elsewhere |
|---|---|---|---|
| libdvdcss | free-tainted: libdvdcss 1.5.0 | | |
| libaacs | free: libaacs 0.12.0 (libbdplus 0.2.0 too) | | |
| unrar (RARLAB) | nonfree: unrar 7.2.7 | | Fedora unrar (unrar-free wrapper) and unar are installed |
| vice | nonfree: vice 3.10 | net.sf.VICE | |
| code | | com.visualstudio.code-oss, com.vscodium.codium, com.visualstudio.code | Microsoft repo packages.microsoft.com/yumrepos/vscode (aarch64) |
| prismlauncher | | org.prismlauncher.PrismLauncher | upstream aarch64 AppImage, personal COPRs |
| orca-slicer-bin | | com.orcaslicer.OrcaSlicer | upstream aarch64 AppImage, personal COPRs |
| arduino-ide-bin | | IDE 2: no (x86_64 only); IDE 1.8: cc.arduino.arduinoide | |
| arduino-cli | | | upstream Linux_ARM64 tarball, personal COPRs |
| telly-skout | | org.kde.telly-skout | |
| ventoy-bin | | | upstream tarball with aarch64 tools, personal COPRs |
| zsh-completions | | | upstream git, personal COPR |
| zsh-theme-powerlevel10k-git | | | upstream git (setup-zsh.sh) |
| scrcpy | | no | nowhere for aarch64 (upstream binaries x86_64 only); build from source |
| discord | | no (x86_64 only) | nowhere for aarch64; web client |
| Printer driver from AUR | | | vendor, x86 only |
| networkmanager-vpnc | | | nowhere for Fedora 45 (retired, obsoleted by NetworkManager) |
| plymouth-theme-arch-os, code-features, code-marketplace | | | nowhere (Arch specific) |

RPM Fusion also has vlc-plugins-freeworld and libavcodec-freeworld (full codec sets for vlc
and libavcodec-free); they are not Arch packages.

## Fedora brings it, Arch has it too

Things from the Fedora groups or the Minimal image that look like Fedora extras but are on
my Arch notebook as well, so they stay. Proof: the dependency chain on Arch.

| Fedora package(s) | From | Arch package and chain |
|---|---|---|
| plasma-welcome | @kde-desktop | plasma-welcome, member of plasma-meta |
| ModemManager | @kde-desktop dependency (ModemManager-glib in Minimal) | modemmanager <- modemmanager-qt <- plasma-nm <- plasma-meta |
| NetworkManager-wwan | groups | networkmanager depends on libmm-glib and has WWAN built in |
| akonadi-server, akonadi-contacts | @kde-desktop, kgpg | akonadi <- akonadi-contacts <- kgpg <- kde-utilities-meta |
| lm_sensors | dependency | lm_sensors <- mesa |
| smartmontools | Minimal | smartmontools <- plasma-disks <- plasma-meta |
| mdadm | Minimal | mdadm <- libblockdev-mdraid <- udisks2 <- fwupd |
| pcsc-lite | Minimal | pcsclite <- keepassxc |
| tpm2-tss | Minimal | tpm2-tss <- fwupd |
| intel-gpu-firmware, iwlwifi-dvm-firmware, iwlwifi-mvm-firmware, iwlwifi-mld-firmware, iwlegacy-firmware, iwlbluetooth-firmware | @hardware-support, Minimal | linux-firmware-intel <- linux-firmware (it holds i915 and all iwlwifi files, 3945 and 4965 included) |
| nvidia-gpu-firmware | @hardware-support | linux-firmware-nvidia <- linux-firmware |
| amd-gpu-firmware | @hardware-support | linux-firmware-amdgpu <- linux-firmware |
| vulkan-tools | dependency of kinfocenter | vulkan-tools <- kinfocenter <- plasma-meta |

## Excluded: Fedora brings it, Arch does not

The lines starting with - in configure/packages.txt. For each one: none of the nb lists
names it, it is not a member of plasma-meta or the kde-*-meta packages, and it is not a hard
dependency of any nb package (dependency closure over core, extra and multilib).

| Excluded | Brought by | Proof on Arch |
|---|---|---|
| kmahjongg, kmines, kpat | @kde-apps (default) | KDE games: kde-games-meta is not installed; not in the closure. |
| open-vm-tools, open-vm-tools-desktop, qemu-guest-agent, spice-vdagent, hyperv* | @guest-desktop-agents (mandatory, required group of the environment) | Guest tools for virtual machines; not in the closure. |
| kde-connect | @kde-desktop (default) | kdeconnect is not in the closure; the profile leaves out kde-network-meta because that requires it. |
| akregator, kaddressbook, kleopatra, kmail, kontact, korganizer | @kde-pim (default group of the environment) | kde-pim-meta is not installed; none of them in the closure. Arch has only akonadi and akonadi-contacts (through kgpg), which stay. |
| digikam | @kde-media (default) | Not in the closure (Arch kde-graphics-meta does not have it). |
| kdevelop | @kde-software-development (default) | Not in the closure (Arch kde-sdk-meta does not have it). |
| toolbox | @kde-desktop (default) | Not in the closure (no toolbox or podman on Arch nb). |
| abrt* | @kde-desktop (abrt-desktop, default) | Fedora's crash reporter; not in the closure. |
| ibus-anthy, ibus-chewing, ibus-hangul, ibus-libpinyin, ibus-m17n, ibus-table-chinese-cangjie, ibus-typing-booster | @input-methods (default) | No ibus at all in the closure. Only the engines are excluded; the ibus framework (ibus, ibus-libs, ibus-gtk2/3/4, ibus-panel, ibus-setup) stays, plasma-desktop requires ibus-libs. |

Proof that only these go: a dry run of the same install line without the exclusion lines
installs 2022 packages, the one with them 1749. The 273 that disappear are the excluded
packages and what only they pull: the KDE PIM libraries (kmail-libs, messagelib,
kdepim-runtime, kdepim-addons, ...), KDE Connect's kdeconnectd and libraries, podman and
the container stack (toolbox), clang tools, meson and heaptrack (kdevelop), the GIS and
image libraries (digikam), libreport (abrt) and the input method data (anthy, libpinyin,
m17n). Matching them against the Arch closure by name finds only libraries: cairomm1.16,
glibmm2.68, pangomm2.48 and libsigc++30 are other API versions than the Arch packages of
those names (Fedora's cairomm and libsigc++20 stay), and hdf5, lensfun, libaec, libnet,
portaudio, protobuf3 and the composefs tools (composefs-libs is in Minimal) are libraries
that Arch pulls for other packages; on Fedora nothing that stays needs them. The only group
members among the 273 are the excluded ones and two optional group members that came as
dependencies (ibus-table, gdouros-symbola-fonts). Nothing appears only with the exclusions.
Listed by name because they would otherwise go with the exclusions: gnupg2-scdaemon and
gnupg2-smime, which only kleopatra pulled (Arch gnupg includes scdaemon and gpgsm), and gdb,
whose full build only kdevelop and abrt pulled (Arch debugedit requires gdb).

Further Fedora extras that Arch nb does not have stay installed for now, because no
exclusion was decided for them: krusader and kmouth (@kde-apps), cmake
(@kde-software-development), the NetworkManager VPN plugins for L2TP, Libreswan, OpenVPN and
PPTP with their plasma-nm parts, firewall-config, colord-kde, xwaylandvideobridge,
plasma-setup, PackageKit, qcom-firmware and the ibus framework.

## Services enabled in the Arch reference configuration

| Arch service | Fedora |
|---|---|
| sshd.service | openssh-server is in Minimal; configure-system enables sshd. |
| NetworkManager.service | Enabled by the Fedora presets. |
| fstrim.timer | Enabled by the Fedora presets. |
| paccache.timer | Not used (dnf). |
| avahi-daemon.service | avahi is in Minimal; nss-mdns adds mdns_minimal to nsswitch.conf at install. |
| cups.service | cups from @printing (socket activated). |
| bluetooth.service | bluez, enabled by the presets. |
| firewalld.service | In Minimal, enabled. |
| plasmalogin.service | plasma-login-manager from @kde-desktop. |
| systemd-boot-update.service | Not used (m1n1, U-Boot, GRUB on Asahi). |
| reflector.service/.timer | Not used. |
| pkgfile-update.timer | Not used (PackageKit-command-not-found). |
| systemd-resolved disabled | Fedora uses systemd-resolved by default (in Minimal); it stays enabled. |
| chronyd.service (systemd-timesyncd disabled) | chrony is Fedora's default. |
| tlp.service, rfkill masked | Replaced by tuned.service with tuned-ppd. |

Presets for desktop services come from redhat-systemd-presets-desktop, which the KDE
release identity requires (see "Release identity" below).

## KDE image beyond Minimal

### Group multimedia (required group of kde-desktop-environment)

| Package | Type | In Minimal | Repo |
|---|---|---|---|
| PackageKit-gstreamer-plugin | mandatory | no | updates |
| alsa-ucm | mandatory | yes | Minimal |
| alsa-utils | mandatory | no | fedora |
| gstreamer1-plugin-dav1d | mandatory | no | updates |
| gstreamer1-plugin-libav | mandatory | no | updates |
| gstreamer1-plugin-openh264 | mandatory | no | updates |
| gstreamer1-plugins-bad-free | mandatory | no | updates |
| gstreamer1-plugins-good | mandatory | no | updates |
| gstreamer1-plugins-ugly-free | mandatory | no | updates |
| pipewire-alsa | mandatory | yes | Minimal |
| pipewire-config-raop | mandatory | no | updates |
| pipewire-gstreamer | mandatory | no | updates |
| pipewire-pulseaudio | mandatory | yes | Minimal |
| pipewire-utils | mandatory | no | updates |
| wireplumber | mandatory | yes | Minimal |
| gstreamer-plugins-espeak | conditional | no | fedora |

The group has no default or optional packages on Fedora 45.

### Group x86-emulation (default group of kde-desktop-environment)

| Package | Type | In Minimal | Repo |
|---|---|---|---|
| binfmt-dispatcher | mandatory | no | fedora |

It has no default or optional packages. binfmt-dispatcher only requires systemd and polkit
and recommends zenity and xdg-terminal-exec; it does not pull fex-emu or muvm (they are not
in the resolved transaction). It offers to install FEX when an x86 binary is started.

### Additional explicit KDE image packages

These entries in `configure/packages.txt` supplement the group selection.

| Package | Purpose | Installed |
|---|---|---|
| fuse | FUSE 2 compatibility for user-space file systems | yes |
| kde-l10n | KDE translation files | yes |
| mediawriter | Fedora Media Writer for installation media | yes |

### Asahi-specific and hardware-related packages

| Package | In Minimal | Repo | What it does | Installed | Reason |
|---|---|---|---|---|---|
| asahi-audio | yes | Minimal (fedora) | PipeWire DSP profiles for the Apple speakers | yes | Already there, needed for safe speaker use. |
| speakersafetyd | yes | Minimal (fedora) | Speaker protection daemon | yes | Already there, required for the speakers. |
| bankstown-lv2 (Fedora name lv2-bankstown) | yes | Minimal (fedora) | LV2 bass enhancement used by asahi-audio | yes | Already there. |
| pipewire | yes | Minimal (updates) | Audio/video server | yes | Already there. |
| wireplumber | yes | Minimal (updates) | PipeWire session manager | yes | Already there. |
| pipewire-pulseaudio | yes | Minimal (updates) | PulseAudio API on PipeWire | yes | Already there. |
| alsa-ucm-asahi | yes | Minimal (fedora) | ALSA UCM configs for Apple machines | yes | Already there. |
| mesa-dri-drivers | yes | Minimal (updates) | OpenGL driver (asahi) | yes | Already there. |
| mesa-vulkan-drivers | no | updates | Vulkan driver (Honeykrisp) | yes | KDE image package, the Vulkan driver the desktop uses. |
| libcamera | yes | Minimal (updates) | Camera stack | yes | Already there. |
| pipewire-plugin-libcamera | yes | Minimal (updates) | Webcam through PipeWire | yes | Already there. |
| widevine-installer | no | fedora | Installs the Widevine CDM for aarch64 browsers | yes | Required by asahi-platform-metapackage-core when firefox is installed; comes automatically. |
| fex-emu | no | fedora | x86/x86-64 user mode emulator | no | Not an Arch package and not pulled by the KDE groups; it pulls asahi-platform-metapackage-fex with muvm and an x86 rootfs (needed for x86-only programs such as Steam or Discord). |
| muvm | no | updates | Runs programs in a microVM with 4K pages (for FEX) | no | Comes with fex-emu. |
| steam | no | copr:@asahi/steam | Steam launcher via FEX and muvm | no | Gaming; Arch nb had no Steam package either. |
| openh264 | no | fedora-cisco-openh264 | Cisco H.264 codec library | yes | KDE image installs it at first boot; repo already enabled. |
| mozilla-openh264 | no | fedora-cisco-openh264 | H.264 plugin for Firefox | yes | Same. |
| gstreamer1-plugin-openh264 | no | updates | GStreamer H.264 via openh264 | yes | Mandatory in @multimedia. |
| ffmpeg-free | no | updates | FFmpeg with patent-free codecs | yes | Pulled by the KDE set (libavcodec-free already in Minimal). |
| libavcodec-freeworld | no | rpmfusion-free-updates | Full codec set for libavcodec-free | no | RPM Fusion, not an Arch package (H.265 etc.). |
| tuned | no | updates | Tuning daemon | yes | Pulled by tuned-ppd. |
| tuned-ppd | no | updates | power-profiles-daemon API on tuned | yes | Chosen by dnf for powerdevil's Recommends: ppd-service on Fedora 45. |
| power-profiles-daemon | no | fedora | Power profiles daemon | no | Conflicts with tuned-ppd (both provide ppd-service); not pulled. |
| asahi-nvram | no | fedora | Read/write Apple NVRAM variables | yes | Asked for by the owner. configure-system installs it and writes the one variable BootPreference with it (configure/boot-preference.sh). |
| asahi-bless | no | fedora | Select the boot volume from Linux | no | Not an Arch package (dual boot helper). |
| asahi-btsync | no | fedora | Copy Bluetooth pairing keys from macOS | no | Not an Arch package (dual boot helper, needs the macOS volume). |
| asahi-wifisync | no | fedora | Copy Wi-Fi passwords from macOS | no | Not an Arch package (dual boot helper, needs the macOS volume). |
| plymouth-system-theme | no | fedora | Selects the default boot splash; plymouth(system-theme) is provided by plymouth-theme-spinner | yes | KDE image package (brings spinner, two-step, label). |
| asahi-plymouth (Fedora name plymouth-theme-asahi) | no | fedora | Asahi boot splash theme | yes | boot-screen graphical installs plymouth-theme-asahi for its logo and selects the custom asahi-passphrase theme. |
| plymouth-plugin-two-step | no | fedora | Plymouth plugin | yes | Comes with plymouth-system-theme. |
| plymouth-plugin-label | no | fedora | Plymouth text plugin | yes | Comes with plymouth-system-theme. |
| plymouth-plugin-script | no | fedora | Plymouth script plugin | no | Only needed by script based themes. |
| kmscon | yes | Minimal (updates) | KMS console replacing the VT | yes | Already there. |
| zsh | no | fedora | Z shell | yes | From the Arch profile. |
| git | no | updates | Version control | yes | From the Arch profile (also in @development-tools, not selected). |
| asahi-platform-metapackage-desktop | no | copr:@asahi/fedora-remix-scripts | Recommends asahi-battery (charge limit) and mesa-libOpenCL | yes | Listed explicitly: Minimal's asahi-platform-metapackage 0-29 only triggers on fedora-release-kde, the 45-0.17 release provides fedora-release-kde-desktop; 0-30 triggers on it. |

Power management on Fedora 45 KDE: tuned with tuned-ppd. powerdevil recommends
ppd-service; tuned-ppd and power-profiles-daemon both provide it and conflict, and the dry
run selects tuned 2.29.0 and tuned-ppd 2.29.0 (updates). power-profiles-daemon is not
installed.

### Release identity

The KDE image runs fedora-asahi-remix-release-kde-desktop with
fedora-asahi-remix-release-identity-kde-desktop. The list installs
fedora-asahi-remix-release-kde-desktop, but Minimal's fedora-asahi-remix-release-identity-basic
stays, because the identities conflict. To match the KDE image run afterwards:
`dnf swap fedora-asahi-remix-release-identity-basic fedora-asahi-remix-release-identity-kde-desktop`
(configure-system does that; it adds redhat-systemd-presets-desktop and asahi-battery).

