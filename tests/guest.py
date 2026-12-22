"""QEMU guest helper for the boot tests.

Everything host specific comes from the environment:

  ASAHI_WORK       work directory (disks, logs, SSH key); required
  ASAHI_FIRMWARE   AAVMF code image
  ASAHI_SSH_PORT   first host port used for SSH forwarding
  ASAHI_CPUS       vCPUs per guest
  ASAHI_MEM        guest memory in MiB
  ASAHI_TB_SIZE    TCG translation cache in MiB
  ASAHI_ACCEL      "icount" (default) or "mttcg"

With "icount" the guest clock advances with the instructions the guest has
executed (one nanosecond each) instead of with the clock of the host. Under
multi-threaded TCG on a busy host the guest clock runs ahead of the guest's
work and systemd's 90 s device timeouts expire during udev coldplug.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time

import pexpect

WORK = os.environ["ASAHI_WORK"]
FIRMWARE = os.environ.get("ASAHI_FIRMWARE", "/usr/share/AAVMF/AAVMF_CODE.no-secboot.fd")
SSH_PORT = int(os.environ.get("ASAHI_SSH_PORT", "2230"))
CPUS = os.environ.get("ASAHI_CPUS", "2")
MEM = os.environ.get("ASAHI_MEM", "2048")
TB_SIZE = os.environ.get("ASAHI_TB_SIZE", "256")
ACCEL = os.environ.get("ASAHI_ACCEL", "icount")

SSH_KEY = os.path.join(WORK, "ssh", "id_ed25519")


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def ssh_public_key():
    if not os.path.exists(SSH_KEY):
        os.makedirs(os.path.dirname(SSH_KEY), exist_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", SSH_KEY],
                       check=True)
    with open(SSH_KEY + ".pub") as f:
        return f.read().strip()


def overlay(base, path):
    """Create a qcow2 overlay on top of base."""
    if os.path.exists(path):
        os.remove(path)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2",
                    "-b", os.path.abspath(base), path], check=True)
    return path


class Guest:
    """One aarch64 guest with a serial console on stdio and SSH on a forwarded port.
    With display=True it also has a screen and a USB keyboard, driven over QMP."""

    def __init__(self, name, disk, vars_file, slot=0, display=False):
        self.second_disk = None
        self.name = name
        self.disk = disk
        self.vars_file = vars_file
        self.port = SSH_PORT + slot
        self.logfile = os.path.join(WORK, "logs", name + ".console.log")
        self.child = None
        self.qmp_path = os.path.join(WORK, "run", name + ".qmp") if display else None

    def start(self):
        os.makedirs(os.path.dirname(self.logfile), exist_ok=True)
        # The public key reaches the guest as a systemd credential; systemd-tmpfiles
        # writes it to /root/.ssh/authorized_keys. The image itself stays as it is.
        cred = "io.systemd.credential:ssh.authorized_keys.root=" + ssh_public_key()
        args = [
            "-n", "10", "qemu-system-aarch64",
            "-machine", "virt", "-cpu", "neoverse-n1",
            *(["-accel", "tcg,thread=single,tb-size=" + TB_SIZE, "-icount", "shift=0"]
              if ACCEL == "icount" else ["-accel", "tcg,thread=multi,tb-size=" + TB_SIZE]),
            "-smp", CPUS, "-m", MEM,
            "-display", "none", "-serial", "stdio", "-monitor", "none",
            "-drive", "if=pflash,format=raw,readonly=on,file=" + FIRMWARE,
            "-drive", "if=pflash,format=raw,file=" + self.vars_file,
            "-drive", "if=none,id=disk,format=qcow2,file=" + self.disk,
            "-device", "virtio-blk-pci,drive=disk,logical_block_size=4096,physical_block_size=4096",
            *(["-drive", "if=none,id=second,format=raw,file=" + self.second_disk,
               "-device", "virtio-blk-pci,drive=second"] if self.second_disk else []),
            "-netdev", "user,id=net,hostfwd=tcp:127.0.0.1:%d-:22" % self.port,
            "-device", "virtio-net-pci,netdev=net",
            "-device", "virtio-rng-pci",
            "-smbios", "type=11,value=" + cred.replace(",", ",,"),
        ]
        if self.qmp_path:
            args += ["-device", "virtio-gpu-pci", "-device", "qemu-xhci", "-device", "usb-kbd",
                     "-qmp", "unix:%s,server=on,wait=off" % self.qmp_path]
        self.child = pexpect.spawn("nice", args, timeout=600, encoding="utf-8",
                                   codec_errors="replace")
        self.child.logfile_read = open(self.logfile, "a")
        self.child.delaybeforesend = 0.2
        log("%s: started, console log %s" % (self.name, self.logfile))

    def expect(self, patterns, timeout):
        """Wait for one of the regular expressions on the console; return its index."""
        if isinstance(patterns, str):
            patterns = [patterns]
        return self.child.expect(patterns, timeout=timeout)

    def type(self, text, delay=0.0):
        """Type text and press return, optionally with a pause after every key."""
        for ch in text:
            self.child.send(ch)
            if delay:
                time.sleep(delay)
        self.child.send("\r")

    def qmp(self, command, **arguments):
        """Run one QMP command."""
        with socket.socket(socket.AF_UNIX) as sock:
            sock.connect(self.qmp_path)
            stream = sock.makefile("rw")
            stream.readline()
            for request in ({"execute": "qmp_capabilities"},
                            {"execute": command, "arguments": arguments}):
                stream.write(json.dumps(request) + "\n")
                stream.flush()
                while True:
                    answer = json.loads(stream.readline())
                    if "error" in answer:
                        raise RuntimeError("%s: %s" % (command, answer["error"]["desc"]))
                    if "return" in answer:
                        break

    def press(self, keys, delay=0.3):
        """Press keys on the USB keyboard, given as QEMU key names (positions of a US
        keyboard), then return."""
        for key in list(keys) + ["ret"]:
            self.qmp("send-key", keys=[{"type": "qcode", "data": key}])
            time.sleep(delay)

    def screenshot(self, path):
        self.qmp("screendump", filename=path, format="png")
        return path

    def ssh(self, command, timeout=120):
        """Run a command as root in the guest; return (exit status, output)."""
        proc = subprocess.run(
            ["ssh", "-i", SSH_KEY, "-p", str(self.port),
             "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
             "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes",
             "root@127.0.0.1", command],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        return proc.returncode, proc.stdout

    def wait_ssh(self, timeout):
        """Wait until a root shell answers, keeping the console log flowing meanwhile."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.drain(10)
            if not self.child.isalive():
                raise RuntimeError(self.name + ": guest exited while waiting for SSH")
            try:
                rc, out = self.ssh("echo ssh-ok", timeout=60)
            except subprocess.TimeoutExpired:
                continue
            if rc == 0 and "ssh-ok" in out:
                return
        raise TimeoutError(self.name + ": no SSH within %d s" % timeout)

    def drain(self, seconds):
        """Read console output for a while without expecting anything."""
        try:
            self.child.expect(pexpect.EOF, timeout=seconds)
        except pexpect.TIMEOUT:
            pass

    def wait_exit(self, timeout):
        """Wait until QEMU exits by itself (guest power off)."""
        self.child.expect(pexpect.EOF, timeout=timeout)
        self.child.close()

    def kill(self):
        """Stop QEMU at once, without any shutdown in the guest."""
        if self.child is not None and self.child.isalive():
            self.child.kill(9)
            self.child.wait()
        if self.child is not None:
            self.child.close()

    def poweroff(self):
        """Clean shutdown from inside the guest."""
        try:
            self.ssh("systemctl poweroff", timeout=60)
        except subprocess.TimeoutExpired:
            pass
        try:
            self.wait_exit(600)
        finally:
            self.kill()


def fresh_vars(path):
    """Copy the pristine UEFI variable store."""
    src = os.environ.get("ASAHI_VARS", "/usr/share/AAVMF/AAVMF_VARS.fd")
    shutil.copyfile(src, path)
    return path


def fail(msg):
    log("FAIL: " + msg)
    sys.exit(1)
