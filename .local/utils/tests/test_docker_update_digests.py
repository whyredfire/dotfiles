from pathlib import Path

from scripts.docker_update_digests import REF, has_tag, is_target, unpinned, update

OLD, NEW = "sha256:" + "0" * 64, "sha256:" + "1" * 64

TEXT = f"""FROM --platform=$BUILDPLATFORM python:3.14-slim@{OLD} AS build
image: "localhost:5000/team/app:v1@{OLD}"
image: alpine@{OLD}
"""


def test_finds_refs() -> None:
    found = [m["image"] for m in REF.finditer(TEXT)]
    assert found == ["python:3.14-slim", "localhost:5000/team/app:v1", "alpine"]
    assert [has_tag(i) for i in found] == [True, True, False]


def test_update_only_changed_digests() -> None:
    new_text, changes = update(
        TEXT, {"python:3.14-slim": NEW, "localhost:5000/team/app:v1": OLD}
    )
    assert f"python:3.14-slim@{NEW} AS build" in new_text
    assert f'app:v1@{OLD}"' in new_text
    assert f"alpine@{OLD}" in new_text
    assert len(changes) == 1


def test_is_target() -> None:
    names = [
        "Dockerfile",
        "Dockerfile.dev",
        "api.dockerfile",
        "compose.yaml",
        "deploy.yml",
    ]
    assert all(is_target(Path(n)) for n in names)
    assert not is_target(Path("main.py"))


PIN_TEXT = f"""ARG PY=3.14
FROM --platform=$BUILDPLATFORM python:3.14-slim AS build
FROM build AS test
FROM python:${{PY}}-slim
FROM scratch
FROM alpine:3.20@{OLD}
services:
  web:
    image: "nginx"  # comment
  app:
    image: {{{{ .Values.image }}}}
containers:
  - image: ghcr.io/org/app:v1
"""


def test_unpinned_skips_stages_vars_templates_and_pinned() -> None:
    assert unpinned(PIN_TEXT) == {"python:3.14-slim", "nginx", "ghcr.io/org/app:v1"}


def test_pin() -> None:
    digests: dict[str, str | None] = {
        "python:3.14-slim": NEW,
        "nginx:latest": NEW,
        "ghcr.io/org/app:v1": None,
        "alpine:3.20": NEW,
    }
    new_text, changes = update(PIN_TEXT, digests, pin=True)
    assert f"FROM --platform=$BUILDPLATFORM python:3.14-slim@{NEW} AS build" in new_text
    assert f'image: "nginx:latest@{NEW}"  # comment' in new_text
    assert f"alpine:3.20@{NEW}" in new_text
    assert "  - image: ghcr.io/org/app:v1\n" in new_text  # failed lookup left alone
    assert "FROM build AS test" in new_text
    assert len(changes) == 3
    assert update(PIN_TEXT, digests)[0].count(NEW) == 1  # no --pin: only the pinned ref
