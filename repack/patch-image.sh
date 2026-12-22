#!/bin/bash
# Turn an unpacked Fedora Asahi Remix OS package into one that encrypts its
# root partition on the first boot.
#
#   boot.img  early cpio in front of the initramfs; kernel parameters in the boot entry
#   root.img  kernel parameters in /etc/kernel/cmdline and /etc/default/grub;
#             /etc/crypttab; console keymap; no initial-setup; the unit that
#             creates the user on the first boot; the commands configure-system
#             and boot-screen with their files
#
# The kernel parameters are rd.luks.uuid=, vconsole.keymap= and those for the
# keyboard from settings.env.
#
# Existing files are rewritten in place, so they keep their inode and with it
# their SELinux label. New files get the label of an existing file of the
# same kind. Needs root for the loop mounts.
#
# usage: patch-image.sh <package dir with boot.img and root.img> <LUKS UUID>
set -euo pipefail

dir=$1
uuid=$2
here=$(dirname "$0")
repo=$here/..
# shellcheck source=/dev/null
. "$repo/settings.env"
# loglevel=3: on the Mac the drivers of screen, keyboard and touch pad print
# about ninety kernel lines after the passphrase prompt of every boot has
# appeared and push it off the screen. The status lines of systemd stay.
arg="rd.luks.uuid=luks-$uuid vconsole.keymap=$KEYMAP $KEYBOARD_ARGS loglevel=3"

die() {
    echo "patch-image: $*" >&2
    exit 1
}

[ "$(id -u)" = 0 ] || die "run as root"
# The values end up in sed replacements and on the kernel command line.
[[ "$KEYMAP $KEYBOARD_ARGS $XKB_LAYOUT $XKB_VARIANT" =~ ^[A-Za-z0-9_.=\ -]+$ ]] ||
    die "the keyboard settings may only hold letters, digits and the characters _ . = -"
