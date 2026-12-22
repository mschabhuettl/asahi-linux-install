# Phase 2: the whole chain in the guest

Same guest as in [phase 1](phase-1.md): QEMU `virt`, `neoverse-n1`, TCG,
AAVMF, virtio disk with 4096-byte sectors, the official
`fedora-45-minimal-202611011600.zip`. New here: a second kind of guest with a
screen (`virtio-gpu`) and a USB keyboard, driven through QMP, because the Mac
has no serial console and several things only show on a screen.

The chain under test:

1. `repack/build-package.sh` builds the OS package, `installer_data.json` and
   the bootstrap.
2. The first boot encrypts in the initrd.
3. `first-boot-user.service` asks for the password and creates the user.
4. `sudo configure-system` installs the packages and applies the settings.
5. The next boot unlocks with the new kernel and ends at the graphical login.
6. `sudo boot-screen graphical` and back to `text`.

## Results

Historical results as of 2026-12-21. The guest tests use `tests/run.py` in QEMU
on emulated aarch64. The first table records the first-boot code at that time,
not validation of all current scripts. Where a counter-test exists, it failed
as intended. Later COPR font, pin, marker and check changes have only the
emulated guest and offline results explicitly recorded here. Current guest
reruns and hardware validation are pending.

| Test | Result | Counter result |
| --- | --- | --- |
| `encrypt` | PASS | FAIL as intended |
| `user-ids` | PASS | FAIL: user and group IDs are not as on the Arch machines |
| `user` | PASS | FAIL: the login was refused |
| `user-mismatch` | PASS | FAIL: the user was created |
| `user-leftover` | PASS | none |
| `wrong-passphrase` | PASS | FAIL: no second prompt: the passphrase was accepted |
| `kernel-update` | PASS | FAIL as intended |
| `quiet-prompt` | PASS | FAIL as intended |

Earlier the same day, on the image before the last first-boot changes,
`stock`, `mismatch`, `power-loss`, `script-failure`, `slow-typing` and
`long-encrypt` passed, with counter-tests failing as intended where present.

`second-boot` failed once because the test read the console log level while
the user prompt held it at 1. The test was corrected. Its rerun and the
other runs below on the current state are pending.

| Test | Result | Counter result |
| --- | --- | --- |
| `second-boot` | pending | none |
| `keymap` | pending | pending |
| `mismatch` | pending | pending |
| `power-loss` | pending | pending |
| `script-failure` | pending | none |
| `slow-typing` | pending | pending |
| `long-encrypt` | pending | pending |
| `chain` | pending | none; the steps have their own |
| `configure` | pending | pending |
| `desktop` | pending | pending |
| `boot-screen` | pending | pending |

`tests/installer.py` passed with the flat release layout and checksum check;
the counter-test with a wrong checksum was refused. `tests/nvram.sh` passed.
`repack/ci-build.sh` ran locally from download to release files, and
`actionlint` was clean. The GitHub workflow has since successfully published
the first release, installed with the one-line command on the MacBook Air M2.
First-boot encryption, user creation and a full `sudo configure-system` through
the Plasma login ran there with earlier scripts. These results predate the
later COPR font, pin, marker and check changes.

Offline results on 2026-12-22: `tests/configure.py`, `tests/repack.py`,
`tests/setup-zsh.sh`, `tests/nvram.sh` and `tests/installer.py --offline` passed.
The bootstrap checks passed under sh, dash and Bash POSIX mode, including
Bash 3.2.57 on Linux; checksum refusals removed the temporary directory and
successful exec hand-over retained it. ShellCheck, Python compilation and
actionlint passed. Nine isolated mutations failed as intended: filesystem UUID
count, header parse check, header UUID check, header sync, both framework branches,
both marker syncs and bootstrap cleanup. No current guest or macOS run is recorded.

## Findings

- **dracut gives up during a long encryption.** dracut's main loop counts
  while the root device is missing and stops the boot ("Could not boot")
  after `2 * rd.retry` rounds, 180 by default. It does not count while a
  password is asked, but it does while `cryptsetup reencrypt` runs. The
  encryption of a large partition would have been cut off after about 200
  seconds on the guest clock. The unit is now ordered
  `Before=dracut-initqueue.service`, so the loop starts after the encryption.
  The phase 1 tests did not catch this: their disk was encrypted in less
  time. `long-encrypt` shortens the limit instead of lengthening the run.
- **The console on the screen took over during the user step.** The image
  runs kmscon on tty1, and `kmsconvt@tty1.service` is not ordered after
  `getty-pre.target`. With a screen as console it started while the password
  prompt waited, showed a login prompt (with no user to log in as) and its
  hangup killed the user step. On a serial console this does not happen, so
  the first `user` test passed. The unit is now ordered before
  `kmsconvt@tty1.service` and `getty@tty1.service`, and `keymap` checks the
  user prompt on the screen.
