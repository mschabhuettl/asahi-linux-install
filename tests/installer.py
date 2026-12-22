#!/usr/bin/env python3
"""Checks of the installer side that run without a Mac.

usage: installer.py [--counter | --counter-checksum | --offline]

  ASAHI_OUT        output directory of repack/build-package.sh; required
  ASAHI_INSTALLER  unpacked official installer (installer-<version>.tar.gz); required
  ASAHI_TEST_SHELL shell command for the bootstrap, default sh (e.g. bash --posix)

--offline uses tiny fixture files and a curl stand-in, without network or images.

The OS package is opened the way the installer opens it: as a local file with
Python's zipfile, and over HTTP with the installer's own URLCache. Every
member is read once, which checks its CRC. Then the bootstrap runs up to the
point where it would start the installer, from a directory, a flat HTTP
address, and stdin with no argument and a foreign installer_data.json in the
working directory. The bootstrap comes from this checkout. The installer
download is served locally from the unpacked installer's entry points;
caffeinate is a stand-in. Wrong and missing checksums for both release files,
non-local HTTP sources and HTTPS-to-HTTP redirects must be refused. The
redirect check uses openssl for a temporary local TLS certificate.

Counter: one byte in the middle of the package is flipped, and the run has to
fail. --counter-checksum changes the published checksum and must fail before
the installer is downloaded or started.
"""

import contextlib
import hashlib
import io
import re
import http.server
import json
import os
import shlex
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import zipfile

OUT = os.environ.get("ASAHI_OUT", "")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALLER_FIXTURE = ""
SHELL = shlex.split(os.environ.get("ASAHI_TEST_SHELL", "sh"))


def fail(msg):
    print("FAIL: " + msg, flush=True)
    sys.exit(1)


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    """Static files with single byte ranges, which http.server lacks."""

    def log_message(self, *args):
        if self.server.requests is not None:
            self.server.requests.append(self.path)

    def send_head(self):
        if self.server.redirect is not None:
            self.send_response(302)
            self.send_header("Location", self.server.redirect + self.path)
            self.end_headers()
            return None
        spec = self.headers.get("Range")
        if not spec:
            return super().send_head()
        path = self.translate_path(self.path)
        size = os.path.getsize(path)
        first, last = spec.split("=")[1].split("-")
        first, last = int(first), min(int(last or size - 1), size - 1)
        f = open(path, "rb")
        f.seek(first)
        self.send_response(206)
        self.send_header("Content-Range", "bytes %d-%d/%d" % (first, last, size))
        self.send_header("Content-Length", str(last - first + 1))
        self.end_headers()
        self.range_left = last - first + 1
        return f

    def copyfile(self, source, outputfile):
        left = getattr(self, "range_left", None)
        if left is None:
            return super().copyfile(source, outputfile)
        outputfile.write(source.read(left))


def serve(directory, requests=None, context=None, redirect=None):
    handler = lambda *a, **kw: RangeHandler(*a, directory=directory, **kw)  # noqa: E731
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.requests = requests
    server.redirect = redirect
    if context:
        server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return "%s://127.0.0.1:%d" % ("https" if context else "http", server.server_address[1])


def check_package(pkg, entry):
    """What osinstall.py needs from the package."""
    parts = entry["partitions"]
    if (len(parts) != 3 or
            [(part.get("type"), part.get("source"), part.get("image")) for part in parts] !=
            [("EFI", "esp", None), ("Linux", None, "boot.img"), ("Linux", None, "root.img")] or
            parts[0].get("format") != "fat" or parts[2].get("expand") is not True or
            any(part.get("expand") for part in parts[:2])):
        fail("unexpected EFI, boot and expanding root partition structure")
    names = set(pkg.namelist())
    for part in entry["partitions"]:
        image = part.get("image")
        if image:
            info = pkg.getinfo(image)
            if info.file_size % 4096:
                fail("%s is not a multiple of 4 KiB" % image)
            if part["size"] != "%dB" % info.file_size:
                fail("%s: size differs from installer_data.json" % image)
        source = part.get("source")
        if source and not any(name.startswith(source + "/") for name in names):
            fail("no %s/ in the package" % source)
    for name in (entry["icon"], "esp/" + entry["next_object"]):
        if name not in names:
            fail("no %s in the package" % name)


