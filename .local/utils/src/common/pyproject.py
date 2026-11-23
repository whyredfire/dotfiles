"""Typed access to parsed TOML (tomllib gives back Any)."""

from typing import cast


def table(data: dict[str, object], key: str) -> dict[str, object]:
    value = data.get(key)
    return cast(dict[str, object], value) if isinstance(value, dict) else {}


def strings(value: object) -> list[str]:
    items = cast(list[object], value) if isinstance(value, list) else []
    return [i for i in items if isinstance(i, str)]  # skips {include-group = ...}