- **The desktop has its own first run wizard.** The KDE packages of Fedora 45
  bring `plasma-setup`, which logs itself in before the login screen
  ("Welcome to Plasma Desktop, Begin Setup") to create a user. Its unit runs
  only while `/etc/plasma-setup-done` does not exist; `configure-system`
  creates that file. The first version of `desktop` passed with the wizard on
  the screen; it now demands a greeter session and no `plasma-setup` session.
- **A serial console hides Plymouth's graphics.** Plymouth draws nothing
  while a serial line is among the consoles. The `boot-screen` test adds
  `plymouth.ignore-serial-consoles` in the guest to see what the Mac, which
  has no serial console, shows. The image itself does not carry that
  parameter.
- **`dracut --regenerate-all` replaces the first boot initramfs.** After
  `boot-screen` (or any dracut run for the shipped kernel) the initramfs of
  the first kernel no longer holds the first boot script. That is fine: the
  disk is encrypted by then and the new initramfs unlocks through crypttab.
- **The package build is not bit-identical.** Each default build chooses a random
  LUKS UUID, changing boot entries, crypttab, kernel configuration and the initrd
  drop-in. Set `ASAHI_LUKS_UUID` to a fixed value to compare the same file contents
  with fixed inputs and settings. Mounting the images still leaves file system
  timestamps; an earlier comparison differed by about 25 KiB.
  `installer_data.json` does not contain that UUID.
- **Emulation speed.** The default is single-threaded TCG with `-icount`, an
  honest guest clock. Multi-threaded TCG (`ASAHI_ACCEL=mttcg`) is several
  times faster for one guest, but with three guests at once the guest clock
  ran ahead of the work and the 90 s device timeouts fired in the real root.
  All results here are from `-icount`.
- **Kernel command line.** `rootflags=subvol=root` appeared twice in the boot
  entries of kernels installed later. The code now keeps a single entry;
  that change came after the second Mac installation.

## On the real Mac

I installed twice on 2026-12-21 on my MacBook Air M2 with a 512 GB disk,
macOS 27.3 and U-Boot 2026.07.

### First installation

The older package ran through the installer. The partitions were EFI 524 MB,
boot 1.07 GB and root 412 GB. The built-in keyboard worked in the initrd.
Encrypting 383 GiB took 10 min 59 s, averaging 595.8 MiB/s.
`configure-system` took about eight minutes on a wired line. The NVRAM step
printed `before: BootPreference not set` and
`after: common:BootPreference=%00`.

I reached the Plasma desktop. Wi-Fi networks were visible; sound, brightness,
keyboard backlight, trackpad and lid close and open worked. The graphical
boot screen worked, and the logo at 160 pixels height looked right on the panel.

Defects found there and fixed since:

- Driver messages pushed the passphrase and user prompts off the screen.
  The prompts now wait for the drivers and lower the console log level while
  asking; every boot also uses `loglevel=3`. With it, only two kernel error
  lines remain per boot, both from the video decoder firmware, after the prompt.
- Encryption progress was unreadable. It now prints one line every ten seconds.
- The first login on the screen console used the US layout. The image now
  sets the XKB layout.
- `NetworkManager-vpnc` was silently missing: it is retired in Fedora 45.
  The list now names `vpnc`, and the installation checks that every listed
  package is installed.
- Guest packages for virtual machines were installed. They are now excluded.

### Second installation

The second release candidate showed the passphrase prompt,
progress lines every ten seconds and the user prompt at the bottom. Login
with a password containing `z` worked with the German layout. `id` showed
UID 1000, GID 100 (`users`) and the groups `wheel`, `games`, `video`, `audio`.
The command line had `hid_apple.fnmode=2 loglevel=3`. The root password and
git questions worked; a rerun did not ask again.

`configure-system` stopped twice:

- The firewall step used the wrong option of `firewall-offline-cmd`. This
  was fixed, and the corrected command was run in a Fedora 45 container
  with firewalld 2.5.2.
- On a restart, root's XDG variables from `pam_env.conf` reached commands
  run as the user. Clearing those variables fixed it, with a regression test.

With those two steps helped by hand, it ended with "Done". After reboot I read:

- 2551 packages; `yakuake`, `vpnc`, `kdenlive`, `kgpg` present;
  `open-vm-tools`, `kde-connect`, `fprintd` absent.
- Firewall zone `public`, with only `dhcpv6-client` and `ssh`; root password set;
  no failed system or user units.
