#!/bin/bash
# Switch the boot screen that asks for the disk passphrase.
#
#   sudo boot-screen graphical   the Asahi logo with a passphrase entry
#   sudo boot-screen text        the plain prompt between the boot messages
#
# The image comes with the text prompt. Switch to the graphical one only
# after the text prompt has worked on the machine, and keep in mind that the
# text prompt comes back with: boot-screen text
#
# The theme uses Plymouth's two-step plugin. Its pictures are copied from the
# installed packages plymouth-theme-spinner (entry, lock, animation) and
# plymouth-theme-asahi (logo). two-step draws pictures in their own size, so
# the logo is shrunk here to BOOT_LOGO_HEIGHT of settings.env.
set -euo pipefail

# shellcheck source=/dev/null
. /usr/local/share/asahi-linux-install/settings.env
conf=/usr/local/share/asahi-linux-install/configure
theme=/usr/share/plymouth/themes/asahi-passphrase
# shellcheck source=configure/kernel-args.sh
. "$conf/kernel-args.sh"

die() {
    echo "boot-screen: $*" >&2
    exit 1
}

[ "$(id -u)" = 0 ] || die "run as root: sudo boot-screen graphical|text"
case ${1:-} in
    graphical)
        curl -fsS --max-time 30 -o /dev/null https://mirrors.fedoraproject.org/ ||
            die "no network, needed for the packages of the graphical screen"
        [[ $BOOT_LOGO_HEIGHT =~ ^[1-9][0-9]*$ ]] || die "BOOT_LOGO_HEIGHT in settings.env is not a number"
        # ImageMagick comes with the desktop groups already.
        dnf -y install plymouth-plugin-two-step plymouth-plugin-label plymouth-theme-spinner \
            plymouth-theme-asahi ImageMagick
        install -d -m 0755 "$theme"
        install -m 0644 /usr/share/plymouth/themes/spinner/*.png "$theme/"
        magick /usr/share/plymouth/themes/asahi/asahi.png -resize "x$BOOT_LOGO_HEIGHT" "$theme/watermark.png"
        chmod 0644 "$theme/watermark.png"
        install -m 0644 "$conf/plymouth/asahi-passphrase.plymouth" "$theme/"
        restorecon -R "$theme"
        plymouth-set-default-theme asahi-passphrase
        add_kernel_args rhgb quiet
        # Nothing to rebuild when every initramfs carries the theme already.
        rebuild=0
        kernels=(/usr/lib/modules/*/vmlinuz)
        [ -f "${kernels[0]}" ] || die "no installed kernels found"
        images=()
        for kernel in "${kernels[@]}"; do
            version=${kernel%/vmlinuz}
            images+=("/boot/initramfs-${version##*/}.img")
        done
        for image in "${images[@]}"; do
            lsinitrd "$image" | grep -c asahi-passphrase.plymouth > /dev/null || rebuild=1
        done
        ;;
    text)
        remove_kernel_args rhgb quiet
        rebuild=1
        ;;
    *) die "usage: boot-screen graphical|text" ;;
esac
if [ "$rebuild" = 0 ]; then
    echo "boot-screen: ${1} prompt from the next boot on"
    exit 0
fi
echo "boot-screen: rebuilding the initramfs of every installed kernel, this takes a few minutes"
dracut --force --regenerate-all
if [ "$1" = graphical ]; then
    for image in "${images[@]}"; do
        lsinitrd "$image" | grep -c asahi-passphrase.plymouth > /dev/null ||
            die "the graphical theme is missing from $image"
    done
fi
echo "boot-screen: ${1} prompt from the next boot on"
