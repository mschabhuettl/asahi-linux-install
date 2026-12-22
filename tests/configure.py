#!/usr/bin/env python3
"""Offline checks of configure-system blocks with command stand-ins.

usage: configure.py [--counter {grubby,flags,packages,fonts,repos}]
A counter removes one check or changes an input; the same assertions must fail.
"""

import ast
import os
import re
import pathlib
import shlex
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SOURCE = (REPO / "configure/configure-system.sh").read_text()
COUNTER = sys.argv[2] if len(sys.argv) == 3 and sys.argv[1] == "--counter" else ""
if sys.argv[1:] and COUNTER not in ("grubby", "flags", "packages", "fonts", "repos"):
    sys.exit(__doc__)


def fail(message):
    sys.exit("FAIL: " + message)


def section(first, last):
    return SOURCE[SOURCE.index(first):SOURCE.index(last)]


def stub(work, name, body):
    path = work / "bin" / name
    path.write_text("#!/bin/bash\nset -euo pipefail\n" + body)
    path.chmod(0o755)


def run(work, code, reject=None, answers=None, **extra):
    env = dict(os.environ, PATH=str(work / "bin") + ":" + os.environ["PATH"], FIXTURE=str(work))
    env.update(extra)
    result = subprocess.run(["bash", "-c", 'set -euo pipefail\n'
                             'die() { echo "configure-system: $*"; exit 1; }\n'
                             'step() { echo "==> $*"; }\n' + code],
                            env=env, input=answers, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if reject:
        if result.returncode == 0 or reject not in result.stdout:
            fail("missing refusal %r:\n%s" % (reject, result.stdout))
    elif result.returncode != 0:
        fail("unexpected stop:\n" + result.stdout)
    return result.stdout


with tempfile.TemporaryDirectory() as directory:
    work = pathlib.Path(directory)
    (work / "bin").mkdir()
    stub(work, "grubby", '''case $1 in
    --info=ALL) test "${GRUBBY_ERROR:-}" != all || exit 4; printf 'index=0\nkernel="zero"\nindex=1\nkernel="one"\nindex=2\nkernel="two"\nindex=3\nkernel="same"\nindex=4\nkernel="same"\n' ;;
    --info=*) test "${GRUBBY_ERROR:-}" != read || exit 4; cat "$FIXTURE/${1#--info=}" ;;
    --update-kernel=*)
        echo "$*" >> "$FIXTURE/updates"
        if [ "${GRUBBY_ERROR:-}" = loss ]; then
            sed -i 's/rootflags=subvol=root //g' "$FIXTURE/${1#--update-kernel=}"
        else
            sed -i 's/rootflags=subvol=root //' "$FIXTURE/${1#--update-kernel=}"
        fi
        ;;
    *) exit 99 ;;
esac
''')
    flag = "rootflags=subvol=root"
    # Entries 3 and 4 belong to the same kernel and carry the argument once each.
    for name, count in (("0", 1), ("1", 1), ("2", 3 if COUNTER == "grubby" else 2), ("3", 1), ("4", 1)):
        (work / name).write_text('args="%s ro"\n' % " ".join([flag] * count))
    code = section("rootflags_count() {", "# No blinking cursor")
    run(work, code)
    for name, count in (("0", 1), ("1", 1), ("2", 1), ("3", 1), ("4", 1)):
        if (work / name).read_text().count(flag) != count:
            fail("wrong rootflags count in " + name)
    if (work / "updates").read_text().splitlines() != ["--update-kernel=2 --remove-args=rootflags=subvol=root"]:
        fail("grubby touched an entry without a duplicate")
    (work / "2").write_text('args="%s ro"\n' % " ".join([flag] * 3))
    run(work, code, reject="boot entry 2")
    (work / "2").write_text('args="%s ro"\n' % flag)
    (work / "0").write_text('args="ro"\n')
    run(work, code, reject="boot entry 0")
    (work / "0").write_text('args="%s ro"\n' % flag)
    for error, message in (("all", "cannot list boot entries"), ("read", "cannot read the boot entry"),
                           ("loss", "must name the root subvolume exactly once")):
        (work / "2").write_text('args="%s %s ro"\n' % (flag, flag))
        run(work, code, reject=message, GRUBBY_ERROR=error)
    print("PASS: boot entry counts, failed queries and complete rootflags loss")

    stub(work, "cryptsetup", '''test "$1" = luksDump
cat "$FIXTURE/dump"
''')
    (work / "crypttab").write_text("luks-fixture UUID=fixture none\n")
    code = section("luks_uuid=", "backup=/root/").replace("/etc/crypttab", str(work / "crypttab"))
    if COUNTER == "flags":
        code = code[:code.index("flags=")]
    flags = ["allow-discards", "no-read-workqueue", "no-write-workqueue"]
    (work / "dump").write_text("Version: 2\nFlags:\t" + "\t".join(flags) + "\n")
    run(work, code)
    remedy = ("sudo cryptsetup refresh --allow-discards --perf-no_read_workqueue "
              "--perf-no_write_workqueue --persistent luks-fixture")
    for missing in flags:
        (work / "dump").write_text("Flags: " + " ".join(f for f in flags if f != missing) + "\n")
        output = run(work, code, reject="missing LUKS flag " + missing)
        if remedy not in output:
            fail("missing command to persist the flags")
    print("PASS: header flags and repair command for each missing flag")

    stub(work, "dnf", '''echo "$*" >> "$FIXTURE/dnf-calls"
if [ "$1 $2 $3" = '-y copr enable' ]; then
    repo="$FIXTURE/repos/_copr:copr.fedorainfracloud.org:${4/\\//:}.repo"
    printf '[copr:copr.fedorainfracloud.org:%s]\\nenabled=1\\n' "${4/\\//:}" > "$repo"
elif [ "$2" = repolist ]; then
    test "${REPO_ERROR:-}" != list || exit 4
    for repo in "$FIXTURE"/repos/*.repo; do
        if grep -qx 'enabled=1' "$repo"; then
            sed -n 's/^\\[\\(.*\\)\\]$/\\1/p' "$repo"
        fi
    done
elif [ "$2" = repoquery ]; then
    shift 4
    printf '%s\\n' "$@"
    test "${REPO_ERROR:-}" != query || exit 4
elif [ "$2" = install ]; then
    excluded=${3#--exclude=}
    shift 3
    for package in "$@"; do
        case ,$excluded, in
            *,$package,*) ;;
            *) echo "$package" >> "$FIXTURE/installed" ;;
        esac
    done
else
    exit 99
fi
''')
    (work / "repos").mkdir()
    code = '. %s\n' % shlex.quote(str(REPO / "settings.env")) + section('step "Font repositories"', 'step "Checking')
    code = code.replace("/etc/yum.repos.d", str(work / "repos"))
    if COUNTER == "repos":
        code = code.replace('if ! awk', 'if awk')
    run(work, code)
    run(work, code)
    expected = {"_copr:copr.fedorainfracloud.org:mschabhuettl:" + p + ".repo"
                for p in ("ttf-meslo-nerd-font-powerlevel10k", "ttf-ms-win11-auto")}
    if {p.name for p in (work / "repos").iterdir()} != expected:
        fail("missing font repositories")
    if sum("copr enable" in line for line in (work / "dnf-calls").read_text().splitlines()) != 2:
        fail("enabled COPR projects again on the second run")
    for contents in ("", "[copr:copr.fedorainfracloud.org:mschabhuettl:ttf-ms-win11-auto]\nenabled=0\n"):
        (work / "repos/_copr:copr.fedorainfracloud.org:mschabhuettl:ttf-ms-win11-auto.repo").write_text(contents)
        (work / "dnf-calls").write_text("")
        run(work, code)
        if "-y copr enable mschabhuettl/ttf-ms-win11-auto" not in (work / "dnf-calls").read_text():
            fail("disabled or incomplete COPR repository was not enabled")
    run(work, code, reject="cannot list enabled repositories", REPO_ERROR="list")
    print("PASS: COPR projects enabled once, disabled/incomplete repositories repaired, query error refused")

    stub(work, "rpm", '''test "$1" = -q
shift
if [ "${RPM_ERROR:-}" = database ]; then echo 'rpmdb: cannot open database'; exit 2; fi
status=0
for package in "$@"; do
    if grep -qxF "$package" "$FIXTURE/installed"; then
        echo "$package-1.0"
    else
        if [ "${RPM_ERROR:-}" = localized ]; then
            echo "Paket $package ist nicht installiert"
        else
            echo "package $package is not installed"
        fi
        status=1
    fi
done
exit "$status"
''')
    code = 'conf=%s\n' % shlex.quote(str(work)) + section('step "Checking', 'step "Host name')
    code += next(line for line in SOURCE.splitlines(True) if line.startswith('dnf -y install --exclude='))
    if COUNTER != "packages":
        code += section('# dnf can leave', 'step "Fonts"')
    code += 'echo AFTER_PACKAGE_CHECK\n'
    for excluded in (False, True):
        (work / "installed").write_text("")
        (work / "packages.txt").write_text("present\nkpat\n" + ("-kpat\n" if excluded else "-other\n"))
        output = run(work, code, reject="package kpat is not installed" if excluded else None)
        if excluded and "AFTER_PACKAGE_CHECK" in output:
            fail("continued after a package was left out")
    run(work, code, reject="Paket kpat", RPM_ERROR="localized")
    run(work, code, reject="after the installation: rpmdb:", RPM_ERROR="database")
    (work / "packages.txt").write_text("present\nkpat\n-other\n")
    run(work, code, reject="cannot query package repositories", REPO_ERROR="query")
    print("PASS: missing packages, localized RPM errors, database and repoquery failures stop")

    stub(work, "fc-list", 'cat "$FIXTURE/families"\n')
    fontdir = work / "fonts/ttf-ms-win11-auto"
    fontdir.mkdir(parents=True)
    code = section('step "Fonts"', '# The official KDE image') + 'echo AFTER_FONTS\n'
    if COUNTER == "fonts":
        code = code.replace('die "the Microsoft font', 'echo "')
    (work / "families").write_text("MesloLGS NF\nCalibri\nSegoe UI,Segoe UI Semibold\n")
    if "AFTER_FONTS" not in run(work, code):
        fail("stopped although all fonts are there")
    for families, missing in (("MesloLGS NF\n", "Calibri"), ("MesloLGS NF\nSegoe UI\n", "Calibri"),
                              ("MesloLGS NF\nCalibri\nSegoe UI Semibold\n", "Segoe UI")):
        (work / "families").write_text(families)
        output = run(work, code, reject="the Microsoft font %s is missing" % missing)
        if "AFTER_FONTS" in output:
            fail("continued without the Microsoft fonts")
    (work / "families").write_text("Calibri\nSegoe UI\n")
    run(work, code, reject="MesloLGS NF is missing")
    if "microsoft_fonts_pending" in SOURCE or "have not arrived" in SOURCE:
        fail("a late report about the Microsoft fonts is left")
    print("PASS: missing Meslo or Microsoft fonts stop the run")

    home = work / "home/tester"
    (home / ".config/git").mkdir(parents=True)
    code = 'USERNAME=tester\n' + section('author_name=', 'step "Font repositories"')
    code = code.replace('/home/', str(work / 'home') + '/')
    code += 'printf "IDENTITY=%s|%s\\n" "$author_name" "$author_email"\n'
    for config, answers in (("[user]\nname = Test Name\n", "test@example.org\n"),
                            ("[user]\nemail = test@example.org\n", "Test Name\n"),
                            ("[user]\nname = Test Name\nemail = test@example.org\n", ""),
                            ("", "Test Name\ntest@example.org\n")):
        (home / ".config/git/config").write_text(config)
        expected = "IDENTITY=Test Name|test@example.org" if answers else "IDENTITY=|"
        if expected not in run(work, code, answers=answers):
            fail("incomplete Git identity was not repaired, or complete identity would be rewritten")
    # git stops in a working directory the user cannot read: the stand-in for runuser does too.
    stub(work, "runuser", 'shift 3\n[ "$PWD" = "$FIXTURE/home/tester" ] || { echo "fatal: error reading .git"; exit 128; }\n'
                          'exec "$@"\n')
    (home / ".config/git/config").write_text("")
    code = 'USERNAME=tester author_name="Test Name" author_email=test@example.org\n'
    code += section('as_user=(', '# dialout')
    code += section('if [ -n "$author_name" ] && [ -n "$author_email" ]; then', '(cd "/home/$USERNAME" && "${as_user[@]}" bash')
    run(work, code.replace('/home/', str(work / 'home') + '/'))
    if "email = test@example.org" not in (home / ".config/git/config").read_text():
        fail("Git identity not written")
    print("PASS: missing Git name and email prompted separately, written from the user's home")

    stub(work, "cryptsetup", '''echo "$*" >> "$FIXTURE/cryptsetup-calls"
case $1 in
    luksHeaderBackup) printf valid > "$4" ;;
    luksDump) test "$(cat "$2")" = valid ;;
    luksUUID)
        case ${BACKUP_ERROR:-}:$2 in
            both:* | backup:*.tmp | device:/dev/*) exit 4 ;;
            empty:*) exit 0 ;;
            mismatch:*.tmp) echo other ;;
            *) echo fixture ;;
        esac
        ;;
    *) exit 99 ;;
esac
''')
    stub(work, "sync", 'test "${BACKUP_ERROR:-}" != interrupted\n')
    code = 'luks_uuid=fixture\n' + section('check_backup() {', 'step "Services"')
    code = code.replace('/root/luks-backups', str(work / 'backups'))
    backup = work / 'backups/luks-fixture.img'
    for error, message in (("", None), ("both", "cannot read the backup UUID"),
                           ("backup", "cannot read the backup UUID"),
                           ("device", "cannot read the device UUID"),
                           ("empty", "different or empty UUID"),
                           ("mismatch", "different or empty UUID")):
        backup.unlink(missing_ok=True)
        run(work, code, reject=message, BACKUP_ERROR=error)
        if backup.exists() != (error == ""):
            fail("invalid header backup published")
    backup.write_text('broken')
    run(work, code, reject="invalid LUKS header backup")
    if backup.read_text() != 'broken':
        fail("existing invalid header backup overwritten")
    backup.write_text('valid')
    (work / 'cryptsetup-calls').write_text('')
    run(work, code)
    if 'luksDump ' + str(backup) not in (work / 'cryptsetup-calls').read_text():
        fail("existing header backup was not checked")
    backup.unlink()
    # Failure after creating the temporary header must leave the final name absent.
    stub(work, 'sync', 'if [ "${BACKUP_ERROR:-}" = interrupted ]; then echo INTERRUPTED; exit 4; fi\n')
    run(work, code, reject='INTERRUPTED', BACKUP_ERROR='interrupted')
    if backup.exists() or not backup.with_suffix('.img.tmp').exists():
        fail("interrupted first backup left a final file or never created a temporary file")
    run(work, code)
    if backup.read_text() != 'valid' or backup.with_suffix('.img.tmp').exists():
        fail("retry did not publish the validated header backup")
    print("PASS: existing/new header checks, UUID failures, interrupted creation and retry")

    etc = work / 'etc'
    resolved = work / 'run/systemd/resolve'
    etc.mkdir()
    resolved.mkdir(parents=True)
    stub(work, 'systemctl', '''echo "$*" >> "$FIXTURE/services"
case "$*" in
    '-q is-active systemd-resolved.service') test "${RESOLVED_ACTIVE:-no}" = yes ;;
    '-q is-enabled systemd-resolved.service') exit 0 ;;
    '-q is-enabled '*) exit 1 ;;
esac
''')
    stub(work, 'nmcli', '''echo "nmcli $*" >> "$FIXTURE/services"
test "$*" = 'general reload dns-full' || exit 2
rm -f "$FIXTURE/etc/resolv.conf"
test "${NETWORK_ERROR:-no}" != no || echo nameserver > "$FIXTURE/etc/resolv.conf"
''')
    stub(work, 'getent', '''test "$*" = 'ahosts mirrors.fedoraproject.org' || exit 2
test -s "$FIXTURE/etc/resolv.conf" && test ! -L "$FIXTURE/etc/resolv.conf"
''')
    stub(work, 'curl', '''if [ "${RESOLVED_ACTIVE:-no}" != yes ] && [ -L "$FIXTURE/etc/resolv.conf" ]; then exit 6; fi
''')
    code = section('# An interrupted switch', '# The questions come first')
    code = code.replace('/etc/resolv.conf', str(etc / 'resolv.conf'))
    code = code.replace('/run/systemd/resolve/', str(resolved) + '/')
    for target, active in ((None, 'no'), ('stub-resolv.conf', 'no'), ('resolv.conf', 'no'),
                           ('stub-resolv.conf', 'yes')):
        (etc / 'resolv.conf').unlink(missing_ok=True)
        (work / 'services').write_text('')
        if target:
            (resolved / target).write_text('nameserver 127.0.0.53\n')
            (etc / 'resolv.conf').symlink_to(resolved / target)
        run(work, code, RESOLVED_ACTIVE=active,
            reject='the switch away from systemd-resolved was interrupted' if active == 'no' else None)
        if (work / 'services').read_text() != '-q is-active systemd-resolved.service\n':
            fail('the resolver check changed something')
    (etc / 'resolv.conf').unlink()
    (etc / 'resolv.conf').write_text('nameserver 192.0.2.1\n')
    run(work, code)
    print('PASS: an interrupted switch away from resolved stops with the command that finishes it')

    stub(work, 'dnf', ':\n')
    code = 'excluded=; packages=(fixture)\n' + section('dnf -y install --exclude=', '# Parts of Minimal')
    code += section('step "Services"', 'step "Shell and settings')
    code += section('bash "$conf/boot-screen.sh" graphical', 'step "Done.').split('\n', 1)[1]
    code = code.replace('/etc/', str(etc) + '/')
    (etc / 'plasmalogin.conf.d').mkdir()
    wizard = etc / 'plasmalogin.conf.d/99-plasma-setup.conf'
    wizard.write_text('autologin')
    (work / 'services').write_text('')
    run(work, code, reject='NetworkManager did not write', NETWORK_ERROR='yes')
    if not (etc / 'plasma-setup-done').exists() or wizard.exists():
        fail('DNS failure left the desktop setup wizard enabled')
    if 'plasmalogin.service' in (work / 'services').read_text() or 'graphical.target' in (work / 'services').read_text():
        fail('DNS failure enabled graphical login')
    run(work, code)
    if 'set-default graphical.target' not in (work / 'services').read_text():
        fail('successful configuration did not enable graphical login')
    print('PASS: wizard disabled before DNS failure, graphical login only after success')

    screen = (REPO / 'configure/boot-screen.sh').read_text()
    code = 'set -- graphical\n' + screen[screen.index('        # Nothing to rebuild'):]
    code = code.replace('/usr/lib/modules', str(work / 'modules')).replace('/boot/', str(work / 'boot') + '/')
    # Run the production branch and its common rebuild/check tail.
    code = 'case graphical in\n graphical)\n' + code.removeprefix('set -- graphical\n')
    code = 'set -- graphical\n' + code
    (work / 'boot').mkdir()
    for version in ('old', 'new'):
        (work / 'modules' / version).mkdir(parents=True)
        (work / 'modules' / version / 'vmlinuz').touch()
    stub(work, 'lsinitrd', 'cat "$1"\n')
    stub(work, 'dracut', '''echo "$*" >> "$FIXTURE/dracut-calls"
if [ "${DRACUT_ERROR:-no}" = no ]; then
    for kernel in "$FIXTURE"/modules/*/vmlinuz; do
        version=${kernel%/vmlinuz}
        echo asahi-passphrase.plymouth > "$FIXTURE/boot/initramfs-${version##*/}.img"
    done
fi
''')
    for present in (('old',), ('0-rescue',), ('old', 'new')):
        for image in (work / 'boot').iterdir():
            image.unlink()
        (work / 'dracut-calls').write_text('')
        for version in present:
            (work / 'boot' / ('initramfs-' + version + '.img')).write_text('asahi-passphrase.plymouth\n')
        run(work, code)
        if bool((work / 'dracut-calls').read_text()) != (present != ('old', 'new')):
            fail('missing kernel initramfs did not trigger rebuild, or complete images rebuilt')
        if not (work / 'boot/initramfs-new.img').exists():
            fail('newest initramfs absent after graphical setup')
    (work / 'boot/initramfs-new.img').unlink()
    run(work, code, reject='graphical theme is missing', DRACUT_ERROR='yes')
    print('PASS: missing newest/rescue-only initramfs rebuilt, failed regeneration detected')

    result = subprocess.run(['bash', str(REPO / 'tests/nvram.sh')])
    if result.returncode != 0:
        fail('NVRAM partition regression')
    nvram = (REPO / 'configure/boot-preference.sh').read_text()
    nvram = nvram.replace('. /usr/local/share/asahi-linux-install/settings.env',
                          'NVRAM_BOOT_PREFERENCE=system:BootPreference=%00')
    nvram = nvram.replace('device=${NVRAM_DEVICE:-/dev/mtd/by-name/nvram}',
                          'device=$FIXTURE')
    stub(work, 'asahi-nvram', '''case $1 in
    write) touch "$FIXTURE/nvram-written" ;;
    read)
        if [ -f "$FIXTURE/nvram-written" ]; then
            if [ "$NVRAM_ERROR" = read ]; then exit 4; fi
            echo "$2=%01"
        elif [ "$2" = system:BootPreference ]; then
            echo "$2=%01"
        else
            exit 1
        fi
        ;;
esac
''')
    for error, message in (('read', 'cannot read back'), ('value', 'readback differs')):
        (work / 'nvram-written').unlink(missing_ok=True)
        run(work, nvram, reject=message, NVRAM_ERROR=error)
    print('PASS: NVRAM other partition refused, failed or mismatched readback refused')

# Exercise guest assertions without importing or starting a guest.
guest_tree = ast.parse((REPO / 'tests/run.py').read_text())
guest_checks = {node.name: node for node in guest_tree.body if isinstance(node, ast.FunctionDef)}


def guest_failure(message):
    raise AssertionError(message)


def guest_check(name, replies, reject=False):
    answers = iter(replies)
    namespace = dict(sh=lambda *args: next(answers), fail=guest_failure, log=lambda *args: None,
                     console=lambda g: '', re=re,
                     TIMEOUT_LINES=['Timed out waiting for device', 'Dependency failed for', 'timed out'])
    exec(compile(ast.Module(body=[guest_checks[name]], type_ignores=[]), 'guest-check', 'exec'), namespace)
    try:
        namespace[name](None)
    except AssertionError:
        if not reject:
            raise
    else:
        if reject:
            fail('guest assertion accepted invalid result: ' + name)


for source in ('/dev/vda3', '/dev/vda3[/root]'):
    guest_check('check_plain', [(0, source + ' btrfs\nbtrfs\n')])
for output in ('/dev/vda3 ext4\next4\n', '/dev/vdb3 btrfs\nbtrfs\n', ''):
    guest_check('check_plain', [(0, output)], reject=True)
guest_check('check_no_timeouts', [(0, 'normal boot\n')])
guest_check('check_no_timeouts', [(127, '')], reject=True)
guest_check('check_no_timeouts', [(0, 'Timed out waiting for device')], reject=True)
guest_check('check_no_denials', [(1, '<no matches>\n'), (0, 'normal boot\n')])
guest_check('check_no_denials', [(0, ''), (0, '')])
for replies in ([(127, '')], [(1, 'cannot read audit log')], [(0, ''), (127, '')],
                [(0, 'avc: denied')], [(1, '<no matches>'), (0, 'avc:  denied')]):
    guest_check('check_no_denials', replies, reject=True)
print('PASS: guest assertions reject wrong root type, failed journal/audit reads and denials')

class PreparationGuest:
    def start(self): pass
    def expect(self, *args): pass
    def wait_ssh(self, *args): pass
    def kill(self): pass
    def poweroff(self):
        fail('guest continued after a failed user-leftover preparation')


namespace = dict(guest=lambda *args: PreparationGuest(), base=lambda name: name,
                 unlock=lambda g: None, USER_PROMPT='', USER='tester',
                 sh=lambda *args: (1, 'useradd failed'), fail=guest_failure)
exec(compile(ast.Module(body=[guest_checks['test_user_leftover']], type_ignores=[]),
             'guest-preparation', 'exec'), namespace)
try:
    namespace['test_user_leftover']()
except AssertionError as error:
    if 'cannot prepare' not in str(error):
        raise
else:
    fail('failed user-leftover preparation was accepted')

# The package counter must pass only for a completed run with its expected refusal.
configure = guest_checks['test_configure']
body = next(node for node in configure.body if isinstance(node, ast.Try)).body
first = next(i for i, node in enumerate(body) if isinstance(node, ast.If) and
             ast.unparse(node.test) == 'not status.isdecimal()')
last = next(i for i, node in enumerate(body[first:], first) if isinstance(node, ast.If) and
            ast.unparse(node.test) == 'COUNTER')
function = ast.parse('def package_result(): pass').body[0]
function.body = body[first:last + 1]
code = compile(ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[])),
               'guest-package-counter', 'exec')
for status, grep_status, accepted in (('1', 0, True), ('0', 0, False), ('1', 1, False), ('', 0, False)):
    namespace = dict(status=status, COUNTER=True, package_counter=False, before='same', after='same',
                     g=None, sh=lambda *args: (grep_status, ''), fail=guest_failure, log=lambda *args: None)
    exec(code, namespace)
    try:
        namespace['package_result']()
    except AssertionError:
        if accepted:
            raise
    else:
        if not accepted:
            fail('package counter accepted success, wrong failure or unfinished run')
print('PASS: failed guest preparation refused; package counter distinguishes expected rejection from acceptance')