[[ $uuid =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] || die "not a lower case UUID: $uuid"

work=$(mktemp -d)
cleanup() {
    mountpoint -q "$work/boot" && umount "$work/boot"
    mountpoint -q "$work/root" && umount "$work/root"
    rm -rf "${work:?}"
}
trap cleanup EXIT
mkdir "$work/boot" "$work/root"
mount -o loop "$dir/boot.img" "$work/boot"
mount -o loop,subvol=root "$dir/root.img" "$work/root"

# Replace the content of a file with stdin, keeping the inode.
rewrite() {
    cat > "$work/new"
    cat "$work/new" > "$1"
}

# Give new files, links or directories the SELinux label of an existing one.
# usage: label_like <reference> <path>...
label_like() {
    python3 - "$@" <<'PY'
import os, sys
label = os.getxattr(sys.argv[1], "security.selinux", follow_symlinks=False)
for path in sys.argv[2:]:
    os.setxattr(path, "security.selinux", label, follow_symlinks=False)
PY
}

etc=$work/root/etc
entries=("$work"/boot/loader/entries/*.conf)
initramfs=("$work"/boot/initramfs-*.img)

# Check everything before the first change.
[ -e "${entries[0]}" ] || die "no boot entry in boot.img"
[ -e "${initramfs[0]}" ] || die "no initramfs in boot.img"
for entry in "${entries[@]}"; do
    grep -q '^options ' "$entry" || die "no options line in ${entry##*/}"
done
[ -s "$etc/kernel/cmdline" ] || die "/etc/kernel/cmdline is missing or empty"
grep -q '^GRUB_CMDLINE_LINUX_DEFAULT=".*"$' "$etc/default/grub" ||
    die "no GRUB_CMDLINE_LINUX_DEFAULT=\"...\" in /etc/default/grub"
[ ! -e "$etc/crypttab" ] || die "/etc/crypttab exists already"
grep -q '^KEYMAP=' "$etc/vconsole.conf" || die "no KEYMAP= in /etc/vconsole.conf"
grep -q '^XKBLAYOUT=' "$etc/vconsole.conf" || die "no XKBLAYOUT= in /etc/vconsole.conf"
[[ $USER_UID =~ ^([1-9][0-9]*)?$ ]] || die "USER_UID is not a number"
[[ $USER_GROUPS == *wheel* ]] || die "USER_GROUPS has to hold wheel, or the user cannot use sudo"
for group in $USER_GROUP ${USER_GROUPS//,/ }; do
    grep -q "^$group:" "$etc/group" || die "the image has no group $group"
done
wants=$etc/systemd/system/multi-user.target.wants
for link in "$wants/initial-setup.service" "$etc/systemd/system/graphical.target.wants/initial-setup.service" \
    "$wants/sshd.service"; do
    [ -L "$link" ] || die "${link#"$work/root"} is not in the image"
done
for file in usr/lib/systemd/system/multi-user.target usr/bin/true; do
    [ -e "$work/root/$file" ] || die "/$file is not in the image"
done
share=$work/root/usr/local/share
sbin=$work/root/usr/local/sbin
[ -d "$share" ] || die "no /usr/local/share or /usr/local/sbin in the image"
[ -d "$sbin" ] || die "no /usr/local/share or /usr/local/sbin in the image"
grep -q "rd.luks" "${entries[@]}" "$etc/kernel/cmdline" "$etc/default/grub" && die "already patched"

"$here/early-cpio.sh" "$work/root" "$uuid" "$work/early.cpio"

for entry in "${entries[@]}"; do
    sed "/^options /s/\$/ $arg/" "$entry" | rewrite "$entry"
done
for file in "${initramfs[@]}"; do
    cat "$work/early.cpio" "$file" | rewrite "$file"
done
sed "1s/\$/ $arg/" "$etc/kernel/cmdline" | rewrite "$etc/kernel/cmdline"
sed "/^GRUB_CMDLINE_LINUX_DEFAULT=/s/\"\$/ $arg\"/" "$etc/default/grub" | rewrite "$etc/default/grub"
for file in "${entries[@]}" "$etc/kernel/cmdline" "$etc/default/grub"; do
    grep -qF "$arg" "$file" || die "the kernel parameters did not reach ${file##*/}"
done

(umask 077 && echo "luks-$uuid UUID=$uuid none" > "$etc/crypttab")
label_like "$etc/fstab" "$etc/crypttab"

# A later initramfs takes the keymap from here. The XKB layout is what the
# console on the screen (kmscon) uses for the first login, through localed.
sed -e "s/^KEYMAP=.*/KEYMAP=$KEYMAP/" -e '/^XKBVARIANT=/d' \
    -e "s/^XKBLAYOUT=.*/XKBLAYOUT=$XKB_LAYOUT\nXKBVARIANT=$XKB_VARIANT/" "$etc/vconsole.conf" |
    rewrite "$etc/vconsole.conf"

# The user comes from first-boot-user.service instead of the setup dialog.
rm "$wants/initial-setup.service" "$etc/systemd/system/graphical.target.wants/initial-setup.service"
install -m 0644 "$repo/system/first-boot-user.service" "$etc/systemd/system/first-boot-user.service"
label_like "$work/root/usr/lib/systemd/system/multi-user.target" "$etc/systemd/system/first-boot-user.service"
ln -s /etc/systemd/system/first-boot-user.service "$wants/first-boot-user.service"
label_like "$wants/sshd.service" "$wants/first-boot-user.service"

install -m 0755 "$repo/system/first-boot-user.sh" "$sbin/first-boot-user"
install -m 0755 "$repo/configure/configure-system.sh" "$sbin/configure-system"
install -m 0755 "$repo/configure/boot-screen.sh" "$sbin/boot-screen"
label_like "$work/root/usr/bin/true" "$sbin/first-boot-user" "$sbin/configure-system" "$sbin/boot-screen"
mkdir "$share/asahi-linux-install"
cp -r "$repo/settings.env" "$repo/configure" "$share/asahi-linux-install/"
find "$share/asahi-linux-install" -type d -exec chmod 0755 {} +
find "$share/asahi-linux-install" -type f -exec chmod 0644 {} +
chown -hR 0:0 "$share/asahi-linux-install"
mapfile -d '' -t added < <(find "$share/asahi-linux-install" -print0)
label_like "$share" "${added[@]}"
