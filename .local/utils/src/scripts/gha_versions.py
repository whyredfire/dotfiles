"""Check GitHub Actions in workflow files for newer versions, and optionally update or pin them.

With no paths, checks .github/workflows/*.yml|yaml in the current directory.
Versions are compared at the precision you use: @v4 is current while v4.x is the latest
release, @v4.1.0 is not once v4.1.1 exists. Pinned refs (@<sha> # v4.1.0) are compared by
their version comment.

Check mode exits 1 when something is outdated. With --update/--pin, every change is printed
as old -> new; add --dry-run to only print them.
"""

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

USES = re.compile(
    r"""^(?P<pre>\s*(?:-\s*)?uses:\s*["']?)(?P<action>[\w.-]+/[\w.-]+)(?P<path>/[^@\s"']*)?"""
    + r"""@(?P<ref>[^\s"'#]+)(?P<quote>["']?)(?P<comment>[ \t]*#[ \t]*(?P<ver>\S*)(?P<rest>.*))?$""",
    re.MULTILINE,
)
VERSION = re.compile(r"^v?(\d+(?:\.\d+)*)$")
SHA = re.compile(r"^[0-9a-f]{40}$")

type Refs = dict[str, str]  # tag or branch name -> commit sha


def warn(msg: str) -> None:
    print(f"warning: {msg}", file=sys.stderr)


def version(ref: str | None) -> tuple[int, ...] | None:
    m = VERSION.match(ref or "")
    return tuple(map(int, m[1].split("."))) if m else None


def ls_remote(action: str) -> Refs | None:
    result = subprocess.run(
        ["git", "ls-remote", "--heads", "--tags", f"https://github.com/{action}.git"],
        capture_output=True,
        text=True,
        check=False,
        env={
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
        },  # fail instead of asking for a login
    )
    if result.returncode != 0:
        warn(f"{action}: {result.stderr.strip()}")
        return None
    refs: Refs = {}
    for line in result.stdout.splitlines():
        sha, name = line.split("\t")
        name = name.removeprefix("refs/heads/").removeprefix("refs/tags/")
        if name.endswith("^{}"):
            refs[name[:-3]] = sha  # annotated tag: the commit it points to
        else:
            _ = refs.setdefault(name, sha)
    return refs


def newer(current: str, refs: Refs) -> str | None:
    """The latest release at current's precision (v4 -> v5), if it is newer than current."""
    cur = version(current)
    tags = [t for t in refs if version(t)]
    if not cur or not tags:
        return None
    top = max(tags, key=lambda t: version(t) or ())
    latest = version(top) or ()
    if latest[: len(cur)] <= cur:
        return None
    short = ("v" if current.startswith("v") else "") + ".".join(
        map(str, latest[: len(cur)])
    )
    return short if short in refs else top


def process(
    text: str, remotes: Mapping[str, Refs | None], update: bool, pin: bool
) -> tuple[str, list[str], list[str], int]:
    """Returns the new text, a status line per action, the changes, and how many are outdated."""
    report: list[str] = []
    changes: list[str] = []
    outdated = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal outdated
        refs = remotes.get(m["action"])
        if refs is None:
            return m[0]
        line = text.count("\n", 0, m.start()) + 1
        name = f"{m['action']}{m['path'] or ''}"
        pinned = bool(SHA.match(m["ref"]))
        if pinned:  # the version (or branch) is in the comment
            current = m["ver"] if version(m["ver"]) or m["ver"] in refs else None
        else:
            current = m["ref"]

        new = newer(current, refs) if current else None
        if current is None:
            status = "pinned without a version comment"
        elif new:
            status, outdated = f"outdated -> {new}", outdated + 1
        elif version(current):
            status = "up to date"
        else:
            status = "not a version tag"
        report.append(f"{line}: {name}@{current or m['ref'][:12]}  {status}")

        want = new if update and new else current
        if want is None or (want == current and (pinned or not pin)):
            return m[0]  # pinned lines only change on --update
        if not (pinned or pin):
            new_ref = want
            out = f"{m['pre']}{name}@{want}{m['quote']}{m['comment'] or ''}"
        else:
            sha = refs.get(want)
            if sha is None:
                warn(f"{name}@{want}: ref not found, left as is")
                return m[0]
            extra = (
                (m["rest"] if version(m["ver"]) else f" {m['comment'].strip()}")
                if m["comment"]
                else ""
            )
            new_ref = f"{sha[:12]} # {want}"
            out = f"{m['pre']}{name}@{sha}{m['quote']} # {want}{extra}"
        old_ref = f"{m['ref'][:12]} # {current}" if pinned else m["ref"]
        changes.append(f"{line}: {name}  {old_ref} -> {new_ref}")
        return out

    return USES.sub(repl, text), report, changes, outdated


def workflow_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files += sorted([*path.glob("*.yml"), *path.glob("*.yaml")])
        elif path.is_file():
            files.append(path)
        else:
            warn(f"{path}: not found")
    return files


class Args(argparse.Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.paths: list[Path] = []
        self.update: bool = False
        self.pin: bool = False
        self.dry_run: bool = False


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    _ = parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[Path(".github/workflows")],
        help="workflow files or directories (default: .github/workflows)",
    )
    _ = parser.add_argument(
        "-u",
        "--update",
        action="store_true",
        help="update outdated actions to the latest version",
    )
    _ = parser.add_argument(
        "-p",
        "--pin",
        action="store_true",
        help="pin actions to commit SHAs with a # version comment",
    )
    _ = parser.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="with -u/-p: show the changes without writing them",
    )
    args = parser.parse_args(namespace=Args())

    texts = {f: f.read_text() for f in workflow_files(args.paths)}
    actions = sorted({m["action"] for t in texts.values() for m in USES.finditer(t)})
    if not actions:
        warn("no actions found")
        return 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        remotes = dict(zip(actions, pool.map(ls_remote, actions)))

    writing = args.update or args.pin
    outdated = 0
    for file, text in texts.items():
        new_text, report, changes, count = process(text, remotes, args.update, args.pin)
        outdated += count
        for line in changes if writing else report:
            print(f"{file}:{line}")
        if writing and changes and not args.dry_run:
            _ = file.write_text(new_text)

    failed = None in remotes.values()
    if writing:
        return 1 if failed else 0
    return 1 if failed or outdated else 0


if __name__ == "__main__":
    sys.exit(main())
