"""Shared ezbuild123d environment and checkout-specific editor state."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path


CACHE_ROOT = Path.home() / ".cache" / "ezbuild123d"


def workspace_cache(root: Path) -> Path:
    # Keep editor selection local even when checkouts have the same name.
    path = root.resolve()
    key = hashlib.sha256(os.fsencode(os.path.normcase(path))).hexdigest()[:16]
    return CACHE_ROOT / "workspaces" / f"{path.name}-{key}"
