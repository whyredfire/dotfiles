import tomllib
from pathlib import Path

from scripts.uv_upgrade_all import sections, unpin, upgrade

PYPROJECT = """
[project]
dependencies = [
    "requests>=2.31,<3",
    "uvicorn[standard]==0.30.0; python_version >= '3.12'",
    "mylib @ git+https://example.com/mylib",
    "local",
]

[project.optional-dependencies]
cli = ["click>=8"]

[dependency-groups]
dev = ["pytest~=8.0", "Ruff", {include-group = "lint"}]
lint = []

[tool.uv.sources]
local = { path = "../local" }
"""
LOCK = '[[package]]\nname = "requests"\nversion = "2.31.0"\n'


def test_unpin() -> None:
    assert unpin("requests>=2.31,<3") == ("requests", "requests")
    assert unpin("uvicorn[standard]==0.30; python_version >= '3.12'") == (
        "uvicorn",
        "uvicorn[standard]; python_version >= '3.12'",
    )
    assert unpin("mylib @ git+https://example.com/mylib") is None


def test_sections_skip_urls_and_sources() -> None:
    assert sections(tomllib.loads(PYPROJECT)) == [
        (
            [],
            ["requests", "uvicorn"],
            ["requests", "uvicorn[standard]; python_version >= '3.12'"],
        ),
        (["--optional", "cli"], ["click"], ["click"]),
        (["--group", "dev"], ["pytest", "Ruff"], ["pytest", "Ruff"]),
    ]


def test_upgrade_restores_files_on_failure(tmp_path: Path) -> None:
    pyproject, lock = tmp_path / "pyproject.toml", tmp_path / "uv.lock"
    _ = pyproject.write_text(PYPROJECT)
    _ = lock.write_text(LOCK)
    calls: list[list[str]] = []

    def run(cmd: list[str]) -> bool:
        calls.append(cmd)
        _ = pyproject.write_text("half done")
        return cmd[1] == "remove"  # every `uv add` fails

    assert upgrade(tmp_path, sections(tomllib.loads(PYPROJECT)), run) is None
    assert pyproject.read_text() == PYPROJECT
    assert lock.read_text() == LOCK
    assert calls == [
        ["uv", "remove", "--no-sync", "requests", "uvicorn"],
        ["uv", "add", "requests", "uvicorn[standard]; python_version >= '3.12'"],
    ]


def lock_text(**versions: str) -> str:
    return "".join(
        f'[[package]]\nname = "{n}"\nversion = "{v}"\n\n' for n, v in versions.items()
    )


def test_upgrade_reports_version_changes(tmp_path: Path) -> None:
    pyproject, lock = tmp_path / "pyproject.toml", tmp_path / "uv.lock"
    _ = pyproject.write_text(PYPROJECT)
    _ = lock.write_text(lock_text(requests="2.31.0", uvicorn="0.30.0", click="8.0.0"))

    def run(_cmd: list[str]) -> bool:
        _ = pyproject.write_text("changed")
        _ = lock.write_text(
            lock_text(
                requests="2.32.5", uvicorn="0.30.0", click="8.5.1", pytest="9.2.0"
            )
        )
        return True

    changes = upgrade(tmp_path, sections(tomllib.loads(PYPROJECT)), run)
    assert changes == [
        "requests  2.31.0 -> 2.32.5",
        "click  8.0.0 -> 8.5.1",
        "pytest  (new) -> 9.2.0",
    ]
    assert pyproject.read_text() == "changed"  # success: nothing restored
