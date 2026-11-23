import tomllib

import pytest

from scripts.requirements_txt import requirements

PYPROJECT = tomllib.loads("""
[project]
dependencies = ["requests>=2.31,<3", "uvicorn[standard]; python_version >= '3.12'", "local"]

[project.optional-dependencies]
cli = ["click>=8", "requests>=2.31,<3"]

[dependency-groups]
dev = ["pytest>=8", {include-group = "lint"}]
lint = ["ruff"]
loop = [{include-group = "loop"}]

[tool.uv.sources]
local = { path = "../local" }
""")


def test_dependencies_as_written() -> None:
    assert requirements(PYPROJECT, [], []) == [
        "requests>=2.31,<3",
        "uvicorn[standard]; python_version >= '3.12'",
        "local",
    ]


def test_extras_and_groups_follow_includes_and_drop_repeats() -> None:
    assert requirements(PYPROJECT, ["cli"], ["dev"])[3:] == [
        "click>=8",
        "pytest>=8",
        "ruff",
    ]


def test_unknown_or_cyclic_groups_fail() -> None:
    for extras, groups in ([["nope"], []], [[], ["nope"]], [[], ["loop"]]):
        with pytest.raises(ValueError):
            _ = requirements(PYPROJECT, extras, groups)
