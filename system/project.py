"""Locate the host project from the mounted .vscode directory."""
from __future__ import annotations

from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1]
ROOT = TOOLS.parent


class ProjectError(Exception):
    """The host project's build123d task configuration is missing or invalid."""


def settings(*required: str, optional: tuple[str, ...] = ()) -> dict[str, str]:
    # Bootstrap imports the paths on the host. Read TOML only in the managed Python.
    import tomllib

    path = ROOT / "pyproject.toml"
    try:
        with path.open("rb") as stream:
            table = tomllib.load(stream).get("tool", {}).get("ezbuild123d", {})
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ProjectError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(table, dict):
        raise ProjectError(f"Expected a [tool.ezbuild123d] table in {path}.")

    result = {}
    for key in (*required, *optional):
        if key not in table and key not in required:
            continue
        value = table.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ProjectError(f"Set {key!r} in [tool.ezbuild123d] in {path}.")
        result[key] = value.strip()
    return result
