# How the OS package reaches the Mac

This records the distribution decision and what the published rules say,
not legal advice.

## Facts

- The built package is about 1.23 GB (official Minimal zip: 1.15 GB). It still
  contains `fedora-asahi-remix-release` and the branding of the official image,
  including `fedora.icns`; its `os-release` says `NAME="Fedora Linux Asahi Remix"`.
  The reference Minimal RPM database has `fedora-asahi-remix-release`,
  `fedora-asahi-remix-release-common` and
  `fedora-asahi-remix-release-identity-basic`. It has no installed RPM named
  exactly `fedora-logos`, `fedora-release` or `fedora-release-notes`; the Asahi
  release package provides `fedora-release`. The repack scripts remove or
  replace none of these packages or the existing branding.
- The installer does not verify an OS package beyond the CRC of the zip
  members. It reads either a local file or an HTTP address. For HTTP it needs
  `Content-Length` on HEAD and range requests, sends no authentication, and
  drops the query string of a redirect, so direct GitHub release asset URLs
  (signed redirect addresses) fail with it. GitHub Pages and raw files stop at 100 MB
  per file. (Read from `urlcache.py` and `osinstall.py` of installer 0.9.2.)
- The bootstrap of this project downloads the package to a local file with
  `curl -L` restricted to HTTPS redirects from the rolling release by default,
  or from an explicit HTTPS address (HTTP only for localhost and 127.0.0.1).
  All remote sources use a flat layout and require `SHA256SUMS`;
  the bootstrap checks the zip and JSON with `shasum -a 256` before starting the
  installer. A local directory retains the `os/<package>.zip` layout.
  Release redirects work because the installer receives a local file.

## Trust anchors

The bootstrap script itself is fetched from the repository's `main` branch
and executed before its own checks can run. This trusts the repository's GitHub
account, GitHub's infrastructure and TLS delivery. A party able to replace that
script can also replace its pins and checks. Whoever can write the release
controls the zip, metadata and checksums together.

For remote packages, SHA-256 checks detect transfer errors and inconsistent
files. They establish integrity relative to `SHA256SUMS` only if that file is
trusted. A compromised HTTPS source or mirror can replace all three files
consistently. There is no independent signature for this project's package or
release metadata. Explicit local directories are trusted directly.

Both `installer/install.sh` and `repack/ci-build.sh` declare `INSTALLER_VERSION`
and `INSTALLER_SHA256`. They download that version and verify its archive before
extracting or executing its code; `tests/installer.py --offline` checks that the
two declarations agree. The official image zip and JSON each have a pinned
SHA-256 in `repack/ci-build.sh`. The manual commands in the README and install
guide check both too; `build-package.sh` expects already verified inputs.
These checks trust the process used to obtain and inspect the pinned sources.

A new official image, installer version or action version needs its pin changed
in the same commit: the image and JSON checksums in `repack/ci-build.sh` and the
manual commands, the installer version and checksum in both scripts, and the
action commits in `.github/workflows/build.yml`.

The system also trusts the Fedora and Asahi package repositories used later,
plus the two own font COPRs `mschabhuettl/ttf-meslo-nerd-font-powerlevel10k` and
`mschabhuettl/ttf-ms-win11-auto`. These are the only additional package sources;
RPM Fusion and Flathub are not enabled. The Microsoft font package downloads
about 450 MiB from Microsoft, verifies each font with SHA-256 and bundles no
Microsoft fonts. Installation accepts Microsoft's licence terms: a valid
Windows licence and permitted use are required; redistribution is not allowed.
Oh My Zsh and Powerlevel10k are fetched unverified from upstream development
branches, as on my Arch system. Version pins do not remove trust in the selected
installer, workflow actions, package repositories or those upstream sources.

## What Fedora's rules say

Fedora trademark guidelines, <https://docs.fedoraproject.org/en-US/legal/trademarks/>,
section "Distributing combinations of Fedora Materials with non-Fedora or
modified Fedora Materials":

> Community members may use the Fedora Remix Trademarks on and in conjunction
> with software that commingles unmodified Fedora Materials with other
> software or content that is not provided officially by the Fedora Project,
> or that provides modified Fedora Materials, provided that:
>
> * the fedora-logos, fedora-release, and fedora-release-notes RPM packages
>   are removed, although you may replace these with packages of your own
>   devising not containing the Fedora Trademarks; and
> * a notice is prominently displayed indicating that:
>   * the software provided is not provided or supported by the Fedora
>     Project; and
>   * official Fedora Materials are available through the Fedora Project
>     website, and linking to the Fedora Project website at
>     https://fedoraproject.org/.

