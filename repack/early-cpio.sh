#!/bin/bash
# Build the cpio archive that goes in front of the stock initramfs.
#
# The stock initramfs has systemd-cryptsetup but not the cryptsetup command.
# The archive adds that command and the libraries it needs, both taken from
# the root file system of the image itself, plus the first boot script, its
# unit and a drop-in that removes the start timeout of the LUKS device.
#
# usage: early-cpio.sh <mounted root of the image> <LUKS UUID> <out.cpio> [initrd source dir]
set -euo pipefail

root=$1
uuid=$2
out=$(realpath "$3")
src=${4:-$(dirname "$0")/../initrd}

stage=$(mktemp -d)
trap 'rm -rf "${stage:?}"' EXIT

units=$stage/usr/lib/systemd/system
# systemd-escape of /dev/disk/by-uuid/<uuid>
device="dev-disk-by\\x2duuid-${uuid//-/\\x2d}.device"
mkdir -p "$stage/usr/bin" "$stage/usr/lib64" "$units/sysinit.target.wants" "$units/$device.d"

install -m 0755 "$root/usr/bin/cryptsetup" "$stage/usr/bin/cryptsetup"
for lib in libpopt.so.0 libpwquality.so.1 libcrack.so.2; do
    install -m 0755 "$(realpath "$root/usr/lib64/$lib")" "$stage/usr/lib64/$lib"
done
install -m 0755 "$src/first-boot-encrypt.sh" "$stage/usr/bin/first-boot-encrypt"
install -m 0644 "$src/first-boot-encrypt.service" "$units/first-boot-encrypt.service"
ln -s ../first-boot-encrypt.service "$units/sysinit.target.wants/first-boot-encrypt.service"
# Typing the passphrase and encrypting take longer than the default 90 s that
# systemd waits for a device to appear.
printf '[Unit]\nJobTimeoutSec=infinity\nJobRunningTimeoutSec=infinity\n' \
    > "$units/$device.d/first-boot-encrypt.conf"

(cd "$stage" && find . -mindepth 1 | LC_ALL=C sort |
    cpio --quiet -o -H newc -R 0:0 --reproducible > "$out")
