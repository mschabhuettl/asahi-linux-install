#!/usr/bin/env python3
"""Boot tests for the first boot encryption, run in emulated aarch64 guests.

usage: run.py <test> [--counter]
       run.py configure --counter-packages

A test exits 0 when it passes. With --counter the same assertions run with one
thing flipped (the input, or the fix taken out), and the run has to fail.

Besides the variables read by guest.py:

  ASAHI_LUKS_UUID   LUKS UUID the patched image was built with; required
  ASAHI_SLOT        number added to the SSH port, for runs in parallel

Disks expected in $ASAHI_WORK/base:

  stock.qcow2       unmodified image                 (make-disk.sh)
  patched.qcow2     image after repack/patch-image.sh
  root-space.qcow2  patched, no extra root space          (make-disk.sh, extra 0)
  no-timeout.qcow2  patched, device timeout fix removed   (make-variant.sh)
  no-resume.qcow2   patched, resume branch removed        (make-variant.sh)
  crash.qcow2       patched, script killed before the prompt (make-variant.sh)
  short-retry.qcow2, short-retry-unordered.qcow2, display.qcow2, display-us.qcow2
  two-installations.qcow2, noise.qcow2, noise-loud.qcow2
                    further variants                      (make-variant.sh)
  patched-big.qcow2 the patched image with a root partition of 24 GiB, for the chain
  encrypted.qcow2   written by the "encrypt" test, with encrypted.vars

The chain tests run one after the other, each on the disk the one before left behind:
chain (chain-user.qcow2), configure (configured.qcow2), desktop, boot-screen. They need
ASAHI_MEM=4096. The disks they leave are overlays: do not remove the ones below them.
"""

import hashlib
import os
import pathlib
import re
import shlex
import shutil
import struct
import subprocess
import sys
import time

import pexpect

from guest import WORK, Guest, fail, fresh_vars, log, overlay

UUID = os.environ["ASAHI_LUKS_UUID"]
SLOT = int(os.environ.get("ASAHI_SLOT", "0"))
BASE = os.path.join(WORK, "base")
RUN = os.path.join(WORK, "run")
PASSPHRASE = "correct horse battery"
SETTINGS = pathlib.Path(__file__).resolve().parent.parent / "settings.env"
USER = subprocess.check_output(["bash", "-c", '. "$1"; printf "%s" "$USERNAME"',
                                "bash", str(SETTINGS)], text=True)
PASSWORD = "user password 1"
# Keys by their position on a US keyboard, and what the German keymap makes of them.
KEYS = ["z", "y", "z", "y", "a", "b", "c", "1", "2", "3"]
KEYS_GERMAN = "yzyzabc123"
MIB = 1024 * 1024

NEW_PROMPT = "New passphrase for the disk encryption"
REPEAT_PROMPT = "Repeat the passphrase"
RESUME_PROMPT = "Passphrase to continue the disk encryption"
UNLOCK_PROMPT = "Please enter passphrase for disk"
USER_PROMPT = "New password for " + USER
USER_REPEAT = "Repeat the password"
USER_CREATED = "User %s created" % USER
FINISHED = "Encryption finished"
PROGRESS = r"Progress: +(\d+)\.\d%"
# What systemd prints when a job runs into its timeout.
TIMEOUT_LINES = ["Timed out waiting for device", "Dependency failed for", "timed out"]


def base(name):
    return os.path.join(BASE, name)


def guest(test, disk, vars_file=None, display=False):
    os.makedirs(RUN, exist_ok=True)
    name = test + ("-counter" if COUNTER else "")
    if vars_file is None:
        vars_file = fresh_vars(os.path.join(RUN, name + ".vars"))
    else:
        vars_file = shutil.copyfile(vars_file, os.path.join(RUN, name + ".vars"))
    g = Guest(name, overlay(disk, os.path.join(RUN, name + ".qcow2")), vars_file, SLOT, display)
    if os.path.exists(g.logfile):
        os.remove(g.logfile)
    return g


def console(g):
    g.child.logfile_read.flush()
    with open(g.logfile, errors="replace") as f:
        return f.read()


# Offline inspection of a disk image.

def root_partition(disk):
    """Return (first MiB, size in MiB) of the third GPT partition (4096-byte sectors)."""
    head = os.path.join(RUN, "gpt.%d.raw" % os.getpid())
    subprocess.run(["qemu-img", "dd", "-O", "raw", "bs=1M", "count=1", "if=" + disk, "of=" + head],
                   check=True, stdout=subprocess.DEVNULL)
    with open(head, "rb") as f:
        data = f.read()
    os.remove(head)
    entry = data[2 * 4096 + 2 * 128:][:128]
    first, last = struct.unpack_from("<QQ", entry, 32)
    return first * 4096 // MIB, (last - first + 1) * 4096 // MIB


def extract_root(disk, out, mib=None):
    """Copy the root partition (or its first mib MiB) out of a qcow2 image."""
    start, size = root_partition(disk)
    # qemu-img dd counts "count" from the start of the input, not from "skip".
    subprocess.run(["nice", "qemu-img", "dd", "-O", "raw", "bs=1M", "skip=%d" % start,
                    "count=%d" % (start + (mib or size)), "if=" + disk, "of=" + out],
                   check=True, stdout=subprocess.DEVNULL)
    return out


def root_digest(disk):
    part = extract_root(disk, os.path.join(RUN, "root.%d.raw" % os.getpid()))
    digest = hashlib.sha256()
    with open(part, "rb") as f:
        while chunk := f.read(8 * MIB):
            digest.update(chunk)
    os.remove(part)
    return digest.hexdigest()


def count_bytes(path, needle):
    out = subprocess.run(["grep", "-c", "-a", "-F", needle, path], stdout=subprocess.PIPE, text=True)
    return int(out.stdout)


def luks_dump(disk):
    head = extract_root(disk, os.path.join(RUN, "luks.%d.raw" % os.getpid()), mib=32)
    try:
        return subprocess.run(["cryptsetup", "luksDump", head], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True).stdout
    finally:
        os.remove(head)


def check_disk_encrypted(disk, passphrase=PASSPHRASE):
    """The root partition is a finished LUKS2 device with our UUID and passphrase, without
    readable file system data."""
    part = extract_root(disk, os.path.join(RUN, "root.%d.raw" % os.getpid()))
    try:
        dump = subprocess.run(["cryptsetup", "luksDump", part], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True).stdout
        if "Version:" not in dump or "2" not in dump.split("Version:")[1].split("\n")[0]:
            fail("root partition is not LUKS2:\n" + dump)
        if UUID not in dump:
            fail("LUKS UUID is not the chosen one:\n" + dump)
        if "online-reencrypt" in dump:
            fail("encryption is unfinished:\n" + dump)
        opened = subprocess.run(["cryptsetup", "open", "--test-passphrase", "--key-file", "-", part],
                                input=passphrase.encode())
        if opened.returncode != 0:
            fail("the passphrase %r does not open the LUKS header" % passphrase)
        for needle in ("_BHRfS_M", "system_u:object_r"):
            hits = count_bytes(part, needle)
            if hits:
                fail("plain text %r found %d times in the root partition" % (needle, hits))
    finally:
        os.remove(part)
    log("disk: LUKS2, chosen UUID, finished, passphrase accepted, no plain text")


