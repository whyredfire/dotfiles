UTILS_DIR="$HOME/stuff/dotfiles/.local/utils"

# run src/scripts/<name>.py with src/ importable (for common/)
_utils() { PYTHONPATH="$UTILS_DIR/src" uv run --project "$UTILS_DIR" -m "scripts.$1" "${@:2}"; }

alias dud="_utils docker_update_digests"
alias uvup="_utils uv_upgrade_all"
alias gha="_utils gha_versions"
alias reqs="_utils requirements_txt"
