# Kernel parameters of the installed system. Sourced by configure-system.sh
# and boot-screen.sh.
#
# The parameters stand in three places that have to agree: the boot entries,
# /etc/kernel/cmdline (read when a kernel is installed) and /etc/default/grub
# (read by grub2-mkconfig).
# shellcheck shell=bash

add_kernel_args() {
    local arg
    grubby --update-kernel=ALL --args="$*"
    for arg in "$@"; do
        grep -qw -- "$arg" /etc/kernel/cmdline || sed -i "1s/\$/ $arg/" /etc/kernel/cmdline
        grep -q "^GRUB_CMDLINE_LINUX_DEFAULT=\".*\\b$arg\\b" /etc/default/grub ||
            sed -i "/^GRUB_CMDLINE_LINUX_DEFAULT=/s/\"\$/ $arg\"/" /etc/default/grub
    done
}

remove_kernel_args() {
    local arg
    grubby --update-kernel=ALL --remove-args="$*"
    for arg in "$@"; do
        sed -i "s/ $arg\\b//" /etc/kernel/cmdline
        sed -i "/^GRUB_CMDLINE_LINUX_DEFAULT=/s/ $arg\\b//" /etc/default/grub
    done
}
