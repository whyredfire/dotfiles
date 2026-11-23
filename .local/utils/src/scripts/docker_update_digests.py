"""Update pinned image digests (image:tag@sha256:...) to the tag's current digest.

With no paths, scans the current directory for Dockerfiles, compose files and k8s manifests.
"""

import argparse
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REF = re.compile(
    r"(?<![\w.\-/:@])(?P<image>[\w.\-/:]+)@(?P<digest>sha256:[0-9a-f]{64})"
)
# unpinned refs: Dockerfile FROM lines and YAML image: keys (no @digest, no ${VARS}, no templates)
FROM = re.compile(
    r"^(\s*FROM\s+(?:--\S+\s+)*)([\w.\-/:]+)(?=\s|$)", re.MULTILINE | re.IGNORECASE
)
IMAGE_KEY = re.compile(
    r"""^(\s*-?\s*image:\s*["']?)([\w.\-/:]+)(?=["']?\s*(?:#|$))""", re.MULTILINE
)
STAGE = re.compile(r"^\s*FROM\s+.*\s+AS\s+(\S+)", re.MULTILINE | re.IGNORECASE)
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", ".terraform", "vendor"}


def is_target(path: Path) -> bool:
    name = path.name
    return name.startswith(("Dockerfile", "Containerfile")) or name.endswith(
        (".dockerfile", ".yml", ".yaml")
    )


def find_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_file():
            files.append(path)  # explicit files are scanned whatever their name
            continue
        for root, dirs, names in os.walk(path):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            files += [p for n in names if is_target(p := Path(root, n))]
    return files


def has_tag(image: str) -> bool:
    # a ':' before the last '/' is a registry port
    return ":" in image.rsplit("/", 1)[-1]


def with_tag(image: str) -> str:
    return image if has_tag(image) else f"{image}:latest"


def unpinned(text: str) -> set[str]:
    skip = {m[1].lower() for m in STAGE.finditer(text)} | {"scratch"}
    return {
        m[2]
        for p in (FROM, IMAGE_KEY)
        for m in p.finditer(text)
        if m[2].lower() not in skip
    }


def latest_digest(image: str) -> str | None:
    result = subprocess.run(
        [
            "docker",
            "buildx",
            "imagetools",
            "inspect",
            image,
            "--format",
            "{{.Manifest.Digest}}",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"warning: {image}: {result.stderr.strip()}", file=sys.stderr)
        return None
    return result.stdout.strip()


def update(
    text: str, digests: dict[str, str | None], pin: bool = False
) -> tuple[str, list[str]]:
    changes: list[str] = []
    to_pin = unpinned(text) if pin else set[str]()

    def pin_repl(m: re.Match[str]) -> str:
        image = with_tag(m[2])
        new = digests.get(image) if m[2] in to_pin else None
        if not new:
            return m[0]
        changes.append(f"{image}  pinned -> {new[7:19]}")
        return f"{m[1]}{image}@{new}"

    def repl(m: re.Match[str]) -> str:
        new = digests.get(m["image"])
        if not new or new == m["digest"]:
            return m[0]
        changes.append(f"{m['image']}  {m['digest'][7:19]} -> {new[7:19]}")
        return f"{m['image']}@{new}"

    text = REF.sub(repl, text)
    if pin:
        text = IMAGE_KEY.sub(pin_repl, FROM.sub(pin_repl, text))
    return text, changes


class Args(argparse.Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.paths: list[Path] = []
        self.dry_run: bool = False
        self.pin: bool = False


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    _ = parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[Path(".")],
        help="files or directories (default: .)",
    )
    _ = parser.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="show changes without writing files",
    )
    _ = parser.add_argument(
        "-p",
        "--pin",
        action="store_true",
        help="also pin images that have no digest (untagged ones become :latest)",
    )
    args = parser.parse_args(namespace=Args())

    texts = {f: f.read_text() for f in find_files(args.paths)}
    images = {m["image"] for text in texts.values() for m in REF.finditer(text)}
    for image in sorted(i for i in images if not has_tag(i)):
        print(f"warning: {image}: no tag to follow, skipped", file=sys.stderr)
    images = set(filter(has_tag, images))
    if args.pin:
        images |= {with_tag(i) for text in texts.values() for i in unpinned(text)}
    images = sorted(images)

    with ThreadPoolExecutor(max_workers=8) as pool:
        digests = dict(zip(images, pool.map(latest_digest, images)))

    for file, text in texts.items():
        new_text, changes = update(text, digests, args.pin)
        for change in changes:
            print(f"{file}: {change}")
        if changes and not args.dry_run:
            _ = file.write_text(new_text)

    if not images:
        print("no images to update found", file=sys.stderr)
    return 1 if None in digests.values() else 0


if __name__ == "__main__":
    sys.exit(main())
