UTILS_DIR="$HOME/stuff/dotfiles/.local/utils"

# run src/scripts/<name>.py with src/ importable (for common/)
_utils() { PYTHONPATH="$UTILS_DIR/src" uv run --project "$UTILS_DIR" -m "scripts.$1" "${@:2}"; }

# list the _utils aliases below, with each script's one-line description
utils() {
  local name cmd
  for name cmd in ${(kv)aliases}; do
    [[ $cmd == "_utils "* ]] || continue
    printf '%-6s %s\n' "$name" "$(sed -n '1s/^"""//p' "$UTILS_DIR/src/scripts/${cmd#_utils }.py")"
  done | sort
}

alias dud="_utils docker_update_digests"
alias uvup="_utils uv_upgrade_all"
alias gha="_utils gha_versions"
alias reqs="_utils requirements_txt"
alias pb="_utils bin_paste"
