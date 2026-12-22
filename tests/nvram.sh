#!/bin/bash
# Test configure/boot-preference.sh against a stand-in for asahi-nvram that
# keeps its variables in a directory and logs every call.
#
# usage: nvram.sh [--counter]
# Counter: expects a write in the case where nothing may be written.
set -euo pipefail

repo=$(realpath "$(dirname "$0")/..")
work=$(mktemp -d)
trap 'rm -rf "${work:?}"' EXIT
mkdir "$work/bin" "$work/share"
cat > "$work/bin/asahi-nvram" <<'STUB'
#!/bin/bash
echo "$*" >> "$STORE/calls"
case $1 in
    read) [ -e "$STORE/$2" ] && echo "$2=$(< "$STORE/$2")" ;;
    write) echo "${2#*=}" > "$STORE/${2%%=*}" ;;
    *) exit 2 ;;
esac
STUB
chmod +x "$work/bin/asahi-nvram"
# The script reads its settings from a fixed path: run a copy that reads ours.
sed "s|/usr/local/share/asahi-linux-install/settings.env|$work/share/settings.env|" \
    "$repo/configure/boot-preference.sh" > "$work/boot-preference.sh"

# run <name> <setting> <device there: yes|no> <variables present...>
run() {
    local name=$1 setting=$2 there=$3
    shift 3
    export STORE=$work/store.$name
    mkdir "$STORE"
    : > "$STORE/calls"
    for var in "$@"; do
        echo "%01" > "$STORE/$var"
    done
    sed "s|^NVRAM_BOOT_PREFERENCE=.*|NVRAM_BOOT_PREFERENCE=\"$setting\"|" "$repo/settings.env" \
        > "$work/share/settings.env"
    device=$work/none
    [ "$there" = no ] || device=$work/share
    status=0
    PATH=$work/bin:$PATH NVRAM_DEVICE=$device bash "$work/boot-preference.sh" > "$STORE/out" 2>&1 || status=$?
    writes=$(grep '^write ' "$STORE/calls" || true)
}

fail() {
    echo "FAIL: $*"
    cat "$STORE/out"
    exit 1
}

expect() {
    [ "$status" = "$1" ] || fail "$2: status $status"
    [ "$writes" = "$3" ] || fail "$2: writes '$writes', expected '$3'"
    echo "ok: $2"
}

run empty "" yes
if [ "${1:-}" = --counter ]; then
    expect 0 "counter: a write without variable and without setting" "write system:BootPreference=%00"
fi
expect 0 "not in the NVRAM, setting empty: nothing written" ""
run system "" yes system:BootPreference
expect 0 "in system: written there" "write system:BootPreference=%00"
if ! grep -q 'before: system:BootPreference=%01' "$STORE/out" ||
    ! grep -q 'after: system:BootPreference=%00' "$STORE/out"; then
    fail "value before and after not printed"
fi
run common "" yes common:BootPreference
expect 0 "in common: written there" "write common:BootPreference=%00"
run setting "common:BootPreference=%00" yes
expect 0 "not in the NVRAM, setting given: the setting is written" "write common:BootPreference=%00"
run other "common:BootPreference=%00" yes system:BootPreference
expect 1 "setting names the other partition: stop" ""
run value "system:BootPreference=%02" yes system:BootPreference
expect 0 "the configured value is written, not the default" "write system:BootPreference=%02"
run both "" yes system:BootPreference common:BootPreference
expect 1 "in both partitions: stop" ""
run bad "system:auto-boot=false" yes
expect 1 "setting with another variable: stop" ""
run nodevice "system:BootPreference=%00" no
expect 0 "no NVRAM device: nothing written" ""
[ ! -s "$STORE/calls" ] || fail "asahi-nvram was called without a device"
echo PASS