# Checks inside the running guest.

def sh(g, command, timeout=300):
    rc, out = g.ssh(command, timeout=timeout)
    log("%s: $ %s -> %d\n%s" % (g.name, command, rc, out.rstrip()))
    return rc, out


def check_plain(g):
    rc, out = sh(g, "findmnt -no SOURCE,FSTYPE /; lsblk -dno FSTYPE /dev/vda3")
    if rc != 0 or "/dev/vda3" not in out or "crypt" in out:
        fail("root is not a plain file system on the partition")
    lines = out.strip().splitlines()
    if (len(lines) != 2 or lines[0].split() not in
            (["/dev/vda3", "btrfs"], ["/dev/vda3[/root]", "btrfs"]) or lines[1] != "btrfs"):
        fail("root source or file system type is not the expected plain Btrfs: " + out)
    log("guest: root is plain btrfs on the partition")


def check_encrypted(g):
    rc, out = sh(g, "findmnt -no SOURCE,FSTYPE /; lsblk -dno FSTYPE /dev/vda3; "
                    "cryptsetup luksDump /dev/vda3 | grep -c online-reencrypt; "
                    "cryptsetup status luks-%s | grep -E 'type|cipher|device:'" % UUID)
    lines = out.split("\n")
    if len(lines) < 3:
        fail("unexpected answer from the guest")
    if "/dev/mapper/luks-" + UUID not in lines[0] or "btrfs" not in lines[0]:
        fail("root is not btrfs on the LUKS device")
    if lines[1].strip() != "crypto_LUKS":
        fail("the partition is not LUKS")
    if lines[2].strip() != "0":
        fail("the encryption is unfinished")
    log("guest: root is btrfs on LUKS, encryption finished")


def check_grown(g):
    """systemd-growfs has grown the file system to the size of the LUKS device."""
    rc, out = sh(g, "blockdev --getsize64 /dev/mapper/luks-%s; "
                    "btrfs inspect-internal dump-super /dev/mapper/luks-%s | grep ^total_bytes" % (UUID, UUID))
    device, fs = (int(re.findall(r"\d+", line)[0]) for line in out.strip().split("\n"))
    if fs != device:
        fail("file system has %d bytes, device has %d" % (fs, device))
    log("guest: file system fills the LUKS device (%d bytes)" % fs)


def check_no_timeouts(g):
    """No job ran into its timeout during this boot. The console is not enough: systemd
    prints no status lines while a passphrase prompt waits."""
    text = console(g)
    rc, out = sh(g, "journalctl -b -o cat --no-pager")
    if rc != 0:
        fail("cannot read the boot journal: " + out)
    for line in TIMEOUT_LINES:
        if line in text or line in out:
            fail("a job timed out: %r" % line)
    log("console and journal: no job timed out")


# Building blocks.

def freeze(g, name):
    """Keep the disk of a finished test as the base of the tests that follow. It stays
    an overlay of the disk the test started from."""
    os.replace(g.disk, base(name + ".qcow2"))
    shutil.copyfile(g.vars_file, base(name + ".vars"))
    log("frozen as %s.qcow2 and %s.vars" % (name, name))


def guest_clock(g):
    """Seconds on the guest's clock, from the last time stamp on the console. Host time is
    no measure: the guest clock follows the executed instructions."""
    return int(re.findall(r"\[ *(\d+)\.\d{6}\] ", console(g))[-1])


def first_boot(g, pause=0, key_delay=0.0, need=0):
    """Answer both prompts of the first boot and wait for the end of the encryption.
    pause is host time per prompt, need the time that has to pass on the guest clock."""
    g.start()
    before = None
    for prompt in (NEW_PROMPT, REPEAT_PROMPT):
        g.expect(prompt, 1800)
        if before is None:
            before = guest_clock(g)
        log("%s: prompt %r, waiting %d s" % (g.name, prompt, pause))
        g.drain(pause + 2)
        g.type(PASSPHRASE, key_delay)
    g.expect("Encrypting /dev", 600)
    waited = guest_clock(g) - before
    log("%s: %d s passed on the guest clock at the prompts" % (g.name, waited))
    if waited < need:
        fail("the guest clock advanced only %d s" % waited)
    started = time.time()
    g.expect(FINISHED, 7200)
    log("%s: encryption took %d s" % (g.name, time.time() - started))
    # systemd's status line of a long running job would overwrite the progress.
    during = console(g).split("Encrypting /dev")[-1]
    if "start running" in during:
        fail("systemd printed job status lines during the encryption")
    if not re.search(PROGRESS + r".*Do not switch off", during):
        fail("no progress line with the warning")


def unlock(g, passphrase=PASSPHRASE, pause=0, timeout=1800):
    g.expect(UNLOCK_PROMPT, timeout)
    g.drain(pause + 2)
    g.type(passphrase)


def unlock_configured(g):
    """Unlock a system that configure-system has switched to the graphical boot screen:
    Plymouth asks on the serial line or, failing that, on the screen."""
    try:
        g.expect(UNLOCK_PROMPT, 900)
    except pexpect.TIMEOUT:
        log("no prompt on the serial line, typing on the screen")
        g.press(qcodes(PASSPHRASE))
        return
    g.drain(2)
    g.type(PASSPHRASE)


def unlock_time(g):
    """Seconds on the guest clock between the start and the end of systemd-cryptsetup,
    which is the time the unlock prompt was open."""
    rc, out = sh(g, "journalctl -b -o short-monotonic --no-pager | "
                    "grep -E '(Starting|Finished) systemd-cryptsetup@'")
    stamps = [float(x) for x in re.findall(r"^\[ *(\d+\.\d+)\]", out, re.M)]
    return stamps[1] - stamps[0]


# Tests.

def test_stock():
    """The unmodified image boots and runs unencrypted.
    Counter: the assertions of an encrypted system on the same boot."""
    g = guest("stock", base("stock.qcow2"))
    try:
        g.start()
        g.wait_ssh(3600)
        if COUNTER:
            check_encrypted(g)
        else:
            check_plain(g)
    finally:
        g.kill()


def test_encrypt():
    """The first boot of the patched image encrypts and reaches the running system; the
    result is frozen for the follow-up tests.
    Counter: the assertion of a plain system on the encrypted one."""
    g = guest("encrypt", base("patched.qcow2"))
    try:
        first_boot(g)
        g.wait_ssh(3600)
        if COUNTER:
            check_plain(g)
        check_encrypted(g)
        check_grown(g)
        check_no_timeouts(g)
        g.poweroff()
    finally:
        g.kill()
    check_disk_encrypted(g.disk)
    # Replace by rename: guests that still run on the old file keep it.
    subprocess.run(["nice", "qemu-img", "convert", "-O", "qcow2", g.disk, base("encrypted.new")],
                   check=True)
    os.replace(base("encrypted.new"), base("encrypted.qcow2"))
    shutil.copyfile(g.vars_file, base("encrypted.vars"))
    log("frozen as encrypted.qcow2 and encrypted.vars")


