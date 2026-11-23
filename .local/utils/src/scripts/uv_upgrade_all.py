"""Upgrade every dependency in a pyproject.toml to its latest version.

For each section (project dependencies, optional dependencies, dependency groups) this runs
`uv remove` and then `uv add` with the version constraints dropped, so uv picks the latest
versions. Extras and markers are kept. Dependencies with a URL or a [tool.uv.sources] entry
are left alone. If any uv command fails, pyproject.toml and uv.lock are restored.
Prints each version change (old -> new) at the end.
"""

import argparse
import os
import re
import shlex
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import cast

REQ = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*([^;]*?)\s*(?:;\s*(.+?))?\s*$"
)
# set by `uv run` for the utils project; they must not leak into the target project
UV_ENV = {"VIRTUAL_ENV", "PYTHONPATH"}

type Section = tuple[list[str], list[str], list[str]]  # uv flags, names, requirements
type Runner = Callable[[list[str]], bool]


def warn(msg: str) -> None:
    print(f"warning: {msg}", file=sys.stderr)


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def unpin(req: str) -> tuple[str, str] | None:
    """(name, requirement without its version), or None for URL dependencies."""
    m = REQ.match(req)
    if not m or "@" in m[3]:
        return None
    name, extras, marker = m[1], m[2] or "", m[4]
    return name, f"{name}{extras}" + (f"; {marker}" if marker else "")


def table(data: dict[str, object], key: str) -> dict[str, object]:
    value = data.get(key)
    return cast(dict[str, object], value) if isinstance(value, dict) else {}


def strings(value: object) -> list[str]:
    items = cast(list[object], value) if isinstance(value, list) else []
    return [i for i in items if isinstance(i, str)]  # skips {include-group = ...}


def sections(data: dict[str, object]) -> list[Section]:
    project = table(data, "project")
    sources = {norm(k) for k in table(table(table(data, "tool"), "uv"), "sources")}
    groups: list[tuple[list[str], list[str]]] = [
        ([], strings(project.get("dependencies")))
    ]
    groups += [
        (["--optional", k], strings(v))
        for k, v in table(project, "optional-dependencies").items()
    ]
    groups += [
        (["--group", k], strings(v))
        for k, v in table(data, "dependency-groups").items()
    ]

    result: list[Section] = []
    for flags, reqs in groups:
        # ordered set: a name can repeat with different markers
        names: dict[str, None] = {}
        new: list[str] = []
        for req in reqs:
            parsed = unpin(req)
            if parsed is None or norm(parsed[0]) in sources:
                warn(f"{req!r}: URL or [tool.uv.sources] dependency, left as is")
                continue
            names[parsed[0]] = None
            new.append(parsed[1])
        if names:
            result.append((flags, list(names), new))
    return result


def locked(project: Path) -> dict[str, str]:
    """Package versions in uv.lock, by normalized name."""
    lock = project / "uv.lock"
    if not lock.exists():
        return {}
    packages = tomllib.loads(lock.read_text()).get("package")
    items = cast(list[object], packages) if isinstance(packages, list) else []
    result: dict[str, str] = {}
    for item in items:
        if isinstance(item, dict):
            pkg = cast(dict[str, object], item)
            name, ver = pkg.get("name"), pkg.get("version")
            if isinstance(name, str) and isinstance(ver, str):
                result[norm(name)] = ver
    return result


def upgrade(project: Path, plan: list[Section], run: Runner) -> list[str] | None:
    """Runs the plan and returns "name  old -> new" lines, or None if a uv command failed.

    pyproject.toml and uv.lock are restored on failure.
    """
    lock = project / "uv.lock"
    had_lock = lock.exists()
    saved = {
        p: p.read_bytes() for p in (project / "pyproject.toml", lock) if p.exists()
    }
    before = locked(project)
    ok = False
    try:
        ok = all(
            run(["uv", "remove", "--no-sync", *flags, *names])
            and run(["uv", "add", *flags, *reqs])
            for flags, names, reqs in plan
        )
        after = locked(project)
    finally:  # also on Ctrl-C
        if not ok:
            for path, content in saved.items():
                _ = path.write_bytes(content)
            if not had_lock:
                lock.unlink(missing_ok=True)
    if not ok:
        return None
    names = dict.fromkeys(n for _, ns, _ in plan for n in ns)
    return [
        f"{n}  {before.get(norm(n), '(new)')} -> {after.get(norm(n), '?')}"
        for n in names
        if before.get(norm(n)) != after.get(norm(n))
    ]


def uv_runner(project: Path) -> Runner:
    env = {k: v for k, v in os.environ.items() if k not in UV_ENV}

    def run(cmd: list[str]) -> bool:
        print("$", shlex.join(cmd), flush=True)
        return subprocess.run(cmd, cwd=project, env=env, check=False).returncode == 0

    return run


class Args(argparse.Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.project: Path = Path(".")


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
    args = parser.parse_args(namespace=Args())

    pyproject = args.project / "pyproject.toml"
    if not pyproject.is_file():
        warn(f"no pyproject.toml in {args.project}")
        return 1
    plan = sections(tomllib.loads(pyproject.read_text()))
    if not plan:
        warn("no dependencies to upgrade")
        return 0
    changes = upgrade(args.project, plan, uv_runner(args.project))
    if changes is None:
        warn(
            "a uv command failed; pyproject.toml and uv.lock were restored, run `uv sync`"
        )
        return 1
    for change in changes:
        print(change)
    if not changes:
        print("everything is already at the latest version")
    return 0


if __name__ == "__main__":
    sys.exit(main())
