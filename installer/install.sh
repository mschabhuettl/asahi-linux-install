#!/bin/sh
# Bootstrap for macOS: fetch the official Asahi installer and run it with the
# OS package of this project instead of the official list.
# asahi-linux-install bootstrap
#
# usage: sh install.sh [source]
#
# A directory holds installer_data.json and os/<package>.zip, as written by
# repack/build-package.sh. An HTTPS address holds installer_data.json,
# <package>.zip and SHA256SUMS in a flat layout. With no source, use the
# script's directory only when $0 is this script and that directory holds
# installer_data.json; otherwise use the release, including when run from stdin.
# ASAHI_RELEASE_BASE overrides only the release base address, not checksum checks.
# HTTP is allowed only for localhost and 127.0.0.1; redirects require HTTPS.
#
# Follows the official bootstrap, https://fedora-asahi-remix.org/install
# (MIT), without its installation report.
# SPDX-License-Identifier: MIT
# Copyright (c) 2021 The Asahi Linux contributors

REPOSITORY=mschabhuettl/asahi-linux-install

set -e

export LC_ALL=en_US.UTF-8
export LANG=en_US.UTF-8
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

INSTALLER_BASE=https://fedora-asahi-remix.org/installer
INSTALLER_VERSION=0.9.2
INSTALLER_SHA256=7968b93cf1b9e22078ee50e6f16b116ae3e7c404ff05dc91f4910b01d3b10af2
export DISTRO="Fedora Asahi Remix"
export DISTRO_DOCS=https://docs.fedoraproject.org/en-US/fedora-asahi-remix/

src=${1-}
if [ "$#" = 0 ]; then
    if [ "${0##*/}" = install.sh ] && [ -f "$0" ] && head -n 4 "$0" | grep -qx '# asahi-linux-install bootstrap' &&
        [ -f "$(dirname "$0")/installer_data.json" ]; then
        src=$(dirname "$0")
    else
        src=${ASAHI_RELEASE_BASE:-https://github.com/$REPOSITORY/releases/download/latest}
        case $src in
            https://* | http://*) ;;
            *) echo "ASAHI_RELEASE_BASE must be an HTTPS URL (HTTP is allowed only for localhost and 127.0.0.1)." >&2; exit 1 ;;
        esac
    fi
fi
case $src in
    http://* | https://*) src=${src%/} ;;
    *) src=$(cd "$src" && pwd) ;;
esac

download() (
    url=$1
    shift
    protocols='=https'
    case $url in
        http://*)
            host=${url#http://}
            host=${host%%/*}
            case $host in
                localhost | 127.0.0.1) protocols='=http,https' ;;
                localhost:* | 127.0.0.1:*)
                    port=${host#*:}
                    case $port in
                        "" | *[!0-9]*) ;;
                        *) protocols='=http,https' ;;
                    esac
                    ;;
            esac
            if [ "$protocols" = '=https' ]; then
                echo "HTTP sources are allowed only for localhost and 127.0.0.1; use HTTPS." >&2
                exit 1
            fi
            ;;
    esac
    curl --proto "$protocols" --proto-redir '=https' "$@" "$url"
)

TMP=$(mktemp -d /tmp/asahi-linux-install.XXXXXX)
trap 'rm -rf "$TMP"' EXIT
cd "$TMP"

echo
echo "Bootstrapping installer:"

case $src in
    http://* | https://*)
        echo "  Downloading the OS package list..."
        download "$src/installer_data.json" --no-progress-meter -fL -o installer_data.json
        package=$(sed -n 's/.*"package": *"\([^"]*\)".*/\1/p' installer_data.json)
        case $package in
            "" | .* | *[!a-zA-Z0-9._-]*)
                echo "Unexpected package name in installer_data.json: $package"
                exit 1
                ;;
        esac
        echo "  Downloading the OS package $package..."
        mkdir os
        download "$src/$package" -fL -o "os/$package"
        download "$src/SHA256SUMS" --no-progress-meter -fL -o SHA256SUMS
        for file in installer_data.json "os/$package"; do
            expected=$(awk -v file="${file##*/}" '$2 == file { print $1 }' SHA256SUMS)
            actual=$(shasum -a 256 "$file")
            actual=${actual%% *}
            if [ "$expected" != "$actual" ]; then
                echo "SHA-256 checksum mismatch or missing checksum for ${file##*/}; refusing to start the installer." >&2
                exit 1
            fi
        done
        echo "  SHA-256 checksums verified."
        export REPO_BASE="$TMP"
        ;;
    *)
        cp "$src/installer_data.json" installer_data.json
        package=$(sed -n 's/.*"package": *"\([^"]*\)".*/\1/p' installer_data.json)
        [ -f "$src/os/$package" ] || {
            echo "Missing OS package $src/os/$package"
            exit 1
        }
        export REPO_BASE="$src"
        ;;
esac

PKG_VER=$INSTALLER_VERSION
echo "  Version: $PKG_VER"
PKG="installer-$PKG_VER.tar.gz"

echo "  Downloading..."
download "$INSTALLER_BASE/$PKG" --no-progress-meter -fL -o "$PKG"

actual=$(shasum -a 256 "$PKG")
actual=${actual%% *}
if [ "$actual" != "$INSTALLER_SHA256" ]; then
    echo "Installer SHA-256 checksum mismatch; refusing to extract or start the installer." >&2
    exit 1
fi

echo "  Extracting..."
tar xf "$PKG"

echo "  Initializing..."
echo

if [ "$USER" != "root" ]; then
    echo "The installer needs to run as root."
    echo "Please enter your sudo password if prompted."
    exec caffeinate -dis sudo -E ./install.sh
else
    exec caffeinate -dis ./install.sh
fi
