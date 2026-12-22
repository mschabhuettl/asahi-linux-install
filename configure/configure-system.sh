#!/bin/bash
# Configure the installed system: packages, services, settings and the shell
# of the user. Run it once after the first login, with a network connection:
#
#   sudo configure-system
#
# Every error stops the run. It can be started again.
set -euo pipefail

share=/usr/local/share/asahi-linux-install
# shellcheck source=/dev/null
. "$share/settings.env"
conf=$share/configure
# shellcheck source=configure/kernel-args.sh
. "$conf/kernel-args.sh"

die() {
    echo "configure-system: $*" >&2
    exit 1
}

step() {
    echo
    echo "==> $*"
}

[ "$(id -u)" = 0 ] || die "run as root: sudo configure-system"
id "$USERNAME" > /dev/null 2>&1 || die "the user $USERNAME does not exist"
# An interrupted switch away from resolved leaves the system without name resolution.
if ! systemctl -q is-active systemd-resolved.service &&
    { [ ! -e /etc/resolv.conf ] ||
      [[ $(readlink -f /etc/resolv.conf) == /run/systemd/resolve/stub-resolv.conf ||
         $(readlink -f /etc/resolv.conf) == /run/systemd/resolve/resolv.conf ]]; }; then
    die "the switch away from systemd-resolved was interrupted. Finish it with: sudo rm -f /etc/resolv.conf && sudo nmcli general reload dns-full"
fi
curl -fsS --max-time 30 -o /dev/null https://mirrors.fedoraproject.org/ ||
    die "no network. Connect first, for example: nmcli device wifi connect <name> --ask"

# The questions come first, the rest runs without anybody watching.
if [ "$(passwd -S root | cut -d' ' -f2)" != P ]; then
    step "Password of root"
    IFS= read -r -s -p "New password for root: " root_pass || die "no password"
    echo
    IFS= read -r -s -p "Repeat the password: " again || die "no password"
    echo
    [ -n "$root_pass" ] || die "empty password"
    [ "$root_pass" = "$again" ] || die "the passwords do not match"
    printf 'root:%s\n' "$root_pass" | chpasswd
    unset root_pass again
fi
author_name=
author_email=
if [ -f "/home/$USERNAME/.config/git/config" ]; then
    author_name=$(git config --file "/home/$USERNAME/.config/git/config" --get user.name) ||
        [ $? = 1 ] || die "cannot read the Git configuration of $USERNAME"
    author_email=$(git config --file "/home/$USERNAME/.config/git/config" --get user.email) ||
        [ $? = 1 ] || die "cannot read the Git configuration of $USERNAME"
fi
if [ -z "$author_name" ] || [ -z "$author_email" ]; then
    step "Git identity of $USERNAME"
    if [ -z "$author_name" ]; then
        read -r -p "Git commit author name for $USERNAME (Enter to configure later): " author_name ||
            die "no answer"
    fi
    if [ -n "$author_name" ] && [ -z "$author_email" ]; then
        read -r -p "Git commit email (Enter to skip both): " author_email || die "no answer"
    fi
else
    author_name=
    author_email=
fi

step "Font repositories"
enabled_repos=$(dnf -q repolist --enabled) || die "cannot list enabled repositories"
for project in "${COPR_PROJECTS[@]}"; do
    repo_id="copr:copr.fedorainfracloud.org:${project/\//:}"
    if ! awk '{print $1}' <<< "$enabled_repos" | grep -Fx "$repo_id" > /dev/null; then
        dnf -y copr enable "$project"
    fi
done

step "Checking the package list"
mapfile -t packages < <(grep -v -e '^#' -e '^$' -e '^-' "$conf/packages.txt")
excluded=$(grep '^-' "$conf/packages.txt" | cut -c2- | paste -sd,)
names=()
for package in "${packages[@]}"; do
    [[ $package == @* ]] || names+=("$package")
done
available=$(dnf -q repoquery --qf '%{name}\n' "${names[@]}") || die "cannot query package repositories"
missing=$(comm -23 <(printf '%s\n' "${names[@]}" | sort -u) \
    <(printf '%s\n' "$available" | sort -u))
[ -z "$missing" ] || die "not in the repositories: ${missing//$'\n'/ }"

step "Host name, time zone, keyboard layout"
hostnamectl hostname "$HOSTNAME"
timedatectl set-timezone "$TIMEZONE"
# The console keymap is fixed in the image, the disk passphrase depends on it.
localectl --no-convert set-x11-keymap "$XKB_LAYOUT" "$XKB_MODEL" "$XKB_VARIANT"

