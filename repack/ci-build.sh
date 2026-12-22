#!/bin/bash
# Build and check the release assets locally or on GitHub; publishing is separate.
# usage: ci-build.sh <work dir>
set -euo pipefail

repo=$(realpath "$(dirname "$0")/..")
mkdir -p "$1"
work=$(realpath "$1")
official=fedora-45-minimal-202611011600
# Update the official image and both checksums together.
official_sha256=61998fc2b9fc6356c70ccdead12c671a48e1bd91a9ef706d1ae54c5ec76d8670
official_json_sha256=18e6bd2698b932c7d40ea4caa61694a62cd1e56925cb45481c0f409dfcc5ff57
INSTALLER_VERSION=0.9.2
INSTALLER_SHA256=7968b93cf1b9e22078ee50e6f16b116ae3e7c404ff05dc91f4910b01d3b10af2
base=https://fedora-asahi-remix.org/os
installer_base=https://fedora-asahi-remix.org/installer

# Notes below a warning differ between versions of shellcheck.
cd "$repo"
shellcheck -x -S warning repack/*.sh installer/*.sh configure/*.sh initrd/*.sh system/*.sh tests/*.sh settings.env
for script in repack/*.sh installer/*.sh configure/*.sh initrd/*.sh system/*.sh tests/*.sh settings.env; do
    bash -n "$script"
done
sh -n "$repo/installer/install.sh"
python3 -m py_compile "$repo"/tests/*.py
"$repo/tests/setup-zsh.sh"
python3 "$repo/tests/configure.py"
python3 "$repo/tests/repack.py"
python3 "$repo/tests/installer.py" --offline

# Peak: 1.15 GB source zip + 5.37 GB unpacked + 1.23 GB output, plus scratch.
# Require 10 GiB before downloading; tests run after the unpacked images are removed.
available=$(df -B1 --output=avail "$work" | tail -n 1)
if (( available < 10 * 1024 * 1024 * 1024 )); then
    echo "At least 10 GiB free space is required for the build." >&2
    exit 1
fi
sudo true
mkdir -p "$work/input" "$work/out" "$work/installer" "$work/release"
cd "$work/input"
curl --proto '=https' --proto-redir '=https' -fL -o "$official.json" "$base/$official.json"
curl --proto '=https' --proto-redir '=https' -fL -o "$official.zip" "$base/$official.zip"
if ! printf '%s  %s\n' "$official_sha256" "$official.zip" | sha256sum --check; then
    echo "Official package SHA-256 checksum mismatch; refusing to build." >&2
    exit 1
fi
if ! printf '%s  %s\n' "$official_json_sha256" "$official.json" | sha256sum --check; then
    echo "Official metadata SHA-256 checksum mismatch; refusing to build." >&2
    exit 1
fi
python3 - "$official.json" "$official.zip" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    entry = json.load(f)
entry = entry["os_list"][0] if "os_list" in entry else entry
if entry["package"] != sys.argv[2]:
    sys.exit("Official metadata names a different package")
PY

# This is the same command used for a manual build; it invokes sudo for mounts.
"$repo/repack/build-package.sh" "$official.zip" "$official.json" "$work/out"
"$repo/tests/package.sh" "$work/out"
counter_status=0
"$repo/tests/package.sh" --counter "$official.zip" || counter_status=$?
if [ "$counter_status" != 10 ]; then
    echo "Expected official package content rejection (status 10), got $counter_status." >&2
    exit 1
fi

version=$INSTALLER_VERSION
curl --proto '=https' --proto-redir '=https' -fL -o "$work/installer.tar.gz" "$installer_base/installer-$version.tar.gz"
actual=$(shasum -a 256 "$work/installer.tar.gz")
actual=${actual%% *}
if [ "$actual" != "$INSTALLER_SHA256" ]; then
    echo "Installer SHA-256 checksum mismatch; refusing to extract or run installer code." >&2
    exit 1
fi
tar -xf "$work/installer.tar.gz" -C "$work/installer"
export ASAHI_OUT="$work/out" ASAHI_INSTALLER="$work/installer"
python3 "$repo/tests/installer.py"
if python3 "$repo/tests/installer.py" --counter-checksum > "$work/counter-checksum.log" 2>&1; then
    echo "The bootstrap accepted an incorrect checksum." >&2
    exit 1
fi
grep -F 'SHA-256 checksum mismatch or missing checksum' "$work/counter-checksum.log"

package=encrypted-$official.zip
cd "$work/release"
# Hard links keep staging from doubling the space used by the zip.
ln -f "$work/out/os/$package" "$package"
cp "$work/out/installer_data.json" installer_data.json
sha256sum "$package" installer_data.json > SHA256SUMS
for asset in "$package" installer_data.json SHA256SUMS; do
    if (( $(stat -c %s "$asset") >= 2147483648 )); then
        echo "$asset exceeds the release asset limit of 2 GiB." >&2
        exit 1
    fi
done
