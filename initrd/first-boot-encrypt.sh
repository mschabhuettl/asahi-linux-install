#!/bin/bash
# Encrypt the root partition in place on the first boot.
#
# Runs in the initrd before any LUKS device is opened and before the root
# file system is mounted. The partition is in one of three states:
#
#   plain file system   ask for a new passphrase twice, encrypt, open
#   LUKS, unfinished    an earlier run was interrupted: ask once, finish, open
#   LUKS, finished      nothing to do, systemd-cryptsetup asks as on every boot
#
# Every error ends in a power off. Nothing is written before both passphrases
# have been typed and match.

set -u

# Room that "cryptsetup reencrypt --reduce-device-size" takes from the end of
# the partition for the LUKS2 header.
header_bytes=$((32 * 1024 * 1024))

say() {
    echo "first-boot-encrypt: $*"
}

abort() {
    say "ERROR: $*"
    say "Powering off in 15 seconds."
    sleep 15
    systemctl poweroff --force --force
    sleep infinity
}

ask() {
    systemd-ask-password --timeout=0 "$1"
}

# The disk is there long before the drivers of screen, keyboard and touch pad
# have finished loading, and their kernel messages push a prompt off the
# screen. Wait until no device has appeared for three seconds, at most 30,
# then keep kernel messages and the job status lines of systemd, which
# overwrite the progress of the encryption, off the console until loud_console.
quiet_console() {
    local devices last='' still=0 i
    for ((i = 0; i < 30 && still < 3; i++)); do
        udevadm settle --timeout=10
        devices=$(echo /sys/class/drm/* /sys/class/graphics/* /sys/class/input/*)
        if [ "$devices" = "$last" ]; then
            still=$((still + 1))
        else
            still=0
        fi
        last=$devices
        sleep 1
    done
    read -r printk < /proc/sys/kernel/printk
    echo 1 > /proc/sys/kernel/printk
    kill -s RTMIN+21 1
}

loud_console() {
    echo "$printk" > /proc/sys/kernel/printk
    kill -s RTMIN+20 1
}

# cryptsetup reencrypt with the given options. Every progress line, which
# carries the estimated remaining time, comes with the warning.
reencrypt() {
    local line status
    printf %s "$pass" | cryptsetup reencrypt "$@" --key-file - --progress-frequency 10 "$dev" 2>&1 |
        while read -r line; do
            say "${line%$'\r'}  Do not switch off."
        done
    status=("${PIPESTATUS[@]}")
    return "${status[1]}"
}

luks_uuid=
fs_uuid=
read -ra args < /proc/cmdline
for arg in "${args[@]}"; do
    case $arg in
        rd.luks.uuid=*) luks_uuid=${arg#rd.luks.uuid=} luks_uuid=${luks_uuid#luks-} ;;
        root=UUID=*) fs_uuid=${arg#root=UUID=} ;;
    esac
done
[ -n "$luks_uuid" ] || abort "no rd.luks.uuid= on the kernel command line"
[ -n "$fs_uuid" ] || abort "no root=UUID= on the kernel command line"
name=luks-$luks_uuid

dev=
state=
for ((i = 0; i < 120; i++)); do
    if [ -e "/dev/disk/by-uuid/$luks_uuid" ]; then
        dev=$(readlink -f "/dev/disk/by-uuid/$luks_uuid")
        state=luks
        break
    elif [ -e "/dev/disk/by-uuid/$fs_uuid" ]; then
        dev=$(readlink -f "/dev/disk/by-uuid/$fs_uuid")
        state=plain
        break
    fi
    sleep 1
done
[ -n "$dev" ] || abort "root partition not found"

# Every installation of one package carries the same two UUIDs. With a second
# one on the machine neither this script nor the boot after it can tell them
# apart, so nothing is touched.
one_installation() {
    local found
    mapfile -t found < <(blkid -t UUID="$luks_uuid" -o device
        blkid -t UUID="$fs_uuid" -o device)
    [ "${#found[@]}" -le 1 ] && return
    quiet_console
    abort "${#found[@]} partitions belong to an installation of this package: ${found[*]}. Remove the other installation first."
}
one_installation

if [ "$state" = luks ]; then
    dump=$(cryptsetup luksDump "$dev") || abort "cannot read the LUKS header of $dev"
    case $dump in
        *online-reencrypt*) state=unfinished ;;
        *) exit 0 ;;
    esac
fi

if [ "$state" = unfinished ]; then
    quiet_console
    say "The encryption of $dev was interrupted and continues now."
    pass=$(ask "Passphrase to continue the disk encryption") || abort "no passphrase"
    printf %s "$pass" | cryptsetup repair --batch-mode --key-file - "$dev" ||
        abort "wrong passphrase or damaged header, $dev is unchanged"
    say "Encrypting $dev. Do not switch off."
    reencrypt --resume-only ||
        abort "the encryption of $dev failed, boot again to continue it"
else
    [ "$(blkid -o value -s TYPE "$dev")" = btrfs ] || abort "$dev is not btrfs"
    # Installations of the same image share the file system UUID.
    mapfile -t same < <(blkid -t UUID="$fs_uuid" -o device)
    [ "${#same[@]}" -eq 1 ] ||
        abort "${#same[@]} devices carry the file system UUID $fs_uuid: ${same[*]}"
    part_bytes=$(($(< "/sys/class/block/${dev##*/}/size") * 512))
    fs_bytes=$(btrfs inspect-internal dump-super "$dev" |
        while read -r key value; do
            [ "$key" = total_bytes ] && echo "$value"
        done)
    [ -n "$fs_bytes" ] || abort "cannot read the file system size of $dev"
    [ $((part_bytes - fs_bytes)) -ge "$header_bytes" ] ||
        abort "less than 32 MiB free behind the file system on $dev, choose a larger partition"

    quiet_console
    say "This first boot encrypts $dev. Choose the passphrase for the disk."
    pass=$(ask "New passphrase for the disk encryption") || abort "no passphrase"
    again=$(ask "Repeat the passphrase") || abort "no passphrase"
    [ -n "$pass" ] || abort "empty passphrase, $dev is unchanged"
    [ "$pass" = "$again" ] || abort "the passphrases do not match, $dev is unchanged"
    unset again

    say "Encrypting $dev. Do not switch off."
    reencrypt --encrypt --type luks2 --reduce-device-size 32M --uuid "$luks_uuid" ||
        abort "the encryption of $dev failed, boot again to continue it"
fi

# Discards and no dm-crypt work queues, as on the other machines of this
# setup. Stored in the header, so every later unlock uses them too.
printf %s "$pass" | cryptsetup open --allow-discards --perf-no_read_workqueue \
    --perf-no_write_workqueue --persistent --key-file - "$dev" "$name" || abort "cannot open $dev"
unset pass
udevadm settle
say "Encryption finished."
loud_console
