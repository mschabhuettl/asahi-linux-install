#!/bin/bash
# Build a disk for a test that needs the patched image with one thing changed
# in the early cpio or in the boot entry.
#
#   two-installations  the first boot script does not look for a second installation
#   no-timeout       without the drop-in that removes the device timeout
#   no-resume        the first boot script ignores an unfinished encryption
#   crash            the first boot script is killed before it asks anything
#   short-retry      dracut gives up on a missing root device after seconds
#   short-retry-unordered  the same, and the encryption does not hold dracut back
#   display          the screen is the console, as on the Mac
#   display-us       the same, without the fixed keymap
#   noise            screen as console, and a kernel message every second
#                    from the start of the first boot script on
#   noise-loud       the same, without loglevel=3, and the script leaves the console
#                    log level alone
#
# usage: make-variant.sh <patched package dir> <stock initramfs> <LUKS UUID> <variant> <out.qcow2>
set -euo pipefail

pkg=$(realpath "$1")
stock_initramfs=$2
uuid=$3
variant=$4
out=$5
repo=$(realpath "$(dirname "$0")/..")

work=$(mktemp -d "$out.XXXXXX")
cleanup() {
    mountpoint -q "$work/mnt" && sudo umount "$work/mnt"
    rm -rf "${work:?}"
}
trap cleanup EXIT
mkdir "$work/mnt" "$work/pkg"
cp -r "$repo/repack" "$repo/initrd" "$work/"

add_args=
drop_arg=
case $variant in
    short-retry) add_args="rd.retry=15" ;;
    short-retry-unordered) add_args="rd.retry=15"
        sed -i '/^Before=dracut-initqueue.service$/d' "$work/initrd/first-boot-encrypt.service" ;;
    display) add_args="console=ttyAMA0 console=tty0" ;;
    display-us) add_args="console=ttyAMA0 console=tty0" drop_arg="vconsole.keymap" ;;
    noise | noise-loud) add_args="console=ttyAMA0 console=tty0"
        sed -i '/^set -u$/a (while :; do echo noise > /dev/kmsg; sleep 1; done) &' \
            "$work/initrd/first-boot-encrypt.sh"
        # loglevel=3 is what keeps these messages off the screen: without it they show.
        [ "$variant" = noise ] || drop_arg="loglevel"
        [ "$variant" = noise ] ||
            sed -i '/^    echo 1 > \/proc\/sys\/kernel\/printk$/d' "$work/initrd/first-boot-encrypt.sh" ;;
    two-installations) sed -i '/^one_installation$/d' "$work/initrd/first-boot-encrypt.sh" ;;
    no-timeout) sed -i '/^printf .*JobTimeoutSec/,+1d' "$work/repack/early-cpio.sh" ;;
    no-resume) sed -i 's/\*online-reencrypt\*) state=unfinished ;;/*online-reencrypt*) exit 0 ;;/' \
        "$work/initrd/first-boot-encrypt.sh" ;;
    crash) sed -i '/say "This first boot encrypts/i kill -KILL $$' "$work/initrd/first-boot-encrypt.sh" ;;
    *) echo "unknown variant $variant" >&2; exit 1 ;;
esac
if [ -z "$add_args" ] && diff -r "$repo/repack" "$work/repack" >/dev/null &&
    diff -r "$repo/initrd" "$work/initrd" >/dev/null; then
    echo "variant $variant changed nothing" >&2
    exit 1
fi

sudo mount -o loop,ro,subvol=root "$pkg/root.img" "$work/mnt"
"$work/repack/early-cpio.sh" "$work/mnt" "$uuid" "$work/early.cpio"
sudo umount "$work/mnt"

cp --sparse=always "$pkg/boot.img" "$work/pkg/boot.img"
sudo mount -o loop "$work/pkg/boot.img" "$work/mnt"
for initramfs in "$work"/mnt/initramfs-*.img; do
    cat "$work/early.cpio" "$stock_initramfs" | sudo tee "$initramfs" >/dev/null
done
# The entries are readable for root only.
edit=()
[ -z "$add_args" ] || edit+=(-e "/^options /s/\$/ $add_args/")
[ -z "$drop_arg" ] || edit+=(-e "/^options /s/ $drop_arg=[^ ]*//")
if [ ${#edit[@]} -gt 0 ]; then
    sudo find "$work/mnt/loader/entries" -name '*.conf' -exec sed -i "${edit[@]}" {} +
fi
sudo umount "$work/mnt"

ln -s "$pkg/esp" "$pkg/root.img" "$work/pkg/"
"$repo/tests/make-disk.sh" "$work/pkg" "$work/disk.raw" >/dev/null
qemu-img convert -O qcow2 "$work/disk.raw" "$out"
