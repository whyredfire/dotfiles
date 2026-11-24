# dotfiles

My macOS dotfiles: zsh (oh-my-zsh + powerlevel10k), git, neovim, tmux, ghostty, zed and a few
other tools.

Files are laid out the way they sit in `$HOME`, so `.config/nvim` here is `~/.config/nvim`.
Copy or symlink whatever you need into place.

## Try it in Docker

The Dockerfile builds an Alpine image with the zsh, tmux and neovim setup, plugins included:

```sh
docker build -t dotfiles .
docker run -it --rm dotfiles
```

## Utility scripts

`.local/utils` holds small Python scripts for everyday chores. It's a [uv](https://docs.astral.sh/uv/)
project, and the scripts run through aliases defined in `.oh-my-zsh/custom/utils.zsh`.

```sh
utils         # list the commands
<command> -h  # help for one of them
```

To add one:

1. Write `src/scripts/<name>.py` and start it with a one-line docstring (`utils` shows that line).
2. Add `alias <cmd>="_utils <name>"` to `utils.zsh`.
3. Add tests in `tests/`.

Code shared by more than one script goes in `src/common/`. To check everything, run this from
`.local/utils`:

```sh
uv run ruff check && uv run ruff format --check && uv run basedpyright && uv run pytest
```

## License

[MIT](LICENSE)