step "Packages"
# The image names the subvolume twice in the file that new kernels read.
# Before the upgrade, which installs a kernel.
sed -i -E 's/(rootflags=subvol=root) +rootflags=subvol=root/\1/' /etc/kernel/cmdline
dnf -y upgrade --refresh
dnf -y install --exclude="$excluded" "${packages[@]}"
# The desktop group brings its own first run wizard, which logs itself in
# before the login screen to create a user. The user exists: mark it as done.
touch /etc/plasma-setup-done
rm -f /etc/plasmalogin.conf.d/99-plasma-setup.conf
# Parts of Minimal that my Arch system does not have and nothing here needs:
# fingerprint reader, TPM tools, Kerberos cache, multipath, Broadcom b43.
mapfile -t unused < <(rpm -q --qf '%{name}\n' fprintd fprintd-pam libfprint tpm2-tools sssd-kcm \
    device-mapper-multipath b43-openfwwf b43-fwcutter | grep -v ' ' || true)
[ "${#unused[@]}" = 0 ] || dnf -y remove "${unused[@]}"
# dnf can leave a listed package out without an error.
installed=$(rpm -q "${names[@]}" 2>&1) || die "after the installation: ${installed//$'\n'/, }"

step "Fonts"
fc-list : family | grep -Fxc 'MesloLGS NF' > /dev/null || die "MesloLGS NF is missing"
# The package ttf-ms-win11-auto fetches its fonts from Microsoft while it is installed.
for family in Calibri 'Segoe UI'; do
    fc-list : family | tr ',' '\n' | grep -Fx "$family" > /dev/null ||
        die "the Microsoft font $family is missing. See: journalctl -u ttf-ms-win11-auto"
done
# The official KDE image carries the KDE identity, which brings the desktop
# presets of the services.
if rpm -q fedora-asahi-remix-release-identity-basic > /dev/null; then
    dnf -y swap fedora-asahi-remix-release-identity-basic \
        fedora-asahi-remix-release-identity-kde-desktop
fi

step "NVRAM"
bash "$conf/boot-preference.sh"

step "System settings"
if ! grep -q '^XDG_CONFIG_HOME' /etc/security/pam_env.conf; then
    cat >> /etc/security/pam_env.conf <<'VARS'
XDG_CONFIG_HOME  DEFAULT=@{HOME}/.config
XDG_CACHE_HOME   DEFAULT=@{HOME}/.cache
XDG_DATA_HOME    DEFAULT=@{HOME}/.local/share
XDG_STATE_HOME   DEFAULT=@{HOME}/.local/state
VARS
fi
# No IPv6, as on the other machines of this setup. Without -4 chronyd reports
# at every start that it cannot open its IPv6 socket.
# Boot entries written before this run can carry the subvolume twice. grubby
# removes one occurrence per call, so only the entries that have two are touched.
rootflags_count() {
    awk '/^args=/ {
        sub(/^args="/, ""); sub(/"$/, "")
        for (i=1; i<=NF; i++) if ($i == "rootflags=subvol=root") n++
    } END {print n+0}'
}
entries=$(grubby --info=ALL) || die "cannot list boot entries"
# By index: two entries can belong to the same kernel, and each counts for itself.
while read -r index; do
    info=$(grubby --info="$index") || die "cannot read the boot entry $index"
    if [ "$(rootflags_count <<< "$info")" -gt 1 ]; then
        grubby --update-kernel="$index" --remove-args=rootflags=subvol=root
        info=$(grubby --info="$index") || die "cannot read the boot entry $index"
    fi
    [ "$(rootflags_count <<< "$info")" = 1 ] ||
        die "the boot entry $index must name the root subvolume exactly once"
done < <(sed -n 's/^index=//p' <<< "$entries")
# No blinking cursor on the text consoles.
add_kernel_args ipv6.disable=1 vt.global_cursor_default=0
grep -q '^OPTIONS=.*-4' /etc/sysconfig/chronyd || sed -i 's/^OPTIONS="/OPTIONS="-4 /' /etc/sysconfig/chronyd
grep -q '^OPTIONS=.*-4' /etc/sysconfig/chronyd || die "no OPTIONS line in /etc/sysconfig/chronyd"
grep -q "^127\.0\.1\.1[[:space:]]" /etc/hosts || printf '127.0.1.1\t%s\n' "$HOSTNAME" >> /etc/hosts
# No access time updates on the file systems.
sed -i -E '/[[:space:]](btrfs|ext4|vfat)[[:space:]]/{/noatime/!s/^([^[:space:]]+[[:space:]]+[^[:space:]]+[[:space:]]+[^[:space:]]+[[:space:]]+)([^[:space:]]+)/\1\2,noatime/}' /etc/fstab
# Firewall: the public zone lets in ssh only, no mDNS.
[ "$(firewall-offline-cmd --get-default-zone)" = public ] || die "the default zone of the firewall is not public"
if firewall-offline-cmd --zone=public --query-service=mdns > /dev/null; then
    firewall-offline-cmd --zone=public --remove-service-from-zone=mdns
    ! systemctl -q is-active firewalld.service || firewall-cmd --reload
