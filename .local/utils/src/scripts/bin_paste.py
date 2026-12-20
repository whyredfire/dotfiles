"""Publish a file (or stdin) to https://bin.whyredfire.dev and print its link.

Only the link goes to stdout, so `pb file | pbcopy` copies it. In a browser, add an extension
to the link (<link>.py) to change syntax highlighting, or put /raw/ before the id for plain text.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

BIN = "https://bin.whyredfire.dev"


def warn(msg: str) -> None:
    print(f"warning: {msg}", file=sys.stderr)


def expiry(value: str) -> int:
    if value.isdigit() and int(value) > 0:
        return int(value)
    raise argparse.ArgumentTypeError("must be a positive number of seconds")


def payload(text: str, extension: str | None, expires: int | None) -> bytes:
    # wastebin's JSON API; a missing "expires" means the paste never expires
    entry: dict[str, str | int] = {"text": text}
    if extension:
        entry["extension"] = extension
    if expires:
        entry["expires"] = expires
    return json.dumps(entry).encode()


class Args(argparse.Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.file: str = "-"
        self.expires: int | None = None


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
        help="expire after this many seconds (default: never)",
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
    try:
        text = data.decode()
    except UnicodeDecodeError:
        warn("only text can be published: the input is not valid UTF-8")
        return 1
    # let a file's suffix pick the highlighting; otherwise the server guesses
    extension = Path(args.file).suffix.lstrip(".") if args.file != "-" else None

    req = urllib.request.Request(
        f"{BIN}/",
        data=payload(text, extension, args.expires),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # pyright: ignore[reportAny]
            reply: dict[str, str] = json.loads(resp.read())  # pyright: ignore[reportAny]
            path = reply["path"]
    except urllib.error.HTTPError as e:
        warn(f"upload failed: {e.code} {e.read().decode(errors='replace').strip()}")
        return 1
    except urllib.error.URLError as e:
        warn(f"upload failed: {e.reason}")
        return 1
    print(BIN + path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
