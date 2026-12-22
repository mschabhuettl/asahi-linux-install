#!/usr/bin/env python3
"""Offline checks of repacking, first-user safety and deferred initrd scan behavior.

usage: repack.py [--counter {checksum,modes}]
A counter removes the corresponding fix; the same assertions must fail.
"""

import hashlib
import pathlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
COUNTER = sys.argv[2] if len(sys.argv) == 3 and sys.argv[1] == "--counter" else ""
if sys.argv[1:] and COUNTER not in ("checksum", "modes"):
    sys.exit(__doc__)


def fail(message):
    sys.exit("FAIL: " + message)


with tempfile.TemporaryDirectory() as directory:
    work = pathlib.Path(directory)
    source = (REPO / "repack/ci-build.sh").read_text()
    download = 'curl --proto \'=https\' --proto-redir \'=https\' -fL -o "$official.zip" "$base/$official.zip"\n'
    code = source[source.index(download) + len(download):source.index('python3 - "$official.json"')]
    if COUNTER == "checksum":
        code = ""
    expected = hashlib.sha256(b"official image fixture").hexdigest()
    metadata = b"official metadata fixture"
    metadata_hash = hashlib.sha256(metadata).hexdigest()
    for data, json_data in ((b"official image fixture", metadata), (b"different image", metadata),
                            (b"official image fixture", b"different metadata")):
        (work / "fixture.zip").write_bytes(data)
        (work / "fixture.json").write_bytes(json_data)
        result = subprocess.run(["bash", "-c", 'set -euo pipefail\nofficial=fixture\n'
                                 'official_sha256=%s\nofficial_json_sha256=%s\n' % (expected, metadata_hash) + code + 'echo BUILD_CONTINUED\n'],
                                cwd=work, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if data == b"official image fixture" and json_data == metadata:
            if result.returncode != 0 or "BUILD_CONTINUED" not in result.stdout:
                fail("the pinned input was rejected: " + result.stdout)
        elif (result.returncode == 0 or "SHA-256 checksum mismatch" not in result.stdout
              or "BUILD_CONTINUED" in result.stdout):
            fail("the build continued with a different input: " + result.stdout)
    print("PASS: matching input accepted, different input stops before build")

    source = (REPO / "repack/patch-image.sh").read_text()
    code = source[source.index('mkdir "$share/asahi-linux-install"'):source.index('chown -hR')]
    if COUNTER == "modes":
        code = "\n".join(line for line in code.splitlines() if not line.startswith("find "))
    for mask in ("077", "022"):
        share = work / mask
        share.mkdir()
        subprocess.run(["bash", "-c", 'set -euo pipefail\numask %s\nrepo=%s\nshare=%s\n' %
                        (mask, shlex.quote(str(REPO)), shlex.quote(str(share))) + code], check=True)
        root = share / "asahi-linux-install"
        for path in [root, *root.rglob("*")]:
            if path.is_symlink():
                original = REPO / path.relative_to(root)
                if path.readlink() != original.readlink():
                    fail("a symbolic link changed during the copy")
                continue
            expected = 0o755 if path.is_dir() else 0o644
            if path.stat().st_mode & 0o777 != expected:
                fail("wrong permissions under umask %s: %s" % (mask, path.relative_to(share)))
        link = root / "configure/home/.config/systemd/user/sockets.target.wants/ssh-agent.socket"
        if not link.is_symlink():
            fail("the ssh-agent link was dereferenced")
    print("PASS: configuration readable under umask 022 and 077, links preserved")

# Exercise the real first-user script with device/account operations replaced by fixtures.
with tempfile.TemporaryDirectory() as directory:
    work = pathlib.Path(directory)
    source = (REPO / "system/first-boot-user.sh").read_text()
    source = source.replace('. /usr/local/share/asahi-linux-install/settings.env',
                            'USERNAME=tester\nUSER_UID=\nUSER_GROUP=\nUSER_GROUPS=wheel')
    start, end = source.index('abort() {'), source.index('\nask() {')
    source = source[:start] + 'abort() { echo "ABORT: $*"; exit 1; }\n' + source[end:]
    source = source.replace('/var/lib/asahi-linux-install', str(work / 'state'))
    source = source.replace('/home/$USERNAME', str(work / 'home'))
    source = source.replace('/home/${USERNAME:?}', str(work / 'home'))
    source = source.replace('/proc/cmdline', str(work / 'cmdline'))
    source = source.replace('/proc/sys/kernel/printk', str(work / 'printk'))
    prefix = r'''
findmnt() { [ "$SCENARIO" != findmnt-error ] || return 1; echo /dev/mapper/luks-fixture\[/root\]; }
readlink() {
    case "$2" in /dev/mapper/*) echo /dev/dm-0;; *) echo "$2";; esac
}
cryptsetup() {
    case "$1" in
        status) [ "$SCENARIO" != inactive ] || return 1; echo ' device: /dev/vda3';;
        luksUUID) [ "$SCENARIO" != uuid-error ] || return 1
            if [ "$SCENARIO" = wrong-uuid ]; then echo other; else echo fixture; fi;;
        luksDump) [ "$SCENARIO" != dump-error ] || return 1
            if [ "$SCENARIO" = unfinished ]; then echo online-reencrypt; else echo complete; fi;;
        *) return 1;;
    esac
}
id() { test -f "$FIXTURE/account"; }
userdel() { echo userdel >> "$FIXTURE/calls"; rm -f "$FIXTURE/account"; rm -rf "$FIXTURE/home"; }
useradd() {
    test -f "$FIXTURE/state/user-pending" || return 1
    echo useradd >> "$FIXTURE/calls"
    touch "$FIXTURE/account"; mkdir "$FIXTURE/home"
}
chpasswd() { cat > /dev/null; echo chpasswd >> "$FIXTURE/calls"; }
sync() {
    [ "$#" = 2 ] && [ "$2" = "$FIXTURE/state" ] && [ -f "$1" ] || return 1
    case "$1" in
        "$FIXTURE/state/user-pending")
            [ "$SCENARIO" != pending-sync-error ] || return 1
            ;;
        "$FIXTURE/state/user-created") [ "$SCENARIO" != complete-sync-error ] || return 1 ;;
        *) return 1 ;;
    esac
    echo "sync ${1##*/}" >> "$FIXTURE/calls"
}
systemd-ask-password() { echo test-password; }
systemctl() { :; }
'''
    for scenario in ('normal', 'plain', 'findmnt-error', 'inactive', 'uuid-error', 'wrong-uuid',
                     'dump-error', 'unfinished', 'unknown-account', 'unknown-home', 'pending', 'completed',
                     'empty-pending', 'orphan-home', 'pending-sync-error', 'complete-sync-error'):
        for path in work.iterdir():
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        (work / 'state').mkdir()
        (work / 'cmdline').write_text('rd.luks.uuid=luks-fixture\n')
        (work / 'printk').write_text('4\n')
        if scenario in ('unknown-account', 'pending', 'completed', 'empty-pending'):
            (work / 'account').touch()
        if scenario in ('unknown-account', 'unknown-home', 'pending', 'completed', 'empty-pending', 'orphan-home'):
            (work / 'home').mkdir()
            (work / 'home/data').write_text('keep')
        if scenario == 'pending':
            (work / 'state/user-pending').write_text('tester\n')
        # A stop while the marker was written, or between the account and its home.
        if scenario in ('empty-pending', 'orphan-home'):
            (work / 'state/user-pending').touch()
        if scenario == 'completed':
            (work / 'state/user-created').touch()
        fixture = prefix
        if scenario == 'plain':
            fixture += 'findmnt() { echo /dev/vda3\\[/root\\]; }\n'
        result = subprocess.run(['bash', '-c', 'FIXTURE=%s\nSCENARIO=%s\n' %
                                (shlex.quote(str(work)), shlex.quote(scenario)) + fixture + source],
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        calls = (work / 'calls').read_text() if (work / 'calls').exists() else ''
        if scenario in ('normal', 'pending', 'completed', 'empty-pending'):
            if result.returncode or not (work / 'state/user-created').exists():
                fail('first-user %s: %s' % (scenario, result.stdout))
            expected = 'sync user-pending\nuseradd\nchpasswd\nsync user-created\n'
            if scenario in ('pending', 'empty-pending'):
                expected = 'userdel\n' + expected
            if scenario != 'completed' and calls != expected:
                fail('first-user marker sync or account operation order differs: ' + calls)
            if scenario == 'completed' and (calls or (work / 'home/data').read_text() != 'keep'):
                fail('completed user changed')
        elif scenario.endswith('sync-error'):
            marker = 'pending' if scenario == 'pending-sync-error' else 'complete'
            expected = '' if marker == 'pending' else 'sync user-pending\nuseradd\nchpasswd\n'
            if result.returncode == 0 or 'cannot sync ' + marker not in result.stdout or calls != expected:
                fail('first-user continued after failed marker sync: ' + result.stdout)
            if marker == 'complete' and not (work / 'state/user-pending').exists():
                fail('pending marker removed before completion was synced')
        else:
            if result.returncode == 0 or calls:
                fail('first-user accepted unsafe state %s: %s' % (scenario, result.stdout))
            if scenario in ('unknown-account', 'unknown-home', 'orphan-home') and (work / 'home/data').read_text() != 'keep':
                fail('unknown home was changed')
    unit = (REPO / 'system/first-boot-user.service').read_text()
    if 'ConditionPathExists=!/var/lib/asahi-linux-install/user-created' not in unit.split('[Service]')[0]:
        fail('completed-user condition does not run before terminal allocation')
    print('PASS: encrypted completed root required, pending account replaced, unknown accounts and any home without account preserved, unit condition')

# Exact production arithmetic, with no block devices or encryption operations.
source = (REPO / 'initrd/first-boot-encrypt.sh').read_text()
header = next(line for line in source.splitlines() if line.startswith('header_bytes='))
condition = next(line.strip().removesuffix(' ||\\') for line in source.splitlines()
                 if '[ $((part_bytes - fs_bytes)) -ge "$header_bytes" ]' in line)
condition = condition.split(' ||')[0]
for mib, expected in ((31, 1), (32, 0)):
    result = subprocess.run(['bash', '-c', header + '\nfs_bytes=1048576\n'
                             'part_bytes=$((fs_bytes + %d * 1024 * 1024))\n' % mib + condition])
    if result.returncode != expected:
        fail('reserve boundary %d MiB returned %d' % (mib, result.returncode))
print('PASS: actual reserve condition rejects 31 MiB and accepts exactly 32 MiB')

# Characterize the deferred initrd scan defect; this is explicitly not a safety pass.
start = source.index('one_installation() {')
end = source.index('\none_installation\n', start)
function = source[start:end]
for scenario, lines, luks_status, fs_status, expected in (
        ('two plain copies', '/dev/vda3\n/dev/vdb3', 2, 0, 1),
        ('two encrypted copies', '/dev/vda3\n/dev/vdb3', 0, 2, 1),
        ('mixed copies', '/dev/vda3\n/dev/vdb3', 0, 0, 1),
        ('different encrypted build invisible', '/dev/vda3', 0, 2, 0),
        ('failed scan with one visible device', '/dev/vda3', 4, 0, 0),
        ('failed empty scans', '', 4, 4, 0),
        ('no matching devices', '', 2, 2, 0)):
    # The pair type controls which UUID query emits each device.
    devices = lines.splitlines()
    encrypted = scenario in ('two encrypted copies', 'different encrypted build invisible')
    luks = devices if encrypted else devices[:1] if scenario == 'mixed copies' else []
    fs = [] if encrypted else devices[1:] if scenario == 'mixed copies' else devices
    prefix = 'luks_uuid=luks\nfs_uuid=fs\nquiet_console() { :; }\nabort() { exit 1; }\n'
    prefix += 'blkid() { case "$2" in UUID=luks) printf %%s %s; return %d;; *) printf %%s %s; return %d;; esac; }\n' % (
        shlex.quote(''.join(line + '\n' for line in luks)), luks_status,
        shlex.quote(''.join(line + '\n' for line in fs)), fs_status)
    result = subprocess.run(['bash', '-c', prefix + function + '\none_installation'])
    if result.returncode != expected:
        fail('initrd scan characterization changed: ' + scenario)
print('CHARACTERIZED, UNFIXED R5/T7: duplicate plain/encrypted/mixed devices rejected; scan errors and zero hits accepted; different encrypted build invisible')

# Validate the package inspector itself against synthetic early archives, offline.
source = (REPO / 'tests/package.sh').read_text()
code = source[source.index('def early_cpio(path):'):source.index('\n\nentries = sorted')]
with tempfile.TemporaryDirectory() as directory:
    work = pathlib.Path(directory)
    root = work / 'root'
    repo = REPO
    uuid = '11111111-2222-3333-4444-555555555555'
    members = {}
    for name in ('usr/bin/cryptsetup', 'usr/lib64/libpopt.so.0', 'usr/lib64/libpwquality.so.1',
                 'usr/lib64/libcrack.so.2'):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture binary ' + name.encode())
        members[name] = (stat.S_IFREG | 0o755, path.read_bytes())
    script = 'usr/bin/first-boot-encrypt'
    unit = 'usr/lib/systemd/system/first-boot-encrypt.service'
    members[script] = (stat.S_IFREG | 0o755, (REPO / 'initrd/first-boot-encrypt.sh').read_bytes())
    members[unit] = (stat.S_IFREG | 0o644, (REPO / 'initrd/first-boot-encrypt.service').read_bytes())
    members['usr/lib/systemd/system/sysinit.target.wants/first-boot-encrypt.service'] = (
        stat.S_IFLNK | 0o777, b'../first-boot-encrypt.service')
    dropin = ('usr/lib/systemd/system/dev-disk-by\\x2duuid-' + uuid.replace('-', '\\x2d') +
              '.device.d/first-boot-encrypt.conf')
    members[dropin] = (stat.S_IFREG | 0o644,
                       b'[Unit]\nJobTimeoutSec=infinity\nJobRunningTimeoutSec=infinity\n')

    def archive(items):
        data = bytearray()
        for name, (mode, body) in [*items.items(), ('TRAILER!!!', (0, b''))]:
            name = name.encode() + b'\0'
            fields = (0, mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(name), 0)
            data.extend(b'070701' + ''.join('%08x' % value for value in fields).encode() + name)
            data.extend(b'\0' * (-len(data) % 4))
            data.extend(body)
            data.extend(b'\0' * (-len(data) % 4))
        return bytes(data)

    errors = []

    def check(ok, message):
        if not ok:
            errors.append(message)

    exec(code)
    stock = archive({'init': (stat.S_IFREG | 0o755, b'fixture stock init')})
    cases = ['valid', 'script-content', 'unit-content', 'script-mode', 'timeout-content', 'stock-tail']
    cases += ['missing:' + name for name in members]
    for case in cases:
        altered = members.copy()
        tail = stock
        if case.startswith('missing:'):
            del altered[case.removeprefix('missing:')]
        elif case == 'script-content':
            altered[script] = (stat.S_IFREG | 0o755, b'exit 0\n')
        elif case == 'unit-content':
            altered[unit] = (stat.S_IFREG | 0o644, b'[Unit]\n')
        elif case == 'script-mode':
            altered[script] = (stat.S_IFREG | 0o644, altered[script][1])
        elif case == 'timeout-content':
            altered[dropin] = (stat.S_IFREG | 0o644, b'[Unit]\nJobTimeoutSec=1\n')
        elif case == 'stock-tail':
            tail = b''
        path = work / 'initramfs.img'
        path.write_bytes(archive(altered) + tail)
        errors.clear()
        early_cpio(path)
        if bool(errors) != (case != 'valid'):
            fail('package inspector mutation %s: %s' % (case, errors))
    print('PASS: early cpio bytes, executable script/binaries/libraries, UUID timeout, stock tail; %d negative mutations' %
          (len(cases) - 1))

# Run the documented manual-build command blocks with offline command stand-ins.
with tempfile.TemporaryDirectory() as directory:
    work = pathlib.Path(directory)
    (work / 'repack').mkdir()
    build = work / 'repack/build-package.sh'
    build.write_text('#!/bin/sh\necho BUILD_CONTINUED\n')
    build.chmod(0o755)
    for document in ('README.md', 'docs/install-guide.md'):
        blocks = re.findall(r'```sh\n(.*?)```', (REPO / document).read_text(), re.S)
        block, = [block for block in blocks if '\nrepack/build-package.sh ' in block]
        for shell in ('sh', 'bash'):
            for broken in ('none', 'zip', 'json'):
                fixtures = ('curl() { return 0; }\nsha256sum() { read -r hash file; '
                            'case "$file" in *.%s) return 1;; *) return 0;; esac; }\n' % broken)
                result = subprocess.run([shell, '-c', fixtures + block], cwd=work, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                if (result.returncode == 0) != (broken == 'none') or (
                        'BUILD_CONTINUED' in result.stdout) != (broken == 'none'):
                    fail('%s: %s continued after failed %s checksum' % (document, shell, broken))
    print('PASS: both documented manual builds stop after ZIP or JSON checksum failure in sh and bash')
