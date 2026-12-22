#!/bin/bash
# Build a raw GPT disk (4096-byte sectors) from an unpacked Asahi OS package,
# laid out the way the Asahi installer does it: ESP, boot, root. The root
# partition is made larger than root.img, as on a real installation.
#
# usage: make-disk.sh <package-dir> <out.raw> [extra root space in MiB]
# Use 0 for root-space: the file system must fill root.img already.
set -euo pipefail

src=$1
out=$2
extra_mib=${3:-512}

sector=4096
mib=$((1024 * 1024))
esp_bytes=$((500 * mib))
boot_bytes=$(stat -L -c %s "$src/boot.img")
root_bytes=$(($(stat -L -c %s "$src/root.img") + extra_mib * mib))
if [ "$extra_mib" = 0 ]; then
    fs_bytes=$(btrfs inspect-internal dump-super "$src/root.img" | awk '$1 == "total_bytes" {print $2}')
    [ "$fs_bytes" = "$root_bytes" ] || {
        echo "root-space requires a file system that fills root.img" >&2
        exit 1
    }
fi

esp_start=$mib
boot_start=$((esp_start + esp_bytes))
root_start=$((boot_start + boot_bytes))
total=$((root_start + root_bytes + mib))

rm -f "$out"
truncate -s "$total" "$out"
sfdisk --quiet --sector-size "$sector" "$out" <<PARTS
label: gpt
start=$((esp_start / sector)), size=$((esp_bytes / sector)), type=uefi, name=EFI
start=$((boot_start / sector)), size=$((boot_bytes / sector)), type=linux, name=Boot
start=$((root_start / sector)), size=$((root_bytes / sector)), type=linux, name=Root
PARTS

esp=$(mktemp "$out.esp.XXXXXX")
trap 'rm -f "$esp"' EXIT
truncate -s "$esp_bytes" "$esp"
# The volume id has to match the /boot/efi line in the image's fstab.
mkfs.vfat -F 32 -S "$sector" -s 1 -i FAB4E869 "$esp" >/dev/null
mcopy -s -i "$esp" "$src"/esp/* ::

put() {
    dd if="$1" of="$out" bs=$mib seek=$(($2 / mib)) conv=notrunc,sparse status=none
}
put "$esp" "$esp_start"
put "$src/boot.img" "$boot_start"
put "$src/root.img" "$root_start"

echo "root partition: offset $root_start bytes, size $root_bytes bytes"