def bootstrap(source, package, installer_base, release_base, reject=None, from_file=False, ca_file=None,
              offline=None, no_stdin_flag=False, installer_checksum=None):
    """Run the bootstrap with a stand-in for caffeinate, which shows what the installer
    would be started with."""
    with tempfile.TemporaryDirectory() as tools:
        # Follow the full privileged command through stand-ins, never real sudo.
        with open(os.path.join(tools, "caffeinate"), "w") as f:
            f.write('#!/bin/sh\nset -eu\n'
                    '[ "$#" = 4 ] && [ "$1" = -dis ] && [ "$2" = sudo ] && '
                    '[ "$3" = -E ] && [ "$4" = ./install.sh ] || exit 91\n'
                    'shift 2\nexec "$ASAHI_TEST_TOOLS/sudo" "$@"\n')
        os.chmod(f.name, 0o755)
        with open(os.path.join(tools, "sudo"), "w") as f:
            f.write('#!/bin/sh\nset -eu\n'
                    '[ "$#" = 2 ] && [ "$1" = -E ] && [ "$2" = ./install.sh ] || exit 92\n'
                    'exec "$ASAHI_TEST_TOOLS/simulated-installer"\n')
        os.chmod(f.name, 0o755)
        with open(os.path.join(tools, "simulated-installer"), "w") as f:
            f.write('#!/bin/sh\nset -eu\n'
                    'test -x ./install.sh && test -f ./main.py\n'
                    'test -n "$REPO_BASE"\n'
                    'cmp installer_data.json "$REPO_BASE/installer_data.json"\n'
                    'test -f "$REPO_BASE/os/%s"\n'
                    'echo INSTALLER_STARTED\n' % package)
        os.chmod(f.name, 0o755)
        env = dict(os.environ, PATH=os.environ["PATH"] + ":" + tools, USER="tester",
                   ASAHI_TEST_TOOLS=tools)
        env.pop("ASAHI_RELEASE_BASE", None)
        if release_base is not None:
            env["ASAHI_RELEASE_BASE"] = release_base
        if ca_file:
            env["CURL_CA_BUNDLE"] = ca_file
        with open(os.path.join(REPO, "installer", "install.sh")) as f:
            script = f.read().replace("https://fedora-asahi-remix.org/installer", installer_base)
        with open(INSTALLER_FIXTURE, "rb") as f:
            checksum = hashlib.sha256(f.read()).hexdigest()
        script = re.sub(r"^INSTALLER_VERSION=.*$", "INSTALLER_VERSION=fixture", script, flags=re.M)
        script = re.sub(r"^INSTALLER_SHA256=.*$",
                        "INSTALLER_SHA256=" + (installer_checksum or checksum), script, flags=re.M)
        script = script.replace("/tmp/asahi-linux-install.XXXXXX", tools + "/bootstrap.XXXXXX")
        if offline:
            env["ASAHI_FIXTURE"] = offline
            # A shell function takes precedence over the bootstrap's fixed PATH.
            script = script.replace("REPOSITORY=", 'curl() { python3 "$ASAHI_FIXTURE/curl.py" "$@"; }\n\nREPOSITORY=', 1)
        command = SHELL if source is None else [*SHELL, "-s", "--", source]
        if source is None:
            with open(os.path.join(tools, "installer_data.json"), "w") as f:
                json.dump({"os_list": [{"name": "Foreign OS", "package": package}]}, f)
            with open(os.path.join(tools, "sh"), "w") as f:
                f.write("#!/bin/sh\n# asahi-linux-install bootstrap\n")
            os.symlink(os.path.abspath(os.path.join(OUT, "os")), os.path.join(tools, "os"))
        if from_file:
            shutil.copy(os.path.join(OUT, "installer_data.json"), tools)
            with open(os.path.join(tools, "install.sh"), "w") as f:
                f.write(script)
            command = [*SHELL, f.name]
        if no_stdin_flag:
            # Reproduce bash 3.2's stdin flags even on shells that set "s" today.
            command = [*SHELL, "-c", script, "sh"]
        proc = subprocess.run(command, input=script, cwd=tools, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        remaining = [name for name in os.listdir(tools) if name.startswith("bootstrap.")]
        if reject and remaining:
            fail("the refused bootstrap left its temporary directory")
        if not reject and proc.returncode == 0 and len(remaining) != 1:
            fail("the successful hand-over removed its temporary directory")
    print(proc.stdout.strip())
    if reject:
        if (proc.returncode == 0 or reject not in proc.stdout
                or "INSTALLER_STARTED" in proc.stdout):
            fail("the bootstrap did not reject the source before starting the installer: " + reject)
        return
    if proc.returncode != 0:
        fail("the bootstrap stopped with status %d for %s" % (proc.returncode, source))
    if "INSTALLER_STARTED" not in proc.stdout:
        fail("the bootstrap did not start the installer")


def main():
    global INSTALLER_FIXTURE
    sys.path.insert(0, os.environ["ASAHI_INSTALLER"])
    import urlcache

    counter = "--counter" in sys.argv[1:]
    with open(os.path.join(OUT, "installer_data.json")) as f:
        entry = json.load(f)["os_list"][0]
    if (entry["name"] != "Asahi Linux, encrypted on first boot"
            or entry["default_os_name"] != "Asahi Linux"):
        fail("the installer entry does not offer Asahi Linux")
    path = os.path.join(OUT, "os", entry["package"])
    scratch = None
    if counter:
        scratch = tempfile.mkdtemp(dir=OUT)
        os.mkdir(os.path.join(scratch, "os"))
        path = shutil.copy(path, os.path.join(scratch, "os", entry["package"]))
        with open(path, "r+b") as f:
            f.seek(os.path.getsize(path) // 2)
            byte = f.read(1)
            f.seek(-1, os.SEEK_CUR)
            f.write(bytes([byte[0] ^ 0xff]))
    try:
        with zipfile.ZipFile(open(path, "rb")) as pkg:
            check_package(pkg, entry)
            bad = pkg.testzip()
            if bad:
                fail("CRC error in %s" % bad)
        print("local file: layout fits installer_data.json, all members read, CRC good")

        base = serve(os.path.dirname(os.path.dirname(path)))
        cache = urlcache.URLCache(base + "/os/" + entry["package"])
        with zipfile.ZipFile(cache) as pkg:
            check_package(pkg, entry)
            if pkg.read("esp/" + entry["next_object"])[:4] == b"":
                fail("empty boot object")
            with pkg.open("boot.img") as image:
                image.read(8 * 1024 * 1024)
        print("installer URLCache over HTTP with ranges: directory and members read")

        with tempfile.TemporaryDirectory() as release, tempfile.TemporaryDirectory() as installer:
            package = entry["package"]
            os.symlink(os.path.abspath(path), os.path.join(release, package))
            shutil.copy(os.path.join(OUT, "installer_data.json"), release)
            digest = hashlib.sha256()
            with open(path, "rb") as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(block)
            checksum = digest.hexdigest()
            if "--counter-checksum" in sys.argv[1:]:
                checksum = "0" * 64
            with open(os.path.join(release, "installer_data.json"), "rb") as f:
                metadata_checksum = hashlib.sha256(f.read()).hexdigest()
            checksums = {package: checksum, "installer_data.json": metadata_checksum}
            with open(os.path.join(release, "SHA256SUMS"), "w") as f:
                for name, value in checksums.items():
                    f.write("%s  %s\n" % (value, name))
            INSTALLER_FIXTURE = os.path.join(installer, "installer-fixture.tar.gz")
            with tarfile.open(INSTALLER_FIXTURE, "w:gz") as archive:
                for name in ("install.sh", "main.py"):
                    archive.add(os.path.join(os.environ["ASAHI_INSTALLER"], name), arcname=name)
            requests = []
            release_requests = []
            installer_base = serve(installer, requests)
            release_base = serve(release, release_requests)
            bootstrap(os.path.abspath(OUT), package, installer_base, release_base)
            bootstrap(None, package, installer_base, release_base, from_file=True)
            if release_requests:
                fail("a local source fetched release files")
            for source in (release_base, release_base.replace("127.0.0.1", "localhost"), None):
                release_requests.clear()
                bootstrap(source, package, installer_base, release_base)
                if set(release_requests) != {"/installer_data.json", "/" + package, "/SHA256SUMS"}:
                    fail("the bootstrap did not fetch all release files")
            release_requests.clear()
            bootstrap(None, package, installer_base, release_base, no_stdin_flag=True)
            if set(release_requests) != {"/installer_data.json", "/" + package, "/SHA256SUMS"}:
                fail("stdin without the s flag did not use the release")
            for bad_name in ("dir/package.zip", ".package.zip"):
                with open(os.path.join(release, "installer_data.json"), "w") as f:
                    json.dump({"os_list": [{"package": bad_name}]}, f)
                release_requests.clear()
                requests.clear()
                bootstrap(release_base, package, installer_base, release_base,
                          reject="Unexpected package name")
                if release_requests != ["/installer_data.json"] or requests:
                    fail("an invalid package name was followed by a download")
            shutil.copy(os.path.join(OUT, "installer_data.json"), release)
            for name in checksums:
                for missing in (False, True):
                    with open(os.path.join(release, "SHA256SUMS"), "w") as f:
                        for item, value in checksums.items():
                            if item == name:
                                if missing:
                                    continue
                                value = "0" * 64
                            f.write("%s  %s\n" % (value, item))
                    for source in (release_base, None):
                        requests.clear()
                        bootstrap(source, package, installer_base, release_base,
                                  reject="SHA-256 checksum mismatch or missing checksum for " + name)
                        if requests:
                            fail("the bootstrap contacted the installer server after a wrong or missing checksum")
            requests.clear()
            release_requests.clear()
            for source in ("http://example.invalid", "http://localhost.example.invalid",
                           "http://127.0.0.1.example.invalid", "http://localhost:80@example.invalid"):
                bootstrap(source, package, installer_base, release_base,
                          reject="HTTP sources are allowed only for localhost and 127.0.0.1")
            bootstrap(None, package, installer_base, os.path.abspath(OUT),
                      reject="ASAHI_RELEASE_BASE must be an HTTPS URL")
            if requests or release_requests:
                fail("the bootstrap downloaded files from a refused source")

            certificate = os.path.join(installer, "localhost.crt")
            key = os.path.join(installer, "localhost.key")
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                            "-keyout", key, "-out", certificate, "-days", "1",
                            "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1"],
                           check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certificate, key)
            redirects = []
            redirect_base = serve(release, redirects, context=context, redirect=release_base)
            bootstrap(redirect_base, package, installer_base, release_base,
                      reject="Protocol \"http\"", ca_file=certificate)
            if redirects != ["/installer_data.json"] or release_requests or requests:
                fail("the bootstrap followed an HTTPS-to-HTTP redirect")
    finally:
        if scratch:
            shutil.rmtree(scratch)
    print("PASS")


