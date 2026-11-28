"""Publish a file (or stdin) to https://bin.whyredfire.dev and print its link.

Only the link goes to stdout, so `pb file | pbcopy` copies it. In a browser, add an extension
to the link (<link>.py) for syntax highlighting, or /raw for plain text.
Note: content that is just a URL is turned into a short link instead of a paste.
"""

import argparse
import subprocess
import sys
from pathlib import Path

BIN = "https://bin.whyredfire.dev/"


def warn(msg: str) -> None:
    print(f"warning: {msg}", file=sys.stderr)


def expiry(value: str) -> str:
    if value == "never" or (value.isdigit() and int(value) > 0):
        return value
    raise argparse.ArgumentTypeError("must be a positive number of seconds or 'never'")


def curl_cmd(expires: str | None) -> list[str]:
    # the content goes in on stdin (file=@-), so odd file names can't break curl's -F parsing
    cmd = ["curl", "-sS", "--fail-with-body", "-F", "file=@-"]
    if expires:
        cmd += ["--form-string", f"expires_in={expires}"]
    return [*cmd, BIN]


class Args(argparse.Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.file: str = "-"
        self.expires: str | None = None


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    _ = parser.add_argument(
        "file", nargs="?", default="-", help="file to publish (default: stdin)"
    )
    _ = parser.add_argument(
        "-e",
        "--expires",
        type=expiry,
        help="expire after this many seconds, or 'never' (default: the server's)",
    )
    args = parser.parse_args(namespace=Args())

    if args.file == "-":
        if sys.stdin.isatty():
            warn("nothing to publish: give a file or pipe something in")
            return 1
        data = sys.stdin.buffer.read()
    else:
        try:
            data = Path(args.file).read_bytes()
        except OSError as e:
            warn(f"{args.file}: {e.strerror}")
            return 1
    if not data:
        warn("nothing to publish: the input is empty")
        return 1

    result = subprocess.run(
        curl_cmd(args.expires), input=data, capture_output=True, check=False
    )
    if result.returncode != 0:
        detail = (result.stdout + result.stderr).decode(errors="replace").strip()
        warn(f"upload failed: {detail}")
        return 1
    print(result.stdout.decode().strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
