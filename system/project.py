"""Locate the host project from the mounted .vscode directory."""
from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1]
ROOT = TOOLS.parent


class ProjectError(Exception):
    """The host project's build123d task configuration is missing or invalid."""


def setting(key: str) -> str:
    # Bootstrap imports the paths on the host. Read TOML only in the managed Python.
    import tomllib

    path = ROOT / "pyproject.toml"
    try:
        with path.open("rb") as stream:
            value = tomllib.load(stream)["tool"]["ezbuild123d"][key]
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ProjectError(f"Cannot read {path}: {exc}") from exc
    except (KeyError, TypeError):
        value = None
    if not isinstance(value, str) or not value.strip():
        raise ProjectError(f"Set {key!r} in [tool.ezbuild123d] in {path}.")
    return value.strip()