def check_pins():
    with open(os.path.join(REPO, "installer/install.sh")) as f:
        bootstrap_script = f.read()
    with open(os.path.join(REPO, "repack/ci-build.sh")) as f:
        build_script = f.read()
    for key in ("INSTALLER_VERSION", "INSTALLER_SHA256"):
        values = [re.search(r"^" + key + r"=(\S+)$", script, re.M)
                  for script in (bootstrap_script, build_script)]
        if not all(values) or values[0][1] != values[1][1]:
            fail("bootstrap and CI installer pins differ: " + key)
    if "/latest" in build_script or "$INSTALLER_BASE/latest" in bootstrap_script:
        fail("installer version must not come from latest")
    # Exercise the actual CI checksum guard without downloads or extraction.
    start = build_script.index('actual=$(shasum -a 256 "$work/installer.tar.gz")')
    end = build_script.index('tar -xf "$work/installer.tar.gz"', start)
    with tempfile.TemporaryDirectory() as work:
        archive = os.path.join(work, "installer.tar.gz")
        with open(archive, "wb") as f:
            f.write(b"installer fixture")
        for valid in (False, True):
            checksum = hashlib.sha256(b"installer fixture").hexdigest() if valid else "0" * 64
            proc = subprocess.run(["bash", "-eu", "-c", build_script[start:end]],
                                  env=dict(os.environ, work=work, INSTALLER_SHA256=checksum),
                                  capture_output=True, text=True)
            if (proc.returncode == 0) != valid:
                fail("CI did not enforce the installer checksum")
    start = build_script.index('if ! printf', build_script.index('refusing to build.'))
    end = build_script.index('python3 - "$official.json"', start)
    with tempfile.TemporaryDirectory() as work:
        with open(os.path.join(work, "fixture.json"), "wb") as f:
            f.write(b"metadata fixture")
        for valid in (False, True):
            checksum = hashlib.sha256(b"metadata fixture").hexdigest() if valid else "0" * 64
            proc = subprocess.run(["bash", "-eu", "-c", build_script[start:end]], cwd=work,
                                  env=dict(os.environ, official="fixture", official_json_sha256=checksum),
                                  capture_output=True, text=True)
            if (proc.returncode == 0) != valid:
                fail("CI did not enforce the official metadata checksum")
    print("installer pins agree; CI rejects bad installer and metadata checksums")


