"""Generate requirements.txt from the dependencies in a pyproject.toml.

Writes the [project] dependencies, plus any extras (-e) and dependency groups (-g) you ask
for, exactly as written (versions, extras and markers kept). {include-group = ...} entries
are followed. Dependencies with a [tool.uv.sources] entry only have their name here, so pip
would look for them on PyPI; they get a warning.
"""

import argparse
import difflib
import re
import sys
import tomllib
from pathlib import Path
from typing import cast

from common.pyproject import strings, table

NAME = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def warn(msg: str) -> None:
    print(f"warning: {msg}", file=sys.stderr)


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def group(
    groups: dict[str, object], name: str, seen: tuple[str, ...] = ()
) -> list[str]:
    if name not in groups:
        raise ValueError(f"no dependency group {name!r}")
    if name in seen:
        raise ValueError(f"dependency group {name!r} includes itself")
    items = cast(list[object], groups[name]) if isinstance(groups[name], list) else []
    reqs: list[str] = []
    for item in items:
        if isinstance(item, str):
            reqs.append(item)
        elif isinstance(include := table({"i": item}, "i").get("include-group"), str):
            reqs += group(groups, include, (*seen, name))
    return reqs


def requirements(
    data: dict[str, object], extras: list[str], groups: list[str]
) -> list[str]:
    project = table(data, "project")
    reqs = strings(project.get("dependencies"))
    optional = table(project, "optional-dependencies")
    for extra in extras:
        if extra not in optional:
            raise ValueError(f"no optional dependency group (extra) {extra!r}")
        reqs += strings(optional[extra])
    for name in groups:
        reqs += group(table(data, "dependency-groups"), name)

    sources = {norm(k) for k in table(table(table(data, "tool"), "uv"), "sources")}
    for req in reqs:
        m = NAME.match(req)
        if m and norm(m[1]) in sources:
            warn(f"{req!r}: comes from [tool.uv.sources], pip will look for it on PyPI")
    return list(dict.fromkeys(r.strip() for r in reqs))  # drop repeats, keep order


class Args(argparse.Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.project: Path = Path(".")
        self.extra: list[str] = []
        self.group: list[str] = []
        self.output: Path | None = None
        self.dry_run: bool = False


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    _ = parser.add_argument(
        "project",
        nargs="?",
        type=Path,
        default=Path("."),
        help="project directory (default: .)",
    )
    _ = parser.add_argument(
        "-e",
        "--extra",
        action="append",
        default=[],
        help="also include an extra (repeatable)",
    )
    _ = parser.add_argument(
        "-g",
        "--group",
        action="append",
        default=[],
        help="also include a dependency group (repeatable)",
    )
    _ = parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="output file (default: <project>/requirements.txt)",
    )
    _ = parser.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="show the changes (old -> new) without writing",
    )
    args = parser.parse_args(namespace=Args())

    pyproject = args.project / "pyproject.toml"
    if not pyproject.is_file():
        warn(f"no pyproject.toml in {args.project}")
        return 1
    try:
        reqs = requirements(
            tomllib.loads(pyproject.read_text()), args.extra, args.group
        )
    except ValueError as e:
        warn(str(e))
        return 1

    output = args.output or args.project / "requirements.txt"
    new = "".join(f"{r}\n" for r in ["# generated from pyproject.toml", *reqs])
    old = output.read_text() if output.exists() else ""
    if new == old:
        print(f"{output} is up to date")
        return 0
    if args.dry_run:
        diff = difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            str(output),
            str(output),
        )
        print("".join(diff), end="")
        return 0
    _ = output.write_text(new)
    print(f"wrote {len(reqs)} requirements to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