- Plymouth theme `asahi-passphrase`, a graphical passphrase prompt with the
  right layout, Plasma login and a Wayland session.
- `/` mounted with `noatime`; ModemManager and systemd-resolved disabled;
  names resolved; `BootPreference=%00`; Fn mode 2.
- zsh, Oh My Zsh and Powerlevel10k; `ssh-agent.socket` active.
- Boot time 17.7 s: initrd 9.2 s, userspace 8.3 s.

### Known issues left unchanged

- `speakersafetyd` exits twice with "Invalid sample rate" at every boot and
  runs on the third start. Its unit restarts on failure. This was not seen
  on the first boot without the desktop. I treat it as a start race; the
  cause is not proven.
- Powerdevil logs `EACCES` on `/dev/i2c-0` to `/dev/i2c-4`. The ddcutil rule
  opens only I2C buses of graphics cards. These are SoC buses on this Mac,
  so access stays closed.
- First-boot lines show a kernel time stamp and the unit tag twice. This is cosmetic.
- Kernel messages of level critical or higher still reach the screen during the
  prompts of the first boot. The first boot script lowers the console log level,
  which silences the kernel's own console, but in the guest a test message of
  level 2 was shown in colour all the same, by another path that takes its
  threshold from `loglevel=3` (most likely the boot screen program showing kernel
  messages itself; not proven). Errors and less severe messages are kept away
  by `loglevel=3`. The test `quiet-prompt` therefore checks the shipped
  arguments with messages of level 4, and its counter-test drops `loglevel=3`;
  it does not notice a missing lowering in the script.

## Not tested, or tested only in part

- Hardware validation of the current scripts: pending. Earlier scripts completed
  first-boot encryption, user creation and a full `sudo configure-system`
  through the Plasma login. Later COPR fonts, pins, markers and checks have
  not completed that hardware run.
- `user-repeat`, `second-installation` and `root-space` on the current state,
  including their counter-tests: pending.
- On the current image, the corrected `second-boot` rerun and the reruns of
  `keymap`, `mismatch`, `power-loss`, `script-failure`, `slow-typing` and
  `long-encrypt`: pending.
- `chain`, `configure`, `desktop` and `boot-screen` on the current state,
  with their counter-tests where present: pending.

Before publishing a changed image, complete the manual guest suite in the
[README](../README.md#tests), including encryption, second boot, interruption
recovery, user creation, kernel update and the full desktop chain. The workflow
does not execute these boot tests. The unfinished results above do not establish
that the current image passes them.

To finish the outstanding guest runs, prepare the disks and environment listed
in the [README](../README.md#tests) and `tests/run.py`, then run:

```sh
tests/run.py second-boot
tests/run.py keymap
tests/run.py keymap --counter
tests/run.py mismatch
tests/run.py mismatch --counter
tests/run.py power-loss
tests/run.py power-loss --counter
tests/run.py script-failure
tests/run.py slow-typing
tests/run.py slow-typing --counter
tests/run.py long-encrypt
tests/run.py long-encrypt --counter
ASAHI_MEM=4096 tests/run.py chain
ASAHI_MEM=4096 tests/run.py configure
ASAHI_MEM=4096 tests/run.py configure --counter
ASAHI_MEM=4096 tests/run.py configure --counter-packages
ASAHI_MEM=4096 tests/run.py desktop
ASAHI_MEM=4096 tests/run.py desktop --counter
ASAHI_MEM=4096 tests/run.py boot-screen
ASAHI_MEM=4096 tests/run.py boot-screen --counter
tests/run.py user-repeat
tests/run.py user-repeat --counter
tests/run.py second-installation
tests/run.py second-installation --counter
tests/run.py root-space
tests/run.py root-space --counter
```

`configure --counter` and `configure --counter-packages` are package rejection
checks: they must return 0 after confirming the expected rejection, and fail if
the request is accepted or rejected for a different reason. The other counter
runs above deliberately invalidate a normal assertion and must fail. `second-boot`, `user-leftover`, `script-failure`
and `chain` have no counter-test and reject `--counter`. `root-space` must
refuse a partition completely filled by its file system without changing it;
its counter uses the ordinary disk with room for the header, reaches the
passphrase prompt, and must fail the refusal assertion. These commands record
remaining work, not new test results.

`configure --counter-packages` starts from `configured.qcow2`, adds the already
excluded `kpat` to the explicit package list and confirms that the repository
query resolves it. Only in this guest, the install command gets
`--skip-unavailable`, so dnf can omit the excluded request and reach the
post-install check. The check must confirm the rejection
`package kpat is not installed` in the post-install error and return 0. It reuses the installed
desktop to avoid another full installation.