def check_partition_regressions():
    entry = {"partitions": [
        {"type": "EFI", "source": "esp", "format": "fat"},
        {"type": "Linux", "image": "boot.img", "size": "4096B"},
        {"type": "Linux", "image": "root.img", "size": "4096B", "expand": True}],
        "icon": "fedora.icns", "next_object": "m1n1/boot.bin"}
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as pkg:
        for name in ("boot.img", "root.img", "fedora.icns", "esp/m1n1/boot.bin"):
            pkg.writestr(name, bytes(4096))
    with zipfile.ZipFile(data) as pkg:
        check_package(pkg, entry)
        variants = [[], entry["partitions"][::-1]]
        for index, key, value in ((2, "expand", False), (1, "type", "EFI")):
            parts = [dict(part) for part in entry["partitions"]]
            parts[index][key] = value
            variants.append(parts)
        for parts in variants:
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    check_package(pkg, dict(entry, partitions=parts))
            except SystemExit as exc:
                if exc.code != 1:
                    raise
            else:
                fail("invalid partition structure was accepted")
    print("partition structure rejects missing, reordered and nonexpanding partitions")


def check_publish():
    import textwrap
    with open(os.path.join(REPO, ".github/workflows/build.yml")) as f:
        workflow = f.read()
    script = textwrap.dedent(workflow.split("        run: |\n")[-1])
    with tempfile.TemporaryDirectory() as work:
        tools = os.path.join(work, "bin")
        release = os.path.join(work, "asahi-build/release")
        os.makedirs(tools)
        os.makedirs(release)
        with open(os.path.join(tools, "gh"), "w") as f:
            f.write('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ['TEST_GH_LOG'], 'a') as log:
    log.write(json.dumps(args) + '\\n')
if args[:2] == ['api', 'repos/test/repo/git/ref/heads/main']:
    print(os.environ['TEST_MAIN'])
elif args[:2] == ['api', 'repos/test/repo/git/ref/tags/latest']:
    sys.exit(1)
elif args[:3] == ['release', 'view', 'latest']:
    if '--json' in args:
        print('fixture.zip\\ninstaller_data.json\\nSHA256SUMS')
    else:
        sys.exit(1)
''')
        os.chmod(f.name, 0o755)
        log = os.path.join(work, "gh.log")
        env = dict(os.environ, PATH=tools + ":" + os.environ["PATH"], RUNNER_TEMP=work,
                   GH_REPO="test/repo", GITHUB_SHA="current", TEST_GH_LOG=log)
        for case in ("valid", "stale", "extra", "symlink", "directory", "checksum", "missing"):
            for name in os.listdir(release):
                path = os.path.join(release, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    os.unlink(path)
            assets = {"fixture.zip": b"fixture", "installer_data.json":
                      json.dumps({"os_list": [{"package": "fixture.zip"}]}).encode()}
            for name, contents in assets.items():
                with open(os.path.join(release, name), "wb") as f:
                    f.write(contents)
            with open(os.path.join(release, "SHA256SUMS"), "w") as f:
                for name, contents in assets.items():
                    f.write(hashlib.sha256(contents).hexdigest() + "  " + name + "\n")
            if case == "extra":
                with open(os.path.join(release, "release-notes.md"), "w") as f:
                    f.write("untrusted notes")
            elif case in ("symlink", "directory", "missing"):
                os.unlink(os.path.join(release, "fixture.zip"))
                if case == "symlink":
                    os.symlink("installer_data.json", os.path.join(release, "fixture.zip"))
                elif case == "directory":
                    os.mkdir(os.path.join(release, "fixture.zip"))
            elif case == "checksum":
                with open(os.path.join(release, "fixture.zip"), "ab") as f:
                    f.write(b"corrupt")
            with open(log, "w"):
                pass
            proc = subprocess.run(["bash", "-euo", "pipefail", "-c", script],
                                  env=dict(env, TEST_MAIN="newer" if case == "stale" else "current"),
                                  capture_output=True, text=True)
            with open(log) as f:
                calls = [json.loads(line) for line in f]
            if (proc.returncode == 0) != (case == "valid"):
                fail("publication guard case " + case + ": " + proc.stdout + proc.stderr)
            if case == "valid":
                uploads = [args for args in calls if args[:2] == ["release", "upload"]]
                if uploads != [["release", "upload", "latest", "fixture.zip", "installer_data.json", "SHA256SUMS", "--clobber"]]:
                    fail("publication uploaded unexpected files")
            elif any(args[:2] != ["api", "repos/test/repo/git/ref/heads/main"] for args in calls):
                fail("rejected publication changed GitHub state")
    print("publication accepts exact assets and rejects stale builds and invalid artifacts")


def offline():
    global OUT, INSTALLER_FIXTURE
    check_pins()
    check_partition_regressions()
    check_publish()
    with tempfile.TemporaryDirectory() as work:
        OUT = os.path.join(work, "local")
        os.makedirs(os.path.join(OUT, "os"))
        package = "fixture.zip"
        with open(os.path.join(OUT, "os", package), "wb") as f:
            f.write(b"fixture package")
        metadata = {"os_list": [{"package": package}]}
        with open(os.path.join(OUT, "installer_data.json"), "w") as f:
            json.dump(metadata, f)
        for name in (package, "installer_data.json"):
            shutil.copy(os.path.join(OUT, "os", name) if name == package else os.path.join(OUT, name), work)
        with open(os.path.join(work, "SHA256SUMS"), "w") as f:
            for name in (package, "installer_data.json"):
                with open(os.path.join(work, name), "rb") as asset:
                    f.write("%s  %s\n" % (hashlib.sha256(asset.read()).hexdigest(), name))
        for name in ("install.sh", "main.py"):
            with open(os.path.join(work, name), "w") as f:
                f.write("# fixture\n")
        os.chmod(os.path.join(work, "install.sh"), 0o755)
        INSTALLER_FIXTURE = os.path.join(work, "installer-fixture.tar.gz")
        with tarfile.open(INSTALLER_FIXTURE, "w:gz") as archive:
            for name in ("install.sh", "main.py"):
                archive.add(os.path.join(work, name), arcname=name)
        with open(os.path.join(work, "curl.py"), "w") as f:
            f.write('''import os, pathlib, shutil, sys
work = pathlib.Path(os.environ["ASAHI_FIXTURE"])
args = sys.argv[1:]
url = args[-1]
assert url.startswith(("https://release.invalid/", "https://installer.invalid/",
                           "https://github.com/mschabhuettl/asahi-linux-install/releases/download/latest/")), url
with (work / "requests").open("a") as f:
    f.write(url + "\\n")
source = work / url.rsplit("/", 1)[1]
if "-o" in args:
    shutil.copyfile(source, args[args.index("-o") + 1])
else:
    sys.stdout.buffer.write(source.read_bytes())
''')
        release_base, installer_base = "https://release.invalid", "https://installer.invalid"

        def run(source=None, default_release=False, **kw):
            with open(os.path.join(work, "requests"), "w"):
                pass
            bootstrap(source, package, installer_base, None if default_release else release_base,
                      offline=work, **kw)
            with open(os.path.join(work, "requests")) as f:
                return f.read().splitlines()

        for kw in ({}, {"no_stdin_flag": True}):
            requests = run(**kw)
            if requests[0] != release_base + "/installer_data.json":
                fail("stdin used the foreign local metadata")
        for source, kw in ((OUT, {}), (None, {"from_file": True})):
            if any(url.startswith(release_base) for url in run(source, **kw)):
                fail("the local script did not use its own metadata")
        expected_release = "https://github.com/mschabhuettl/asahi-linux-install/releases/download/latest/"
        requests = run(default_release=True)
        expected = [expected_release + name for name in ("installer_data.json", package, "SHA256SUMS")]
        if requests != expected + [installer_base + "/installer-fixture.tar.gz"]:
            fail("the default release URLs or pinned installer URL changed")
        run(installer_checksum="0" * 64, reject="Installer SHA-256 checksum mismatch")
        with open(INSTALLER_FIXTURE, "rb") as f:
            good_archive = f.read()
        with open(INSTALLER_FIXTURE, "wb") as f:
            f.write(b"not an archive")
        run(installer_checksum=hashlib.sha256(good_archive).hexdigest(),
            reject="Installer SHA-256 checksum mismatch")
        with open(INSTALLER_FIXTURE, "wb") as f:
            f.write(good_archive)
        sums = os.path.join(work, "SHA256SUMS")
        with open(sums) as f:
            good_sums = f.read()
        for name in (package, "installer_data.json"):
            with open(sums, "w") as f:
                f.write("".join("0" * 64 + "  " + name + "\n" if line.endswith("  " + name + "\n")
                                else line for line in good_sums.splitlines(True)))
            requests = run(reject="SHA-256 checksum mismatch or missing checksum for " + name)
            if any(url.startswith(installer_base) for url in requests):
                fail("a refused release checksum reached the installer download")
        with open(sums, "w") as f:
            f.write(good_sums)
        for bad_name in ("dir/package.zip", ".package.zip"):
            with open(os.path.join(work, "installer_data.json"), "w") as f:
                json.dump({"os_list": [{"package": bad_name}]}, f)
            for source in (None, release_base):
                requests = run(source, reject="Unexpected package name")
                if requests != [release_base + "/installer_data.json"]:
                    fail("an invalid package name was followed by a download")
    print("PASS: offline bootstrap, pins, partition structure and publication checks")


if __name__ == "__main__":
    if "--offline" in sys.argv[1:]:
        offline()
    else:
        main()