def test_mismatch():
    """Two different passphrases: the guest powers off and the partition is untouched.
    Counter: two equal passphrases."""
    g = guest("mismatch", base("patched.qcow2"))
    try:
        g.start()
        g.expect(NEW_PROMPT, 1800)
        g.type(PASSPHRASE)
        g.expect(REPEAT_PROMPT, 600)
        g.type(PASSPHRASE if COUNTER else PASSPHRASE + "x")
        if g.expect(["do not match", "Encrypting /dev"], 600) != 0:
            fail("the encryption started")
        g.wait_exit(600)
    finally:
        g.kill()
    if root_digest(g.disk) != root_digest(base("patched.qcow2")):
        fail("the root partition changed")
    log("guest powered off, root partition identical to the image")


def test_script_failure():
    """The first boot script dies unexpectedly: the unit's FailureAction powers the guest
    off and the partition is untouched. No counter-test."""
    g = guest("script-failure", base("crash.qcow2"))
    try:
        g.start()
        try:
            g.expect(NEW_PROMPT, 1800)
            fail("the prompt appeared")
        except pexpect.EOF:
            pass
    finally:
        g.kill()
    if root_digest(g.disk) != root_digest(base("patched.qcow2")):
        fail("the root partition changed")
    log("guest powered off, root partition identical to the image")


def test_second_installation():
    """A second disk carries a LUKS header with the UUID of this package, as an earlier
    installation of the same package would: the first boot refuses and writes nothing.
    Counter: the script without that check."""
    name = "two-installations.qcow2" if COUNTER else "patched.qcow2"
    g = guest("second-installation", base(name))
    g.second_disk = os.path.join(RUN, "second-installation.luks")
    with open(g.second_disk, "wb") as f:
        f.truncate(32 * MIB)
    subprocess.run(["cryptsetup", "luksFormat", "--batch-mode", "--uuid", UUID, "--pbkdf", "pbkdf2",
                    "--pbkdf-force-iterations", "1000", "--key-file", "-", g.second_disk],
                   input=b"other installation", check=True)
    try:
        g.start()
        try:
            found = g.child.expect(["belong to an installation of this package", NEW_PROMPT,
                                    UNLOCK_PROMPT], 1800)
        except pexpect.EOF:
            fail("the guest went off without the message")
        if found != 0:
            fail("the first boot did not refuse with a second installation on the machine")
        g.child.expect(pexpect.EOF, 600)
    finally:
        g.kill()
        os.remove(g.second_disk)
    if root_digest(g.disk) != root_digest(base("patched.qcow2")):
        fail("the root partition changed")
    log("the first boot refused, root partition identical to the image")


def test_root_space():
    """A file system filling its partition is refused before any write.
    Counter: the normal disk with room for the header reaches the prompt."""
    disk = base("patched.qcow2" if COUNTER else "root-space.qcow2")
    g = guest("root-space", disk)
    try:
        g.start()
        found = g.expect(["less than 32 MiB free behind the file system on /dev/vda3, "
                          "choose a larger partition", NEW_PROMPT], 1800)
        if found != 0:
            fail("the first boot did not refuse a full root partition")
        g.wait_exit(600)
    finally:
        g.kill()
    if root_digest(g.disk) != root_digest(disk):
        fail("the root partition changed")
    log("the first boot refused, root partition identical to the image")


