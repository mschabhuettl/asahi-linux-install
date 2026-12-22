#!/usr/bin/env bash
# Run as the user. Sets up Oh My Zsh with the plugins and the theme of the
# Arch profile. Keep normal tracking branches for omz update.
#
# Each part uses the official way of its project. Oh My Zsh has no package
# and documents its installer. zsh-autosuggestions and zsh-syntax-highlighting
# come from the Fedora repositories. Powerlevel10k has no Fedora package: its
# README names the clone into the custom themes of Oh My Zsh. One-line
# wrappers let Oh My Zsh load the packaged plugins from plugins=(...), and the
# theme from ZSH_THEME="powerlevel10k/powerlevel10k".
set -euo pipefail

# The plugins of the personal profiles replace plugins=(git) of an unchanged
# template. A .zshrc of your own stays as it is, and so does the theme.
# zsh-syntax-highlighting must come last, except for history-substring-search,
# whose README asks to load it after zsh-syntax-highlighting. Oh My Zsh ships
# both history plugins.
plugins=(
  dnf
  colored-man-pages
  command-not-found
  common-aliases
  copypath
  copyfile
  cp
  dircycle
  dirhistory
  dirpersist
  emoji
  emoji-clock
  git
  gitfast
  history
  man
  nmap
  rand-quote
  rsync
  sudo
  tmux
  web-search
  z
  zsh-autosuggestions
  zsh-syntax-highlighting
  history-substring-search
)
# These come from Fedora packages and get a one-line wrapper below. Oh My Zsh
# ships all other plugins.
packaged_plugins=(zsh-autosuggestions zsh-syntax-highlighting)

cd "$HOME"
result=0
fresh=true
if [[ -e .zshrc || -L .zshrc ]]; then
  fresh=false
fi
if [[ ! -f .oh-my-zsh/oh-my-zsh.sh || ! -e .oh-my-zsh/.git ]]; then
  if [[ -e .oh-my-zsh || -L .oh-my-zsh ]]; then
    echo 'Incomplete ~/.oh-my-zsh preserved. Move it aside before running setup again.' >&2
    exit 1
  fi
  installer=$(curl --proto '=https' --proto-redir '=https' -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)
  ZDOTDIR="$HOME" ZSH="$HOME/.oh-my-zsh" sh -c "$installer" "" --unattended --keep-zshrc
elif [[ ! -e .zshrc && ! -L .zshrc ]]; then
  # Older installs cloned the framework without creating a startup file.
  cp .oh-my-zsh/templates/zshrc.zsh-template .zshrc
fi

# Only a file that this run created, or one that still equals the template,
# is an unchanged template. A .zshrc of your own may have the same line.
unchanged=$fresh
if [[ -f .zshrc && ! -L .zshrc ]] && cmp -s .zshrc .oh-my-zsh/templates/zshrc.zsh-template; then
  unchanged=true
fi

if "$unchanged" && [[ -f .zshrc && ! -L .zshrc ]] && grep -qx 'plugins=(git)' .zshrc; then
  tmp=$(mktemp .zshrc.XXXXXX)
  trap 'rm -f -- "$tmp"' EXIT
  while IFS= read -r line || [[ -n $line ]]; do
    if [[ $line == 'plugins=(git)' ]]; then
      printf 'plugins=(\n'
      printf '  %s\n' "${plugins[@]}"
      printf ')\n'
    else
      printf '%s\n' "$line"
    fi
  done < .zshrc > "$tmp"
  chmod --reference=.zshrc "$tmp"
  mv -f -- "$tmp" .zshrc
elif "$fresh"; then
  # Finish the other steps, then fail, which stops configure-system.
  echo 'The new ~/.zshrc has no plugins=(git) line. Set the plugin list there yourself.' >&2
  result=1
fi

custom=.oh-my-zsh/custom
for plugin in "${packaged_plugins[@]}"; do
  script=/usr/share/$plugin/$plugin.zsh
  dir=$custom/plugins/$plugin
  wrapper=$dir/$plugin.plugin.zsh
  # An empty directory or a lone empty wrapper is the rest of an interrupted run.
  if [[ -d $dir && ! -L $dir && ! -s $wrapper ]] &&
      [[ -z $(find "$dir" -mindepth 1 -maxdepth 1 ! -name "$plugin.plugin.zsh" -print -quit) ]]; then
    echo "Incomplete $dir preserved. Remove it before running setup again." >&2
    exit 1
  fi
  # Leave an existing checkout of the plugin from an earlier setup in place.
  if [[ ! -e $dir && ! -L $dir ]]; then
    [[ -r $script ]] || { echo "Missing $script. Install the $plugin package." >&2; exit 1; }
    mkdir -p "$dir"
    tmp=$(mktemp "$custom/plugins/.$plugin.XXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    printf 'source %s\n' "$script" > "$tmp"
    chmod 0644 "$tmp"
    mv -f -- "$tmp" "$wrapper"
  fi
done

theme=$custom/themes/powerlevel10k
if [[ ! -e $theme && ! -L $theme ]]; then
  mkdir -p "${theme%/*}"
  theme_work=$(mktemp -d "$custom/themes/.powerlevel10k.XXXXXX")
  trap 'rm -rf -- "$theme_work"' EXIT
  git clone --depth=1 https://github.com/romkatv/powerlevel10k.git "$theme_work/clone"
  mv "$theme_work/clone" "$theme"
fi
exit "$result"
