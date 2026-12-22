#!/bin/bash
# Create the user on the first boot of the installed system.
#
# Asks for the password twice on the console. Every error ends in a power
# off with no user created, and the next boot asks again.

set -u

# shellcheck source=/dev/null
. /usr/local/share/asahi-linux-install/settings.env

say() {
    echo "first-boot-user: $*"
}

abort() {
    say "ERROR: $*"
    say "Powering off in 15 seconds."
    sleep 15
    systemctl poweroff
    sleep infinity
}

ask() {
    systemd-ask-password --timeout=0 "$1"
}

marker=/var/lib/asahi-linux-install/user-created
if [ -e "$marker" ]; then
    # An interruption between marker and disable left the unit enabled.
    systemctl -q disable first-boot-user.service || abort "cannot disable first-boot-user.service"
    say "User setup is already complete. Nothing changed."
    exit 0
fi

# Require the expected, fully encrypted root before creating an account.
luks_uuid=
read -ra args < /proc/cmdline
for arg in "${args[@]}"; do
    case $arg in
        rd.luks.uuid=*) luks_uuid=${arg#rd.luks.uuid=} luks_uuid=${luks_uuid#luks-} ;;
    esac
done
[ -n "$luks_uuid" ] || abort "no rd.luks.uuid= on the kernel command line"
root_source=$(findmnt -n -o SOURCE /) || abort "cannot identify the root device"
root_source=${root_source%%\[*}
root_device=$(readlink -f "$root_source") || abort "cannot resolve the root device"
expected_device=$(readlink -f "/dev/mapper/luks-$luks_uuid") || abort "cannot resolve the expected LUKS mapping"
[ "$root_device" = "$expected_device" ] || abort "root is not on the expected LUKS mapping"
status=$(LC_ALL=C cryptsetup status "luks-$luks_uuid") || abort "root LUKS mapping is not active"
dev=$(printf '%s\n' "$status" | awk '$1 == "device:" {print $2}')
[ -n "$dev" ] || abort "cannot identify the encrypted root device"
actual_uuid=$(cryptsetup luksUUID "$dev") || abort "cannot read the root LUKS UUID"
[ "$actual_uuid" = "$luks_uuid" ] || abort "root LUKS UUID does not match"
dump=$(LC_ALL=C cryptsetup luksDump "$dev") || abort "cannot read the root LUKS header"
case $dump in
    *online-reencrypt*) abort "root encryption is incomplete" ;;
esac

# Only our own pending marker permits removal of an interrupted account.
pending=${marker%/*}/user-pending
if id "$USERNAME" > /dev/null 2>&1; then
    [ -f "$pending" ] || abort "existing user $USERNAME has no pending setup marker"
    userdel --remove "$USERNAME" || abort "cannot remove the unfinished user $USERNAME"
fi
[ ! -e "/home/$USERNAME" ] && [ ! -L "/home/$USERNAME" ] || abort "existing home for $USERNAME is not removed"

# No kernel messages between the prompts.
read -r printk < /proc/sys/kernel/printk
echo 1 > /proc/sys/kernel/printk
say "Choose the password for the user $USERNAME."
pass=$(ask "New password for $USERNAME") || abort "no password"
again=$(ask "Repeat the password") || abort "no password"
echo "$printk" > /proc/sys/kernel/printk
[ -n "$pass" ] || abort "empty password, no user created"
[ "$pass" = "$again" ] || abort "the passwords do not match, no user created"
unset again

install -d -m 0755 "${marker%/*}" || abort "cannot create the user setup state directory"
touch "$pending" || abort "cannot mark user setup pending"
sync "$pending" "${marker%/*}" || abort "cannot sync pending user setup"
useradd --create-home ${USER_UID:+--uid "$USER_UID"} ${USER_GROUP:+--gid "$USER_GROUP"} \
    --groups "$USER_GROUPS" "$USERNAME" || abort "cannot create the user $USERNAME"
if ! printf '%s:%s\n' "$USERNAME" "$pass" | chpasswd; then
    userdel --remove "$USERNAME"
    abort "cannot set the password, no user created"
fi
unset pass
# Mark success first: an interruption before disable leaves an enabled unit
# that exits successfully without touching the completed account on the next boot.
touch "$marker" || abort "cannot mark user setup complete"
sync "$marker" "${marker%/*}" || abort "cannot sync complete user setup"
rm -f "$pending" || abort "cannot clear pending user setup"
systemctl disable first-boot-user.service || abort "cannot disable first-boot-user.service"

say "User $USERNAME created. Log in, connect to a network and run: sudo configure-system"
