#!/bin/bash
# Offline runs with a temporary home and stand-ins for the two downloads.
# Partial directories are preserved: the run stops and names them.
set -euo pipefail

repo=$(realpath "$(dirname "$0")/..")
work=$(mktemp -d)
trap 'rm -rf "${work:?}"' EXIT
mkdir -p "$work/bin" "$work/home" "$work/share"
export HOME=$work/home CALLS=$work/calls
export PATH=$work/bin:$PATH
for plugin in zsh-autosuggestions zsh-syntax-highlighting; do
    mkdir "$work/share/$plugin"
    touch "$work/share/$plugin/$plugin.zsh"
done
# Use fixture packages without needing packages installed on the host.
sed "s|script=/usr/share/|script=$work/share/|" "$repo/configure/setup-zsh.sh" > "$work/setup-zsh.sh"
cat > "$work/bin/curl" <<'STUB'
#!/bin/bash
echo curl >> "$CALLS"
cat <<'INSTALLER'
test ! -e "$ZSH" || exit 1
mkdir -p "$ZSH/.git" "$ZSH/templates"
touch "$ZSH/oh-my-zsh.sh"
printf 'plugins=(git)\n' > "$ZSH/templates/zshrc.zsh-template"
test -e "$HOME/.zshrc" || cp "$ZSH/templates/zshrc.zsh-template" "$HOME/.zshrc"
INSTALLER
STUB
cat > "$work/bin/git" <<'STUB'
#!/bin/bash
set -eu
test "$1" = clone
test "$3" = https://github.com/romkatv/powerlevel10k.git
echo git >> "$CALLS"
test ! -e "$4"
mkdir -p "$4/.git"
if [ "${FAIL_CLONE:-0}" = 1 ]; then
    touch "$4/partial"
    exit 1
fi
touch "$4/powerlevel10k.zsh-theme"
STUB
chmod +x "$work/bin/"*

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

run() {
    bash "$work/setup-zsh.sh"
}

custom=$HOME/.oh-my-zsh/custom
theme=$custom/themes/powerlevel10k
run
for plugin in zsh-autosuggestions zsh-syntax-highlighting; do
    grep -qx "source $work/share/$plugin/$plugin.zsh" "$custom/plugins/$plugin/$plugin.plugin.zsh" ||
        fail "fresh run: missing plugin wrapper"
    grep -qx "  $plugin" "$HOME/.zshrc" || fail "fresh run: missing plugin in .zshrc"
done
[ -f "$theme/powerlevel10k.zsh-theme" ] || fail "fresh run: missing theme"
cp -a "$HOME" "$work/before"
cp "$CALLS" "$work/calls.before"
run
diff -r "$work/before" "$HOME"
cmp "$work/calls.before" "$CALLS"

# An existing framework must recreate a missing startup file without downloading.
rm "$HOME/.zshrc"
run
diff -r "$work/before" "$HOME"
cmp "$work/calls.before" "$CALLS"

plugin=$custom/plugins/zsh-autosuggestions
# The rest of an interrupted run stops the next one and stays as it is.
rm "$plugin/zsh-autosuggestions.plugin.zsh"
if run; then fail "empty plugin directory was accepted"; fi
[ -d "$plugin" ] && [ ! -e "$plugin/zsh-autosuggestions.plugin.zsh" ] || fail "empty plugin directory was changed"
rmdir "$plugin"
run
[ -s "$plugin/zsh-autosuggestions.plugin.zsh" ] || fail "no wrapper after the directory was removed"
mkdir "$theme.tmp"
touch "$theme.tmp/partial"
run
[ -f "$theme.tmp/partial" ] || fail "unknown theme temporary directory was removed"
rm -rf "$theme.tmp"
diff -r "$work/before" "$HOME"
cmp "$work/calls.before" "$CALLS"

: > "$plugin/zsh-autosuggestions.plugin.zsh"
if run; then fail "empty wrapper was accepted"; fi
[ -f "$plugin/zsh-autosuggestions.plugin.zsh" ] && [ ! -s "$plugin/zsh-autosuggestions.plugin.zsh" ] ||
    fail "empty wrapper was changed"
rm -r "${plugin:?}"
# Interrupt the atomic rename: the final wrapper must remain absent.
cat > "$work/bin/mv" <<'STUB'
#!/bin/bash
case "${*: -1}" in
  *.plugin.zsh) exit 1 ;;
esac
exec /bin/mv "$@"
STUB
chmod +x "$work/bin/mv"
if run; then fail "failed wrapper rename was accepted"; fi
[ ! -e "$plugin/zsh-autosuggestions.plugin.zsh" ] || fail "partial wrapper reached its final name"
rm "$work/bin/mv"
if run; then fail "directory of the failed wrapper was accepted"; fi
rmdir "$plugin"
run
[ -s "$plugin/zsh-autosuggestions.plugin.zsh" ] || fail "no wrapper after the directory was removed"

# A real checkout from an earlier setup must stay untouched.
rm "$plugin/zsh-autosuggestions.plugin.zsh"
mkdir "$plugin/.git"
echo own > "$plugin/own"
run
[ ! -e "$plugin/zsh-autosuggestions.plugin.zsh" ] && [ "$(cat "$plugin/own")" = own ] ||
    fail "existing plugin checkout changed"

rm -rf "$theme"
if FAIL_CLONE=1 run; then
    fail "failed clone was accepted"
fi
[ ! -e "$theme" ] || fail "failed clone reached the final name"
run
[ -f "$theme/powerlevel10k.zsh-theme" ] && [ ! -e "$theme/partial" ] && [ ! -e "$theme.tmp" ] ||
    fail "interrupted clone was not replaced"
# Neither kind of incomplete framework may be removed or handed to the installer.
for missing in oh-my-zsh.sh .git; do
    mv "$HOME/.oh-my-zsh" "$work/complete"
    mkdir -p "$HOME/.oh-my-zsh/custom/plugins/own"
    echo keep > "$HOME/.oh-my-zsh/custom/plugins/own/data"
    if [ "$missing" = .git ]; then touch "$HOME/.oh-my-zsh/oh-my-zsh.sh"; fi
    cp -a "$HOME/.oh-my-zsh" "$work/incomplete"
    cp "$CALLS" "$work/calls.before"
    if run; then fail "incomplete framework was accepted"; fi
    diff -r "$work/incomplete" "$HOME/.oh-my-zsh"
    cmp "$work/calls.before" "$CALLS"
    rm -rf "$HOME/.oh-my-zsh" "$work/incomplete"
    mv "$work/complete" "$HOME/.oh-my-zsh"
done
echo "PASS: fresh setup, unchanged rerun, atomic wrappers, preserved incomplete directories and interrupted clones"
