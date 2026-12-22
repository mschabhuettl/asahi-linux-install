#!/bin/bash
# Write the NVRAM variable BootPreference with asahi-nvram, so that the Mac
# does not switch on by itself. Apple documents the values for macOS
# (https://support.apple.com/en-us/120622): %00 neither opening the lid nor
# connecting power turns the Mac on, %01 the lid does not, %02 power does not.
# Undo: sudo asahi-nvram delete <partition>:BootPreference
#
# Neither the Asahi documentation nor the asahi-nvram source say in which
# NVRAM partition the variable lives. So this reads first and writes where
# the variable is already. If it is in neither partition, it writes only what
# NVRAM_BOOT_PREFERENCE in settings.env says, and nothing while that is
# empty. No other variable is touched.
#
# Called by configure-system. The device path can be replaced for tests.
set -euo pipefail

# shellcheck source=/dev/null
. /usr/local/share/asahi-linux-install/settings.env
device=${NVRAM_DEVICE:-/dev/mtd/by-name/nvram}
name=BootPreference
value=%00

die() {
    echo "boot-preference: $*" >&2
    exit 1
}

if [ ! -e "$device" ]; then
    echo "boot-preference: no NVRAM device ($device), not a Mac: nothing written"
    exit 0
fi

setting=${NVRAM_BOOT_PREFERENCE:-}
[[ -z $setting || $setting =~ ^(system|common):$name=(%[0-9A-Fa-f]{2})+$ ]] ||
    die "NVRAM_BOOT_PREFERENCE has to look like system:$name=%00, not: $setting"

found=()
for part in system common; do
    if now=$(asahi-nvram read "$part:$name" 2> /dev/null); then
        echo "boot-preference: before: $now"
        found+=("$part")
    fi
done

case ${#found[@]} in
    0)
        if [ -z "$setting" ]; then
            echo "boot-preference: $name is in neither NVRAM partition and NVRAM_BOOT_PREFERENCE"
            echo "boot-preference: in settings.env is empty: nothing written"
            exit 0
        fi
        echo "boot-preference: before: $name not set"
        target=$setting
        ;;
    1)
        target=${found[0]}:$name=$value
        [[ -z $setting || $setting == "${found[0]}":* ]] ||
            die "$name is in ${found[0]}, NVRAM_BOOT_PREFERENCE names the other partition"
        [ -z "$setting" ] || target=$setting
        ;;
    *) die "$name is in both NVRAM partitions, nothing written" ;;
esac

asahi-nvram write "$target"
after=$(asahi-nvram read "${target%%=*}") || die "cannot read back $target"
[ "$after" = "$target" ] || die "readback differs from $target: $after"
echo "boot-preference: after: $after"
