#!/bin/bash
# Inspect the built zip, without changing either file system.
# usage: package.sh <package dir> | package.sh --counter <official zip>
# Exit 10 means content mismatches; other failures must not count as a counter.
set -euo pipefail

repo=$(realpath "$(dirname "$0")/..")
# shellcheck source=/dev/null
. "$repo/settings.env"
if [ "${1:-}" = --counter ] && [ "$#" = 2 ]; then
    zip=$(realpath "$2")
elif [ "$#" = 1 ]; then
    package=$(python3 - "$1/installer_data.json" <<'PY'
import json, os, sys
with open(sys.argv[1]) as f:
    entry, = json.load(f)["os_list"]
name = entry["package"]
if os.path.basename(name) != name or not name.endswith(".zip"):
    sys.exit("package: metadata must name a zip in os/")
print(name)
PY
    )
    zip=$(realpath "$1/os/$package")
else
    echo "usage: package.sh <package dir> | package.sh --counter <official zip>" >&2
    exit 1
fi

# Next to the zip: the unpacked image has several GiB, too much for a small /tmp.
work=$(mktemp -d "$(dirname "$zip")/package-check.XXXXXX")
cleanup() {
    local status=$? mounted=false
    for dir in boot root; do
        if mountpoint -q "$work/$dir"; then
            if ! sudo umount "$work/$dir"; then
                echo "package: cannot unmount $dir; keeping temporary files" >&2
                mounted=true
                status=1
            fi
        fi
    done
    if ! "$mounted"; then
        rm -rf "${work:?}"
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir "$work/boot" "$work/root"
unzip -q "$zip" -d "$work/pkg"
sudo mount -o loop,ro,noload "$work/pkg/boot.img" "$work/boot"
sudo mount -o loop,ro,subvol=root "$work/pkg/root.img" "$work/root"

# Root can read the boot entries and crypttab. Never execute anything from the image.
sudo python3 - "$work" "$repo" "$KEYMAP" "$KEYBOARD_ARGS" <<'PY'
import pathlib, re, shlex, stat, subprocess, sys

work, repo = map(pathlib.Path, sys.argv[1:3])
boot, root = work / "boot", work / "root"
errors = []


def check(ok, message):
    if not ok:
        errors.append(message)
        print("package: " + message, file=sys.stderr)


def read(path):
    try:
        return path.read_text()
    except OSError as e:
        check(False, "%s: %s" % (path.relative_to(work), e.strerror))
        return ""


def arguments(text, expected, label):
    words = shlex.split(text)
    for arg in expected:
        key = arg.split("=", 1)[0] + "="
        check([word for word in words if word.startswith(key)] == [arg],
              "%s: expected exactly %s" % (label, arg))


def early_cpio(path):
    members = {}
    try:
        with path.open("rb") as f:
            while True:
                header = f.read(110)
                if len(header) != 110 or header[:6] != b"070701":
                    raise ValueError("missing or malformed uncompressed newc prefix")
                mode = int(header[14:22], 16)
                size = int(header[54:62], 16)
                namesize = int(header[94:102], 16)
                name = f.read(namesize).rstrip(b"\0").decode().removeprefix("./")
                f.seek(-(110 + namesize) % 4, 1)
                if name == "TRAILER!!!":
                    tail = f.read().lstrip(b"\0")
                    break
                data = f.read(size)
                if len(data) != size:
                    raise ValueError("truncated cpio member " + name)
                members[name] = (mode, data)
                f.seek(-size % 4, 1)
        required = {
            "usr/bin/first-boot-encrypt": (repo / "initrd/first-boot-encrypt.sh", True),
            "usr/lib/systemd/system/first-boot-encrypt.service":
                (repo / "initrd/first-boot-encrypt.service", False),
            "usr/bin/cryptsetup": (root / "usr/bin/cryptsetup", True),
        }
        for lib in ("libpopt.so.0", "libpwquality.so.1", "libcrack.so.2"):
            required["usr/lib64/" + lib] = (root / "usr/lib64" / lib, True)
        for name, (source, executable) in required.items():
            mode, data = members.get(name, (0, b""))
            check(stat.S_ISREG(mode) and bool(data) and data == source.read_bytes(),
                  "%s: missing or changed first cpio member %s" % (path.name, name))
            if executable:
                check(bool(mode & 0o111), "%s: non-executable first cpio member %s" % (path.name, name))
        device = "dev-disk-by\\x2duuid-" + (uuid or "").replace("-", "\\x2d") + ".device"
        name = "usr/lib/systemd/system/" + device + ".d/first-boot-encrypt.conf"
        mode, data = members.get(name, (0, b""))
        check(stat.S_ISREG(mode) and data ==
              b"[Unit]\nJobTimeoutSec=infinity\nJobRunningTimeoutSec=infinity\n",
              "%s: missing or changed LUKS device timeout drop-in" % path.name)
        check(tail.startswith((b"070701", b"070702", b"\x1f\x8b", b"\xfd7zXZ\x00", b"\x28\xb5\x2f\xfd")),
              "%s: missing stock initramfs after the first cpio archive" % path.name)
        name = "usr/lib/systemd/system/sysinit.target.wants/first-boot-encrypt.service"
        mode, data = members.get(name, (0, b""))
        check(stat.S_ISLNK(mode) and data == b"../first-boot-encrypt.service",
              "%s: missing or wrong first cpio wants link" % path.name)
    except (OSError, ValueError) as e:
        check(False, "%s: %s" % (path.name, e))


entries = sorted(boot.glob("loader/entries/*.conf"))
check(bool(entries), "boot.img: no boot entries")
uuid = None
expected = []
for entry in entries:
    text = read(entry)
    options = re.findall(r"^options (.*)$", text, re.M)
    check(len(options) == 1, entry.name + ": expected one options line")
    options = " ".join(options)
    match = re.search(r"(?:^| )rd.luks.uuid=luks-([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(?: |$)", options)
    check(match is not None, entry.name + ": no rd.luks.uuid=luks-<uuid>")
    if match:
        if uuid is None:
            uuid = match[1]
        check(match[1] == uuid, entry.name + ": different LUKS UUID")
    expected = ["vconsole.keymap=" + sys.argv[3], *shlex.split(sys.argv[4]), "loglevel=3"]
    if uuid:
        expected.insert(0, "rd.luks.uuid=luks-" + uuid)
    arguments(options, expected, entry.name)
    initrds = re.findall(r"^initrd\s+(\S+)\s*$", text, re.M)
    check(bool(initrds), entry.name + ": no initramfs named")
    for name in initrds:
        path = (boot / name.lstrip("/")).resolve()
        if path.is_relative_to(boot):
            early_cpio(path)
        else:
            check(False, entry.name + ": initramfs path leaves boot.img")

crypttab = [line.split() for line in read(root / "etc/crypttab").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]
check(uuid is not None and any(line[:2] == ["luks-" + uuid, "UUID=" + uuid] for line in crypttab),
      "etc/crypttab: missing matching LUKS name and UUID")
arguments(read(root / "etc/kernel/cmdline"), expected, "etc/kernel/cmdline")
grub = re.findall(r'^GRUB_CMDLINE_LINUX_DEFAULT="(.*)"$', read(root / "etc/default/grub"), re.M)
check(len(grub) == 1, "etc/default/grub: expected GRUB_CMDLINE_LINUX_DEFAULT")
arguments(" ".join(grub), expected, "etc/default/grub")
units = root / "etc/systemd/system"
link = units / "multi-user.target.wants/first-boot-user.service"
check(link.is_symlink() and str(link.readlink()) == "/etc/systemd/system/first-boot-user.service",
      "first-boot-user.service: missing or wrong multi-user.target.wants link")
for link in units.glob("*.wants/initial-setup.service"):
    check(False, "initial-setup.service still enabled in " + link.parent.name)
for source, target in (
    ("system/first-boot-user.service", "etc/systemd/system/first-boot-user.service"),
    ("system/first-boot-user.sh", "usr/local/sbin/first-boot-user"),
    ("configure/configure-system.sh", "usr/local/sbin/configure-system"),
    ("configure/boot-screen.sh", "usr/local/sbin/boot-screen"),
    ("settings.env", "usr/local/share/asahi-linux-install/settings.env"),
    ("configure", "usr/local/share/asahi-linux-install/configure"),
):
    result = subprocess.run(["diff", "-r", "--no-dereference", str(repo / source), str(root / target)])
    check(result.returncode == 0, target + ": differs from repository")
share = root / "usr/local/share/asahi-linux-install"
for path in [share, *share.rglob("*")]:
    if path.is_symlink():
        continue
    expected_mode = 0o755 if path.is_dir() else 0o644
    check(path.exists() and stat.S_IMODE(path.stat().st_mode) == expected_mode,
          str(path.relative_to(root)) + ": wrong permissions")
if errors:
    sys.exit(10)
print("PASS: built package contains first boot encryption and configuration")
PY