def test_second_boot():
    """The encrypted system asks for the passphrase and boots with it; the flags that the
    first boot stored in the LUKS header are in effect. No counter-test."""
    g = guest("second-boot", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        unlock(g)
        g.wait_ssh(3600)
        check_encrypted(g)
        rc, out = sh(g, "cryptsetup status luks-%s | grep flags" % UUID)
        for flag in ("discards", "no_read_workqueue", "no_write_workqueue"):
            if flag not in out:
                fail("LUKS flag %s is not active: %r" % (flag, out))
        log("guest: " + out.strip())
        # Kernel messages below errors stay off the console, on every boot. The level
        # itself is checked after the user prompt, which lowers it while it waits.
        rc, out = sh(g, "cat /proc/cmdline")
        if "loglevel=3" not in out:
            fail("no loglevel=3 on the command line: " + out)
        check_no_timeouts(g)
    finally:
        g.kill()


def test_wrong_passphrase():
    """A wrong passphrase is refused: the prompt comes back and the root stays locked.
    Counter: the correct passphrase."""
    g = guest("wrong-passphrase", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        passphrase = PASSPHRASE if COUNTER else "not the passphrase"
        unlock(g, passphrase)
        # The prompt is redrawn with one more star for every key. After the last redraw
        # either a new prompt follows or the device gets opened.
        g.expect(r"::\*{%d}[^*]" % len(passphrase), 600)
        try:
            again = g.expect([UNLOCK_PROMPT, "Finished.*systemd-cryptsetup@", "BTRFS: device label"],
                             900) == 0
        except pexpect.TIMEOUT:
            again = False
        if not again:
            fail("no second prompt: the passphrase was accepted")
        log("prompt came back, root still locked")
    finally:
        g.kill()


def test_slow_typing():
    """Long pauses and slow typing on the first boot and at a later unlock: nothing times out.
    Counter: the image without the device timeout fix."""
    g = guest("slow-typing", base("no-timeout.qcow2" if COUNTER else "patched.qcow2"))
    try:
        first_boot(g, pause=400, key_delay=1.0, need=120)
        g.wait_ssh(3600)
        check_no_timeouts(g)
        check_encrypted(g)
    finally:
        g.kill()

    g = guest("slow-unlock", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        unlock(g, pause=1200)
        g.wait_ssh(3600)
        waited = unlock_time(g)
        log("%s: the prompt was open for %d s on the guest clock" % (g.name, waited))
        if waited < 120:
            fail("the guest clock advanced only %d s" % waited)
        check_no_timeouts(g)
        check_encrypted(g)
    finally:
        g.kill()


def answer_prompts(g):
    """Answer whatever the first boot script asks: twice on a plain partition, once on an
    unfinished one."""
    if g.expect([NEW_PROMPT, RESUME_PROMPT], 1800) == 0:
        g.type(PASSPHRASE)
        g.expect(REPEAT_PROMPT, 600)
    g.type(PASSPHRASE)


def test_power_loss():
    """QEMU is killed three seconds after the encryption has started, and again in the
    middle of the continued run; the next boot finishes it and the data is intact.
    Counter: the image without the resume branch, with the second cut only."""
    g = guest("power-loss", base("no-resume.qcow2" if COUNTER else "patched.qcow2"))
    try:
        g.start()
        answer_prompts(g)
        if not COUNTER:
            g.expect("Encrypting /dev", 600)
            g.drain(3)
            g.kill()
            early = "pending reencryption" if "online-reencrypt" in luks_dump(g.disk) else "no LUKS header"
            log("killed at the start: %s on the disk" % early)
            g.start()
            answer_prompts(g)
        while True:
            g.expect(PROGRESS, 1800)
            if int(g.child.match.group(1)) >= 50:
                break
        g.kill()
        log("killed at %s%%" % g.child.match.group(1))
        if "online-reencrypt" not in luks_dump(g.disk):
            fail("no unfinished LUKS header after the kill")
        log("disk: LUKS header with a pending reencryption")

        g.start()
        if COUNTER:
            unlock(g)
        else:
            g.expect(RESUME_PROMPT, 1800)
            g.type(PASSPHRASE)
            g.expect(FINISHED, 7200)
        g.wait_ssh(3600)
        check_encrypted(g)
        check_grown(g)
        rc, out = sh(g, "btrfs scrub start -B -d / && btrfs device stats /", timeout=3600)
        if rc != 0 or re.search(r"(corruption_errs|read_io_errs|generation_errs)\s+[1-9]", out):
            fail("btrfs scrub found damage")
        log("guest: btrfs scrub clean")
        g.poweroff()
    finally:
        g.kill()
    check_disk_encrypted(g.disk)


def test_kernel_update():
    """A kernel update on the encrypted system boots the new kernel and unlocks.
    Counter: rd.luks.uuid= and crypttab are taken out of the root before the update."""
    g = guest("kernel-update", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        unlock(g)
        g.wait_ssh(3600)
        rc, old = sh(g, "uname -r")
        if COUNTER:
            sh(g, "sed -i 's/ rd.luks.uuid=[^ \"]*//' /etc/kernel/cmdline /etc/default/grub; "
                  "rm /etc/crypttab; cat /etc/kernel/cmdline")
        rc, out = sh(g, "dnf -y upgrade 'kernel*' 2>&1 | tail -25", timeout=7200)
        rc, out = sh(g, "grubby --default-kernel; grep -H options /boot/loader/entries/*.conf")
        default = out.split("\n")[0].strip()
        if old.strip() in default:
            fail("no newer kernel was installed")
        # Power off and start again instead of rebooting: a new QEMU has a new console
        # stream, so the prompt of the old boot cannot be taken for the new one.
        g.poweroff()
        g.start()
        try:
            asked = g.expect([UNLOCK_PROMPT, "Could not boot", "emergency mode"], 3000) == 0
        except pexpect.TIMEOUT:
            asked = False
        if not asked:
            fail("the new kernel does not ask for the passphrase")
        g.drain(2)
        g.type(PASSPHRASE)
        g.wait_ssh(3600)
        rc, new = sh(g, "uname -r")
        if new.strip() == old.strip():
            fail("still running " + old.strip())
        check_encrypted(g)
        log("guest: runs %s after %s" % (new.strip(), old.strip()))
    finally:
        g.kill()


def test_long_encrypt():
    """The encryption runs longer than dracut waits for the root device (here: seconds,
    with rd.retry=15 in the boot entry) and the boot still goes on afterwards.
    Counter: the unit is not ordered before dracut's main loop."""
    g = guest("long-encrypt", base("short-retry-unordered.qcow2" if COUNTER else "short-retry.qcow2"))
    try:
        g.start()
        answer_prompts(g)
        g.expect("Encrypting /dev", 600)
        if g.expect([FINISHED, "Could not boot", "emergency mode"], 7200) != 0:
            fail("dracut gave up while the encryption ran")
        g.wait_ssh(3600)
        check_encrypted(g)
        check_no_timeouts(g)
    finally:
        g.kill()


def wait_still(g, name, seconds=20, limit=3600):
    """Wait until the screen has not changed for a while, which it does at a prompt:
    systemd prints no job status while a password is asked for. Keep the picture."""
    path = os.path.join(WORK, "logs", "%s-%s.png" % (g.name, name))
    last, since = None, time.time()
    deadline = time.time() + limit
    while time.time() < deadline:
        g.drain(5)
        with open(g.screenshot(path), "rb") as f:
            shot = f.read()
        if shot != last:
            last, since = shot, time.time()
        elif time.time() - since >= seconds:
            log("%s: screen still, picture %s" % (g.name, path))
            return
    fail("the screen never came to rest")


def screen_user(g):
    """Answer both prompts of the user step on the screen with KEYS. The cursor blinks
    at these prompts, the screen is never still: wait for the asking process."""
    for name in ("user", "user-repeat"):
        for _ in range(120):
            rc, out = sh(g, "pgrep -c -x systemd-ask-pas")
            if rc == 0:
                break
            g.drain(5)
        g.drain(10)
        g.screenshot(os.path.join(WORK, "logs", "%s-%s.png" % (g.name, name)))
        g.press(KEYS)
        g.drain(10)
    for _ in range(60):
        rc, out = sh(g, "systemctl is-enabled first-boot-user.service")
        if "disabled" in out:
            return
        g.drain(10)
    fail("the user step did not finish")


def test_quiet_prompt():
    """Kernel messages keep coming while the first boot asks, as on the Mac, where the
    drivers of screen and keyboard are still loading: the prompt stays on the screen,
    and the console log level is back afterwards.
    Counter: without loglevel=3 and without the lowered console log level."""
    g = guest("quiet-prompt", base("noise-loud.qcow2" if COUNTER else "noise.qcow2"), display=True)
    try:
        g.start()
        g.expect("first-boot-encrypt: This first boot encrypts", 1800)
        wait_text(g)
        for name in ("new", "repeat"):
            wait_still(g, name, 20, 300)
            g.press(KEYS)
        g.wait_ssh(7200)
        screen_user(g)
        rc, out = sh(g, "cat /proc/sys/kernel/printk; dmesg | grep -c noise")
        if out.split()[0] == "1" or out.split()[-1] == "0":
            fail("the console log level was not restored, or there was no noise: " + out)
        log("guest: prompts stayed on the screen under %s kernel messages, console log level "
            "back at %s" % (out.split()[-1], out.split()[0]))
        g.poweroff()
    finally:
        g.kill()


def test_keymap():
    """With the screen as console and a USB keyboard, as on the Mac, the passphrase of
    the first boot is read with the keymap of settings.env: the keys Z and Y arrive
    swapped. The user step then asks on the screen and reads the same keymap.
    Counter: the boot entry without vconsole.keymap=."""
    g = guest("keymap", base("display-us.qcow2" if COUNTER else "display.qcow2"), display=True)
    try:
        g.start()
        # The boot loader has text in the corner as well: wait for the prompt on the
        # serial line, then for text on the screen.
        g.expect("first-boot-encrypt: This first boot encrypts", 1800)
        wait_text(g)
        for name in ("new", "repeat"):
            wait_still(g, name)
            g.press(KEYS)
        g.wait_ssh(7200)
        check_encrypted(g)
        # The user step asks on the screen as well, and reads the same keymap.
        screen_user(g)
        for _ in range(60):
            rc, out = sh(g, "systemctl is-enabled first-boot-user.service")
            if "disabled" in out:
                break
            g.drain(10)
        # Python in the guest has neither crypt nor spwd: ask libcrypt itself.
        check = ("import ctypes; c = ctypes.CDLL('libcrypt.so.2').crypt; c.restype = ctypes.c_char_p; "
                 "h = [l.split(':')[1] for l in open('/etc/shadow') if l.startswith('%s:')][0].encode(); "
                 "print(c(b'%s', h) == h)" % (USER, KEYS_GERMAN))
        rc, out = sh(g, 'python3 -c "%s"' % check)
        if "True" not in out:
            fail("the user password is not what the keys give on the German keymap: " + out)
        log("guest: user created from the screen, password as on the German keymap")
        # The login prompt on the screen belongs to kmscon, which takes its layout from
        # localed and not from the console keymap.
        for _ in range(60):
            rc, out = sh(g, "systemctl is-active kmsconvt@tty1.service")
            if out.strip() == "active":
                break
            g.drain(10)
        g.drain(30)
        g.press(qcodes(USER))
        g.drain(10)
        g.press(KEYS)
        g.drain(30)
        g.screenshot(os.path.join(WORK, "logs", "%s-login.png" % g.name))
        rc, out = sh(g, "loginctl list-sessions --no-legend --no-pager; localectl status")
        if not re.search(r"\b%s\b.*\bseat0\b" % USER, out):
            fail("the login on the screen with the same keys was refused:\n" + out)
        log("guest: login on the screen with the same keys")
        g.poweroff()
    finally:
        g.kill()
    check_disk_encrypted(g.disk, KEYS_GERMAN)


def login(g, password):
    """Log in on the console; return True when a shell came up."""
    g.child.send("\r")
    g.expect("login: ", 600)
    g.type(USER)
    g.expect("Password: ", 120)
    g.type(password)
    return g.expect([r"%s@\S+\$ " % USER, "Login incorrect"], 300) == 0


def check_no_denials(g):
    """No SELinux denial since the boot, neither in the audit log nor in the journal."""
    rc, out = sh(g, "LC_ALL=C ausearch -m AVC,USER_AVC -ts boot 2>&1")
    if not (rc == 0 or (rc == 1 and out.strip() == "<no matches>")):
        fail("cannot read SELinux audit events: " + out)
    if re.search(r"\bdenied\b", out):
        fail("SELinux denials:\n" + out)
    rc, out = sh(g, "journalctl -b --no-pager")
    if rc != 0:
        fail("cannot read the boot journal: " + out)
    if re.search(r"avc: +denied", out):
        fail("SELinux denials:\n" + out)
    log("guest: no SELinux denial since the boot")


def create_user(g, password=PASSWORD):
    """Answer the prompts of first-boot-user.service."""
    g.expect(USER_PROMPT, 3600)
    if "login: " in console(g):
        fail("a login prompt came before the user existed")
    g.type(PASSWORD)
    g.expect(USER_REPEAT, 300)
    g.type(password)


def check_user(g):
    rc, out = sh(g, "id -nG %s; systemctl is-enabled first-boot-user.service; "
                    "ls /etc/systemd/system/*/initial-setup.service" % USER)
    if "wheel" not in out.split("\n")[0] or "disabled" not in out or "initial-setup.service\n" in out:
        fail("unexpected state after the user creation:\n" + out)
    rc, out = sh(g, "cat /proc/sys/kernel/printk")
    if out.split()[0] != "3":
        fail("the console log level is not 3 after the user prompt: " + out)
    rc, out = sh(g, "id %s; getent group %s" % (USER, USER))
    if not out.startswith("uid=1000(%s) gid=100(users) " % USER) or "10(wheel)" not in out or "\n%s:" % USER in out:
        fail("user and group IDs are not as on the Arch machines:\n" + out)
    check_no_denials(g)


def test_user():
    """The first boot of the encrypted system asks for the password of the user, creates
    the user and only then lets logins through; the unit is gone afterwards.
    Counter: the login with a wrong password."""
    g = guest("user", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        unlock(g)
        create_user(g)
        g.expect(USER_CREATED, 600)
        if not login(g, PASSWORD + "x" if COUNTER else PASSWORD):
            fail("the login was refused")
        log("guest: %s logged in on the console" % USER)
        g.wait_ssh(3600)
        check_user(g)
        check_no_timeouts(g)
    finally:
        g.kill()


def test_user_ids():
    """The user gets the fixed ID 1000 and the primary group users, as settings.env says.
    Counter: both settings emptied in the installed copy before the user step runs."""
    g = guest("user-ids", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        unlock(g)
        if COUNTER:
            g.expect(USER_PROMPT, 3600)
            g.wait_ssh(3600)
            sh(g, "sed -i -e 's/^USER_UID=.*/USER_UID=\"\"/' -e 's/^USER_GROUP=.*/USER_GROUP=\"\"/' "
                  "/usr/local/share/asahi-linux-install/settings.env")
            g.poweroff()
            g.start()
            unlock(g)
        create_user(g)
        g.expect(USER_CREATED, 600)
        g.wait_ssh(3600)
        check_user(g)
        rc, out = sh(g, "id %s" % USER)
        log("guest: " + out.strip())
    finally:
        g.kill()


def test_user_repeat():
    """Starting the unit or script after success preserves the account and its home.
    Counter: remove the success marker, so an unmarked existing account is refused."""
    g = guest("user-repeat", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        unlock(g)
        create_user(g)
        g.expect(USER_CREATED, 600)
        g.wait_ssh(3600)
        check_user(g)
        rc, out = sh(g, "echo keep > /home/%s/keep" % USER)
        if rc != 0:
            fail("cannot prepare the home file: " + out)
        if COUNTER:
            rc, out = sh(g, "rm /var/lib/asahi-linux-install/user-created")
            if rc != 0:
                fail("cannot prepare the counter: " + out)
        for command in ("systemctl start --no-block first-boot-user.service", "/usr/local/sbin/first-boot-user"):
            rc, out = sh(g, command)
            if rc != 0:
                fail("repeated user setup failed: " + out)
            g.drain(20)
            if command.startswith("systemctl"):
                rc, out = sh(g, "test \"$(systemctl show first-boot-user.service -p ConditionResult --value)\" = no")
                if rc != 0:
                    fail("completed user unit did not skip its terminal setup: " + out)
            if not g.child.isalive():
                fail("repeated user setup powered off the guest")
            rc, out = sh(g, "id %s && test \"$(cat /home/%s/keep)\" = keep && "
                            "systemctl is-active multi-user.target && "
                            "test \"$(systemctl show first-boot-user.service -p Result --value)\" = success"
                            % (USER, USER))
            if rc != 0:
                fail("repeated user setup changed the account, home or running guest: " + out)
        log("guest: unit and script preserve the completed account and home")
    finally:
        g.kill()


def test_user_leftover():
    """The guest goes down between the creation of the user and its password (placed
    by hand here, while the prompt waits). The next boot removes that user and creates
    it again. No counter-test."""
    g = guest("user-leftover", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        unlock(g)
        g.expect(USER_PROMPT, 3600)
        g.wait_ssh(3600)
        rc, out = sh(g, "install -d -m 0700 /var/lib/asahi-linux-install && "
                        "printf '%s\\n' > /var/lib/asahi-linux-install/user-pending && "
                        "useradd --create-home %s && touch /home/%s/leftover && "
                        "id %s && test -f /home/%s/leftover" % (USER, USER, USER, USER, USER))
        if rc != 0:
            fail("cannot prepare the interrupted user creation: " + out)
        g.poweroff()
        g.start()
        unlock(g)
        create_user(g)
        g.expect(USER_CREATED, 600)
        g.wait_ssh(3600)
        rc, out = sh(g, "passwd -S %s; ls /home/%s/leftover" % (USER, USER))
        if " P " not in out or "No such file" not in out:
            fail("the leftover user was not replaced:\n" + out)
        log("guest: leftover user replaced by a new one with a password")
    finally:
        g.kill()


def test_user_mismatch():
    """Two different passwords: message, power off, no user; the next boot asks again.
    Counter: two equal passwords."""
    g = guest("user-mismatch", base("encrypted.qcow2"), base("encrypted.vars"))
    try:
        g.start()
        unlock(g)
        create_user(g, PASSWORD if COUNTER else PASSWORD + "x")
        if g.expect(["do not match", USER_CREATED], 600) != 0:
            fail("the user was created")
        g.wait_exit(900)
        g.start()
        unlock(g)
        g.expect(USER_PROMPT, 3600)
        g.wait_ssh(3600)
        rc, out = sh(g, "id %s" % USER)
        if rc == 0:
            fail("the user exists")
        log("guest powered off, the next boot asks again, no user")
    finally:
        g.kill()


# The chain: from the first boot of the package to the configured desktop.

def corner(g):
    """Whether the upper left corner of the screen shows anything."""
    width, height, pixels = screen_pixels(g)
    return bool(b"".join(pixels[y * width * 3:(y * width + width // 4) * 3]
                         for y in range(height // 8)).strip(b"\0"))


def wait_text(g):
    """Wait for the boot messages on the screen. The firmware's own screens leave the
    upper left corner empty."""
    for _ in range(180):
        g.drain(10)
        if corner(g):
            return
    fail("no boot messages on the screen")


def colours(g):
    """Number of different colours in a sample of the screen. Text screens, also the
    firmware's "Display output is not active", have a handful."""
    width, height, pixels = screen_pixels(g)
    return len(set(pixels[i:i + 3] for i in range(0, len(pixels), 3 * 7)))


def qcodes(text):
    """QEMU key names that type text on the German keymap."""
    swap = {"y": "z", "z": "y", " ": "spc"}
    return [swap.get(ch, ch) for ch in text]


def screen_pixels(g):
    """The screen as (width, height, RGB bytes)."""
    path = os.path.join(RUN, g.name + ".ppm")
    g.qmp("screendump", filename=path)
    with open(path, "rb") as f:
        data = f.read()
    os.remove(path)
    header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+\d+\s", data)
    return int(header.group(1)), int(header.group(2)), data[header.end():]


def test_chain():
    """First boot of the package on a disk with room for the desktop: encrypt, create the
    user, log in. Leaves chain-user.qcow2. No counter-test: the steps have their own."""
    g = guest("chain", base("patched-big.qcow2"))
    try:
        first_boot(g)
        create_user(g)
        g.expect(USER_CREATED, 600)
        if not login(g, PASSWORD):
            fail("the login was refused")
        g.wait_ssh(3600)
        check_encrypted(g)
        check_grown(g)
        check_user(g)
        check_no_timeouts(g)
        g.poweroff()
    finally:
        g.kill()
    check_disk_encrypted(g.disk)
    freeze(g, "chain-user")


def test_configure():
    """configure-system runs to its end on the encrypted system with the user; packages,
    services and the settings of the user are there afterwards. Leaves configured.qcow2.
    Counter: a package name that does not exist in the list; the command has to stop
    before installing packages. --counter-packages uses configured.qcow2 to check
    a resolvable but excluded package without another full desktop installation."""
    answers = "%s\\n%s\\nTest Name\\ntest@example.org\\n" % (PASSWORD, PASSWORD)
    package_counter = "--counter-packages" in sys.argv[2:]
    source = "configured" if package_counter else "chain-user"
    g = guest("configure-packages" if package_counter else "configure",
              base(source + ".qcow2"), base(source + ".vars"), display=package_counter)
    try:
        g.start()
        if package_counter:
            unlock_configured(g)
        else:
            unlock(g)
        g.wait_ssh(3600)
        if package_counter:
            # Let dnf skip the excluded explicit request, so the post-install
            # check is reached instead of stopping at a resolver error.
            rc, out = sh(g, "! rpm -q kpat && dnf -q repoquery --qf '%{name}' kpat | grep -x kpat && "
                            "echo kpat >> /usr/local/share/asahi-linux-install/configure/packages.txt && "
                            "sed -i 's/dnf -y install --exclude=/dnf -y install --skip-unavailable --exclude=/' "
                            "/usr/local/sbin/configure-system")
            if rc != 0:
                fail("cannot prepare the excluded package counter: " + out)
        elif COUNTER:
            rc, out = sh(g, "echo no-such-package-xyz >> /usr/local/share/asahi-linux-install/configure/packages.txt")
            if rc != 0:
                fail("cannot prepare the missing package counter: " + out)
        # As an entry looks that was written from the doubled file of the image.
        rc, out = sh(g, "sed -i 's/rootflags=subvol=root/& &/' /boot/loader/entries/*.conf && "
                        "grep -l 'rootflags=subvol=root rootflags=subvol=root' /boot/loader/entries/*.conf")
        if rc != 0 or not out.strip():
            fail("cannot prepare doubled rootflags: " + out)
        affected_entries = out.splitlines()
        rc, before = sh(g, "rpm -qa | wc -l; hostname")
        rc, out = sh(g, "rm -f /root/configure.status")
        if rc != 0:
            fail("cannot remove the previous configure status: " + out)
        sh(g, "nohup sh -c 'printf \"%s\" | configure-system > /root/configure.log 2>&1; "
              "echo $? > /root/configure.status' > /dev/null 2>&1 &" % answers)
        deadline = time.time() + 24 * 3600
        status = ""
        while time.time() < deadline and not status:
            g.drain(120)
            try:
                rc, out = sh(g, "cat /root/configure.status")
            except subprocess.TimeoutExpired:
                continue
            status = out.strip() if rc == 0 else ""
        rc, out = sh(g, "tail -n 15 /root/configure.log")
        log("configure-system ended with status %r:\n%s" % (status, out))
        rc, after = sh(g, "rpm -qa | wc -l; hostname")
        if not status.isdecimal():
            fail("configure-system did not report an exit status")
        if status != "0":
            if COUNTER:
                expected = ("package kpat is not installed" if package_counter
                            else "not in the repositories: no-such-package-xyz")
                rc, out = sh(g, "grep -F '%s' /root/configure.log" % expected)
                if rc != 0:
                    fail("counter stopped without the expected package check: " + out)
            if not package_counter and after != before:
                fail("configure-system stopped with status %r after changing the system" % status)
            if COUNTER:
                log("guest: expected package rejection confirmed")
                return
            fail("configure-system stopped with status %r" % status)
        if COUNTER:
            fail("configure-system accepted the counter package")
        checks = {
            "packages": "rpm -q plasma-workspace plasma-login-manager firefox zsh asahi-nvram openh264 "
                        "mozilla-openh264 fedora-asahi-remix-release-identity-kde-desktop "
                        "ttf-meslo-nerd-font-powerlevel10k ttf-ms-win11-auto",
            "font repositories": "for p in ttf-meslo-nerd-font-powerlevel10k ttf-ms-win11-auto; do "
                                 "files=(/etc/yum.repos.d/*mschabhuettl:$p.repo); "
                                 "test -f \"${files[0]}\" || exit 1; done",
            "Meslo font": "fc-list : family | grep -Fxc 'MesloLGS NF'",
            "Microsoft fonts": "for f in Calibri 'Segoe UI'; do "
                               "fc-list : family | tr ',' '\\n' | grep -Fx \"$f\" > /dev/null || exit 1; done",
            "graphical target": "systemctl get-default | grep -x graphical.target",
            "login manager enabled": "systemctl is-enabled plasmalogin.service",
            "shell": "getent passwd %s | grep -q ':/usr/bin/zsh$'" % USER,
            "groups": "id -nG %s | grep -w dialout" % USER,
            "host name": ". /usr/local/share/asahi-linux-install/settings.env; test \"$(hostname)\" = \"$HOSTNAME\"",
            "time zone": "test \"$(timedatectl show -p Timezone --value)\" = Europe/Vienna",
            "XDG environment": "for pair in CONFIG:.config CACHE:.cache DATA:.local/share STATE:.local/state; do "
                               "grep -Ex \"XDG_${pair%%:*}_HOME[[:space:]]+DEFAULT=@\\{HOME\\}/${pair#*:}\" "
                               "/etc/security/pam_env.conf || exit 1; done",
            "ipv6 parameter": "grep -qw ipv6.disable=1 /etc/kernel/cmdline && "
                              "grubby --info=ALL | grep -c ipv6.disable=1",
            "chrony option": "grep -x 'OPTIONS=\"-4 -F 2\"' /etc/sysconfig/chronyd",
            "no games, no guest tools": "test -z \"$(rpm -qa kpat kmines kmahjongg gamemode gamescope mangohud "
                                        "open-vm-tools qemu-guest-agent spice-vdagent 'hyperv*')\"",
            "graphical boot screen": "plymouth-set-default-theme | grep -x asahi-passphrase && "
                                     "grep -qw rhgb /etc/kernel/cmdline && "
                                     "for i in $(ls /boot/initramfs-*.img | grep -v rescue); do "
                                     "lsinitrd $i | grep -c asahi-passphrase.plymouth > /dev/null || exit 1; done",
            "no parts of Minimal that Arch lacks": "test -z \"$(rpm -qa fprintd tpm2-tools sssd-kcm "
                                                   "device-mapper-multipath b43-openfwwf kde-connect kmail)\"",
            "enabled services": "for unit in sshd.service NetworkManager.service fstrim.timer "
                                "avahi-daemon.service cups.service bluetooth.service firewalld.service "
                                "chronyd.service; do systemctl -q is-enabled $unit || exit 1; done",
            "services as on Arch": "for unit in ModemManager.service mdmonitor.service smartd.service "
                                   "lm_sensors.service pcscd.socket; do "
                                   "if systemctl -q is-enabled $unit; then exit 1; fi; done",
            "root password": "passwd -S root | grep -q '^root P'",
            "git identity": "grep -q 'email = test@example.org' /home/%s/.config/git/config" % USER,
            "every listed package": "rpm -q $(grep -v -e '^#' -e '^$' -e '^-' -e '^@' "
                                    "/usr/local/share/asahi-linux-install/configure/packages.txt) | "
                                    "(! grep 'not installed')",
            "firewall": "test \"$(firewall-offline-cmd --zone=public --list-services)\" = 'dhcpv6-client ssh'",
            "noatime": "test $(grep -c noatime /etc/fstab) = 4",
            "kernel parameters in all places": "for a in ipv6.disable=1 vt.global_cursor_default=0 rhgb quiet "
                                               "loglevel=3; do grep -qw $a /etc/kernel/cmdline && "
                                               "grep -qw $a /etc/default/grub || exit 1; done",
            "no systemd-resolved": "! systemctl -q is-enabled systemd-resolved.service && "
                                   "test -f /etc/resolv.conf -a ! -L /etc/resolv.conf && "
                                   "getent hosts mirrors.fedoraproject.org",
            "subvolume named once": "test $(grep -o rootflags=subvol=root /etc/kernel/cmdline | wc -l) = 1 && "
                                    "! grubby --info=ALL | grep -c 'rootflags=subvol=root.*rootflags=subvol=root'",
            "persistent LUKS flags": "flags=$(cryptsetup luksDump /dev/disk/by-uuid/%s | "
                                     "sed -n '/^Flags:/p'); "
                                     "for f in allow-discards no-read-workqueue no-write-workqueue; do "
                                     "echo \"$flags\" | grep -w $f || exit 1; done" % UUID,
            "header backup": "cryptsetup luksDump /root/luks-backups/luks-*.img | grep -q 'Version:.*2' && "
                             "test \"$(stat -c %%a /root/luks-backups/luks-*.img)\" = 400 && "
                             "test \"$(cryptsetup luksUUID /root/luks-backups/luks-*.img)\" = "
                             "\"$(cryptsetup luksUUID /dev/disk/by-uuid/%s)\"" % UUID,
            "hosts line": ". /usr/local/share/asahi-linux-install/settings.env; "
                          "grep -Fx \"$(printf '127.0.1.1\\t%s' \"$HOSTNAME\")\" /etc/hosts",
            "ssh-agent socket": "test -L /home/%s/.config/systemd/user/sockets.target.wants/ssh-agent.socket" % USER,
            "no first run wizard": "test -e /etc/plasma-setup-done && "
                                   "test ! -e /etc/plasmalogin.conf.d/99-plasma-setup.conf",
            "zsh plugins": "grep -q zsh-syntax-highlighting /home/%s/.zshrc" % USER,
            "zsh theme": "test -f /home/%s/.oh-my-zsh/custom/themes/powerlevel10k/powerlevel10k.zsh-theme" % USER,
            "settings files": "test -f /home/%s/.config/kxkbrc -a -f /home/%s/.config/git/config" % (USER, USER),
            "home owner": "test -z \"$(find /home/%s ! -user %s | head -n 1)\"" % (USER, USER),
            "keyboard": "localectl status | grep -q 'X11 Layout: at' && "
                        "localectl status | grep -q 'X11 Model: applealu_iso' && "
                        "grep -q Model=applealu_iso /home/%s/.config/kxkbrc && " % USER +
                        "localectl status | grep -q 'VC Keymap: de-latin1-nodeadkeys'",
            "no NVRAM write in a guest": "grep -q 'no NVRAM device' /root/configure.log",
        }
        for what, command in checks.items():
            rc, out = sh(g, command)
            if rc != 0:
                fail("after configure-system, %s: %s" % (what, out.strip()))
        for entry in affected_entries:
            rc, out = sh(g, "cat " + shlex.quote(entry))
            if rc != 0 or out.split().count("rootflags=subvol=root") != 1:
                fail("root subvolume not retained exactly once in " + entry + ": " + out)
        log("guest: %s" % ", ".join(checks))
        # A run that stopped in the switch away from resolved: the next one stops and
        # names the command that finishes the switch. With its sockets: they start
        # resolved again in the boot that disabled it, and then the rerun just switches.
        rc, out = sh(g, "printf truncated > /root/luks-backups/luks-%s.img.tmp && "
                        "systemctl stop systemd-resolved-varlink.socket systemd-resolved-monitor.socket "
                        "systemd-resolved.service && rm /etc/resolv.conf && "
                        "! configure-system < /dev/null > /root/configure.log 2>&1 && "
                        "grep -F 'Finish it with: sudo rm -f /etc/resolv.conf && "
                        "sudo nmcli general reload dns-full' /root/configure.log && "
                        "rm -f /etc/resolv.conf && nmcli general reload dns-full && "
                        "test -s /etc/resolv.conf" % UUID, timeout=600)
        if rc != 0:
            fail("no stop with the finishing command after an interrupted resolver switch: " + out)
        # A second run has to go through as well.
        # As under sudo after the first run: the XDG variables of root in the environment,
        # and a file of the user that the run has to write again.
        rc, out = sh(g, "rm /home/%s/.config/user-dirs.dirs; export XDG_CONFIG_HOME=/root/.config "
                        "XDG_CACHE_HOME=/root/.cache XDG_DATA_HOME=/root/.local/share "
                        "XDG_STATE_HOME=/root/.local/state; "
                        "configure-system < /dev/null > /root/configure.log 2>&1; "
                        "rc=$?; tail -n 6 /root/configure.log; "
                        "test -s /home/%s/.config/user-dirs.dirs || rc=9; "
                        "test ! -e /root/.oh-my-zsh -a ! -e /root/.config/user-dirs.dirs || rc=8; exit $rc"
                        % (USER, USER), timeout=6 * 3600)
        if rc != 0:
            fail("the second run of configure-system stopped:\n" + out)
        for what in ("header backup", "no systemd-resolved", "font repositories", "packages", "Meslo font",
                     "Microsoft fonts", "persistent LUKS flags", "XDG environment", "time zone",
                     "enabled services", "services as on Arch", "subvolume named once"):
            rc, out = sh(g, checks[what])
            if rc != 0:
                fail("after the second run, %s: %s" % (what, out.strip()))
        rc, out = sh(g, "test ! -e /root/luks-backups/luks-%s.img.tmp" % UUID)
        if rc != 0:
            fail("the second run left the stale header backup: " + out)
        log("guest: second run of configure-system went through")
        check_no_denials(g)
        g.poweroff()
    finally:
        g.kill()
    freeze(g, "configured")


def test_desktop():
    """The configured system boots the kernel that configure-system installed, unlocks
    and reaches the graphical login.
    Counter: the same assertions on the system before configure-system."""
    name = "chain-user" if COUNTER else "configured"
    g = guest("desktop", base(name + ".qcow2"), base(name + ".vars"), display=True)
    try:
        g.start()
        unlock_configured(g)
        g.wait_ssh(3600)
        check_encrypted(g)
        rc, out = sh(g, "systemctl is-active display-manager.service; systemctl is-system-running; "
                        "uname -r; rpm -q --last kernel-16k-core | head -n 1; systemctl --failed --no-legend")
        log("guest:\n" + out)
        if out.split("\n")[0].strip() != "active":
            fail("the display manager is not active")
        running, newest = out.split("\n")[2].strip(), out.split("\n")[3]
        if running.replace("+16k", "") not in newest.replace("+16k", ""):
            fail("running kernel %s is not the newest installed one: %s" % (running, newest))
        failed = "\n".join(out.split("\n")[4:]).strip()
        if failed:
            fail("failed units:\n" + failed)
        check_no_timeouts(g)
        check_no_denials(g)
        # The login screen itself: a greeter session on the seat, no first run wizard
        # logged in instead, and a picture on the screen.
        for _ in range(60):
            rc, out = sh(g, "loginctl list-sessions --no-legend --no-pager")
            if "greeter" in out or "plasma-setup" in out:
                break
            g.drain(10)
        if "greeter" not in out or "plasma-setup" in out:
            fail("no greeter session on the screen:\n" + out)
        for _ in range(60):
            g.drain(10)
            if colours(g) > 16:
                break
        else:
            fail("the screen stays empty")
        g.drain(30)
        g.screenshot(os.path.join(WORK, "logs", "desktop-greeter.png"))
        g.qmp("send-key", keys=[{"type": "qcode", "data": "shift"}])
        g.drain(60)
        g.screenshot(os.path.join(WORK, "logs", "desktop-login.png"))
        log("guest: greeter session, login screen shown")
    finally:
        g.kill()


def test_boot_screen():
    """configure-system has switched to the graphical boot screen: the next boot shows a
    picture and takes the passphrase there; boot-screen text brings the text prompt back
    and boot-screen graphical the picture again.
    Counter: boot-screen text first."""
    g = guest("boot-screen", base("configured.qcow2"), base("configured.vars"), display=True)
    try:
        g.start()
        unlock_configured(g)
        g.wait_ssh(3600)
        # The login screen, drawn without a graphics card, takes most of the guest's
        # processor time and makes the dracut runs take hours.
        sh(g, "systemctl stop display-manager.service")
        if COUNTER:
            sh(g, "boot-screen text", timeout=6 * 3600)
        # Plymouth shows no graphics while a serial line is a console; the Mac has none.
        sh(g, "grubby --update-kernel=ALL --args=plymouth.ignore-serial-consoles")
        g.poweroff()

        # With "quiet" the kernel does not announce the screen on the serial line.
        g.start()
        for _ in range(180):
            g.drain(10)
            if colours(g) > 16:
                break
        else:
            fail("no picture on the screen")
        wait_still(g, "passphrase", 30)
        if corner(g):
            fail("no graphical screen: text in the upper left corner")
        log("screen: picture in the middle, upper left corner empty")
        g.press(qcodes(PASSPHRASE))
        g.wait_ssh(3600)
        check_encrypted(g)
        rc, out = sh(g, "boot-screen text 2>&1 | tail -n 2; exit ${PIPESTATUS[0]}", timeout=6 * 3600)
        log("guest: " + out.strip())
        if rc != 0:
            fail("boot-screen text stopped")
        g.poweroff()

        # Still without the serial line for Plymouth: the screen has to show text now.
        g.start()
        wait_text(g)
        wait_still(g, "text", 30)
        if not corner(g):
            fail("no text on the screen after boot-screen text")
        g.press(qcodes(PASSPHRASE))
        g.wait_ssh(3600)
        rc, out = sh(g, "cat /proc/cmdline")
        if "rhgb" in out or "quiet" in out:
            fail("rhgb quiet still on the command line: " + out)
        log("text prompt back on the screen, system unlocked with it")
        sh(g, "systemctl stop display-manager.service")
        rc, out = sh(g, "boot-screen graphical 2>&1 | tail -n 3; exit ${PIPESTATUS[0]}", timeout=6 * 3600)
        if rc != 0:
            fail("boot-screen graphical stopped:\n" + out)
        g.poweroff()
        g.start()
        for _ in range(180):
            g.drain(10)
            if colours(g) > 16:
                break
        else:
            fail("no picture on the screen after boot-screen graphical")
        wait_still(g, "graphical-again", 30)
        g.press(qcodes(PASSPHRASE))
        g.wait_ssh(3600)
        log("graphical screen back, system unlocked with it")
    finally:
        g.kill()


TESTS = {name[5:].replace("_", "-"): func for name, func in sorted(globals().items())
         if name.startswith("test_")}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in TESTS:
        sys.exit("usage: run.py {%s} [--counter]" % ",".join(TESTS))
    if "--counter-packages" in sys.argv[2:] and sys.argv[1] != "configure":
        sys.exit("--counter-packages is only supported by configure")
    COUNTER = "--counter" in sys.argv[2:] or "--counter-packages" in sys.argv[2:]
    if COUNTER and sys.argv[1] in ("second-boot", "user-leftover", "script-failure", "chain"):
        sys.exit("%s has no counter-test; --counter is not supported" % sys.argv[1])
    log("%s%s: start" % (sys.argv[1], " (counter)" if COUNTER else ""))
    TESTS[sys.argv[1]]()
    log("PASS")
