"""Shared ezbuild123d environment and per-workspace viewer state."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path


CACHE_ROOT = Path.home() / ".cache" / "ezbuild123d"


def workspace_id(root: Path) -> str:
    """Aliases share a viewer. Same-named projects in different folders do not."""
    return hashlib.sha256(os.fsencode(os.path.normcase(root.resolve()))).hexdigest()[:16]


def workspace_cache(root: Path) -> Path:
    return CACHE_ROOT / "workspaces" / f"{root.resolve().name}-{workspace_id(root)}"