fi
# A copy of the LUKS header, as on Arch.
luks_uuid=$(sed -n 's/^luks-[^ ]* UUID=\([^ ]*\) .*/\1/p' /etc/crypttab)
[ -n "$luks_uuid" ] || die "no LUKS device in /etc/crypttab"
flags=$(cryptsetup luksDump "/dev/disk/by-uuid/$luks_uuid" | awk '/^Flags:/ {$1=""; print}')
for flag in allow-discards no-read-workqueue no-write-workqueue; do
    if [[ " $flags " != *" $flag "* ]]; then
        die "missing LUKS flag $flag. Store the flags with: sudo cryptsetup refresh --allow-discards --perf-no_read_workqueue --perf-no_write_workqueue --persistent luks-$luks_uuid"
    fi
done
check_backup() {
    cryptsetup luksDump "$1" > /dev/null || die "invalid LUKS header backup: $1"
    backup_uuid=$(cryptsetup luksUUID "$1") || die "cannot read the backup UUID"
    device_uuid=$(cryptsetup luksUUID "/dev/disk/by-uuid/$luks_uuid") || die "cannot read the device UUID"
    [ -n "$backup_uuid" ] && [ "$backup_uuid" = "$device_uuid" ] ||
        die "the LUKS header backup has a different or empty UUID"
}
backup=/root/luks-backups/luks-$luks_uuid.img
rm -f "$backup.tmp"
if [ ! -e "$backup" ]; then
    install -d -m 0700 /root/luks-backups
    (umask 077 && cryptsetup luksHeaderBackup "/dev/disk/by-uuid/$luks_uuid" \
        --header-backup-file "$backup.tmp")
    check_backup "$backup.tmp"
    # On disk before it gets its name: a power loss must not leave an empty backup.
    sync "$backup.tmp"
    mv "$backup.tmp" "$backup"
else
    check_backup "$backup"
fi

step "Services"
systemctl enable sshd.service NetworkManager.service fstrim.timer avahi-daemon.service \
    cups.service bluetooth.service firewalld.service chronyd.service
# Fedora enables these by itself, Arch does not. The packages stay, other
# packages need them.
for unit in ModemManager.service mdmonitor.service smartd.service lm_sensors.service pcscd.socket; do
    ! systemctl -q is-enabled "$unit" 2> /dev/null || systemctl disable --now "$unit"
done
# Name resolution by NetworkManager and glibc, without systemd-resolved.
if systemctl -q is-enabled systemd-resolved.service 2> /dev/null ||
    [ -L /etc/resolv.conf ] || [ ! -e /etc/resolv.conf ]; then
    # With its sockets: they would start resolved again on the next lookup, before
    # NetworkManager has written resolv.conf, and that lookup then hangs.
    systemctl disable --now systemd-resolved.service systemd-resolved-varlink.socket \
        systemd-resolved-monitor.socket
    rm -f /etc/resolv.conf
    # NetworkManager looks at the file again and writes it itself. Not a restart:
    # the connection stays up.
    nmcli general reload dns-full
    [ -s /etc/resolv.conf ] && [ ! -L /etc/resolv.conf ] ||
        die "NetworkManager did not write /etc/resolv.conf"
    getent ahosts mirrors.fedoraproject.org > /dev/null ||
        die "no name resolution without systemd-resolved"
fi

step "Shell and settings of $USERNAME"
# Without the XDG variables of root, which pam_env.conf gives to this very
# session when the command is started a second time.
as_user=(runuser -u "$USERNAME" -- env -u XDG_CONFIG_HOME -u XDG_CACHE_HOME -u XDG_DATA_HOME
    -u XDG_STATE_HOME -u XDG_RUNTIME_DIR HOME="/home/$USERNAME" USER="$USERNAME" LOGNAME="$USERNAME")
# dialout: serial ports.
usermod --shell /usr/bin/zsh --append --groups dialout "$USERNAME"
# Files that are there already stay as they are.
tar -C "$conf/home" -cf - . |
    "${as_user[@]}" tar -C "/home/$USERNAME" -xf - --no-same-owner --skip-old-files
"${as_user[@]}" LC_ALL="$LOCALE_LANG" xdg-user-dirs-update
if [ -n "$author_name" ] && [ -n "$author_email" ]; then
    # From the home: git stops in a directory the user cannot read, such as /root.
    (cd "/home/$USERNAME" &&
        "${as_user[@]}" XDG_CONFIG_HOME="/home/$USERNAME/.config" git config --global user.name "$author_name" &&
        "${as_user[@]}" XDG_CONFIG_HOME="/home/$USERNAME/.config" git config --global user.email "$author_email")
fi
(cd "/home/$USERNAME" && "${as_user[@]}" bash "$conf/setup-zsh.sh")

step "Boot screen"
# From the next boot on the logo with the passphrase entry. Back to the text
# prompt: sudo boot-screen text
bash "$conf/boot-screen.sh" graphical

# --force: also when another display manager holds display-manager.service.
systemctl enable --force plasmalogin.service
systemctl set-default graphical.target

step "Done. Restart into the graphical login: systemctl reboot"
echo "Copy the LUKS header backup in /root/luks-backups/ to encrypted storage off this machine."
echo "It unlocks the disk with the passphrase it was made with. Replace it after changing that passphrase."