The same document, section "Fedora Remix":

> Other uses of any Fedora Trademarks to refer to work that includes or is
> derived from Fedora Materials are not permitted.

and at its beginning:

> Nothing in these Guidelines is meant to limit your rights under the terms
> of a free and open source software license.

The Remix page, <https://fedoraproject.org/wiki/Remix>:

> You may not use these without permission, except as written in our
> trademark guidelines.

Fedora Asahi Remix itself carries the Fedora name and logo by a decision of
the Fedora Council, <https://pagure.io/Fedora-Council/tickets/issue/432>
("Trademark approval request: Fedora Asahi Remix/Spin", approved 2023-04-06):

> As a special exception, we allow "Fedora Asahi Remix".

> As a special exception, we grant the right to use the Fedora logo in the
> image

The exception is addressed to the Asahi SIG. It does not mention images that
others modify.

## Decision

GitHub Actions builds the OS package on `ubuntu-24.04-arm` on every push to
`main` and on manual dispatch. It downloads
`https://fedora-asahi-remix.org/os/fedora-45-minimal-202611011600.zip` and
`https://fedora-asahi-remix.org/os/fedora-45-minimal-202611011600.json`, then
runs the same `repack/build-package.sh` used locally. There is no manual
upload of a locally built image. The recorded official JSON has no checksum
for the input zip. `repack/ci-build.sh` instead checks separately pinned SHA-256
values for the official zip and JSON before building.

The public rolling release has the fixed tag `latest`. Only a run from `main`
whose source still matches the current `main` head immediately before publication
may update it. Older reruns are refused. Other refs build and test without
publishing, with separate concurrency groups. The build job has read-only
repository permissions and checkout does not retain credentials. It uploads
only the release directory with artifact compression disabled.

The separate publish job has write permission. Before any release change it
requires exactly three regular files: the modified zip, `installer_data.json`
and `SHA256SUMS`. Symlinks, extra files and unexpected checksum entries are
rejected; the job independently recomputes both file checksums and compares them
with the supplied sums. It generates release notes from workflow data and the
verified checksums, rather than accepting notes from the artifact.
The artifact is subject to the account's Actions storage quota, separate from
the release asset limit; sufficient quota for the roughly 1.23 GB upload is required.
The roughly 1.23 GB zip is below the 2 GiB limit per release asset. Release notes
identify the source revision, output checksums and the Fedora remix notice.
The bootstrap uses `https://github.com/mschabhuettl/asahi-linux-install/releases/download/latest`,
so it follows the fixed tag even if another release is marked latest.
The workflow also marks this release latest.

Builds from the same ref are serialized. Updating several release assets is
not atomic; a
download during replacement can fail or get a checksum mismatch. The
bootstrap stops in either case; rerun it after the workflow finishes.
The checksums detect damaged or inconsistent downloads, not an independently
signed publisher identity.

The quoted conditions are not all met. The three exact RPM names in the
removal clause are absent from the reference Minimal package already, but
this project retains Fedora trademarks and the Asahi release packages. It
does not supply its own replacement packages without Fedora trademarks, so
it does not meet that replacement condition. The notice condition is met
by the notice in the README and every release's notes: this
software is not provided or supported by the Fedora Project, and official
Fedora software is available at <https://fedoraproject.org/>. Adding the
notice does not remove the remaining branding. The cited Asahi SIG exception
does not explicitly authorize this project's modified image.

Local building and installation from a directory remain available. The
build needs Linux loop mounts of ext4 and btrfs, but no chroot or execution
of ARM binaries. ARM64 is the chosen runner, not a build requirement.
The workflow installs the actual host commands, including `uuid-runtime`
for `uuidgen` and Perl for the bootstrap's `shasum`; host `cryptsetup` and
`btrfs-progs` commands are not called.

The published first release predates the current pins and publication checks.
It was installed with the one-line command on a MacBook Air M2. First-boot
encryption, user creation and a full `sudo configure-system` through the Plasma
login ran there with earlier scripts. Later COPR font, pin, marker and check
changes have only the emulated guest and offline results listed in
[phase 2](phase-2.md); current hardware and publication validation are pending.
The source zip is 1,146,850,086 bytes; its unpacked contents
are 5,368,444,888 bytes (boot image 1 GiB, root image about 3.98 GiB, plus
ESP files and icon). Together with about 1.23 GB of output, that is about
7.75 GB before scratch space. `ci-build.sh` requires at least 10 GiB free
before downloading. Unpacked build images are removed before the installer
tests, which need another downloaded copy of the output zip, the official
installer archive and its extracted files. Release staging uses a hard link.
Future runs still need that free space and the same mount support.
