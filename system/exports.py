from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from typing import Any

from build123d import export_step, export_stl

# Max deviation of the mesh from the true surface (mm) and between
# adjacent facet normals (rad). build123d defaults are 0.001 / 0.1.
STL_TOLERANCE = 0.0005
STL_ANGULAR_TOLERANCE = 0.05


@dataclass(frozen=True)
class ExportedFiles:
    step: Path
    stl: Path
    extra: Path | None = None


def _install_pair(step, stl, output_dir, export_hook, part):
    """Restore both outputs if a replacement or the optional extra export fails."""
    work = step.parent
    if export_hook:
        # Keep the hook's promised temporary STEP separate from the live model.
        (work / "hook").mkdir()
        hook_step = copy2(step, work / "hook" / step.name)
    installed = []
    try:
        for source in (step, stl):
            target = output_dir / source.name
            if target.is_symlink():
                raise ValueError(f"Refusing to replace a symlink: {target}")
            backup = copy2(target, work / ("old-" + source.name)) if target.exists() else None
            source.replace(target)
            installed.append((target, backup))
        if export_hook:
            return export_hook(output_dir / step.stem, hook_step, part)
    except BaseException:
        for target, backup in reversed(installed):
            if backup is None:
                target.unlink(missing_ok=True)
            else:
                backup.replace(target)
        raise


def export_model(
    part: Any,
    output_dir: Path,
    name: str,
    *,
    export_hook: Callable[[Path, Path, Any], Path | None] | None = None,
    publisher: Callable[[Path, Path, Path, Any], Path | None] | None = None,
) -> ExportedFiles:
    if publisher and export_hook:
        raise ValueError("Choose either publish or export, not both.")
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = _file_stem(name)

    # build123d can report a failed write by returning False. Keep the last
    # usable pair intact and pass the fresh STEP to the project hook.
    with TemporaryDirectory(dir=output_dir, prefix=".export-") as work:
        step = Path(work) / f"{stem}.step"
        stl = Path(work) / f"{stem}.stl"
        if not export_step(part, step):
            raise RuntimeError(f"Could not export {step.name}")
        if not export_stl(
            part,
            stl,
            tolerance=STL_TOLERANCE,
            angular_tolerance=STL_ANGULAR_TOLERANCE,
        ):
            raise RuntimeError(f"Could not export {stl.name}")

        if publisher:
            # A project with its own release transaction needs both staged
            # files before committing any output. Never swap again afterwards.
            extra = publisher(output_dir / stem, step, stl, part)
        else:
            extra = _install_pair(step, stl, output_dir, export_hook, part)
        return ExportedFiles(output_dir / step.name, output_dir / stl.name, extra)


def _file_stem(name: str) -> str:
    stem = "".join(char if char.isalnum() or char in ("-", "_") else "_" for char in name)
    return stem.strip("_") or "model"
