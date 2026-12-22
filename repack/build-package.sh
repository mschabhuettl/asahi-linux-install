#!/bin/bash
# Build the OS package of this project from the official Fedora Asahi Remix
# Minimal package: unpack, patch the two images, pack again, and write the
# files the installer needs next to it.
#
#   <out dir>/os/encrypted-<official name>.zip
#   <out dir>/installer_data.json     one entry, pointing to that zip
#   <out dir>/install.sh              bootstrap for macOS
#
# The same inputs give the same steps and the same files inside the images,
# but not the same bytes: mounting the images to change them leaves time
# stamps in their file systems. The LUKS UUID is new for every build unless
# ASAHI_LUKS_UUID is set.
#
# Asks for root (sudo) for the loop mounts of patch-image.sh.
#
# usage: build-package.sh <official zip> <its .json> <out dir>
set -euo pipefail

zip=$(realpath "$1")
json=$(realpath "$2")
out=$(realpath "$3")
repo=$(realpath "$(dirname "$0")/..")
uuid=${ASAHI_LUKS_UUID:-$(uuidgen)}
name=encrypted-$(basename "$zip" .zip)

mkdir -p "$out/os"
work=$(mktemp -d "$out/build.XXXXXX")
trap 'rm -rf "${work:?}"' EXIT

echo "Unpacking $(basename "$zip")"
unzip -q "$zip" -d "$work/pkg"
# Keep the time stamps of the official package.
touch -r "$work/pkg/boot.img" "$work/boot.stamp"
touch -r "$work/pkg/root.img" "$work/root.stamp"

echo "Patching, LUKS UUID $uuid"
sudo "$repo/repack/patch-image.sh" "$work/pkg" "$uuid"
touch -r "$work/boot.stamp" "$work/pkg/boot.img"
touch -r "$work/root.stamp" "$work/pkg/root.img"

echo "Packing $name.zip"
rm -f "$out/os/$name.zip"
(cd "$work/pkg" && find . -mindepth 1 | LC_ALL=C sort | TZ=UTC zip -q -X -9 "$out/os/$name.zip" -@)

python3 - "$json" "$work/pkg" "$name" "$out/installer_data.json" <<'PY'
import json, os, sys
source, pkg, name, target = sys.argv[1:]
with open(source) as f:
    entry = json.load(f)
entry = entry["os_list"][0] if "os_list" in entry else entry
for part in entry["partitions"]:
    if "image" in part:
        size = os.path.getsize(os.path.join(pkg, part["image"]))
        if part["size"] != "%dB" % size:
            sys.exit("%s is %d bytes, the official entry says %s" % (part["image"], size, part["size"]))
entry["name"] = "Asahi Linux, encrypted on first boot"
entry["default_os_name"] = "Asahi Linux"
entry["package"] = name + ".zip"
with open(target, "w") as f:
    json.dump({"os_list": [entry]}, f, indent=1)
    f.write("\n")
PY
install -m 0755 "$repo/installer/install.sh" "$out/install.sh"
ls -l "$out/os/$name.zip" "$out/installer_data.json" "$out/install.sh"
