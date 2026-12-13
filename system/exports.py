from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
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
    archive: Path | None = None


def export_model(
    part: Any,
    output_dir: Path,
    name: str,
    *,
    print_export: Callable[[Path, Path, Any], Path] | None = None,
) -> ExportedFiles:
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = _file_stem(name)

    # build123d can report a failed write by returning False. Keep the last
    # usable pair intact and never let a print pack pick up an earlier STEP.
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

        archive = print_export(output_dir / stem, step, part) if print_export else None
        return ExportedFiles(
            step=step.replace(output_dir / step.name),
            stl=stl.replace(output_dir / stl.name),
            archive=archive,
        )


def _file_stem(name: str) -> str:
    stem = "".join(char if char.isalnum() or char in ("-", "_") else "_" for char in name)
    return stem.strip("_") or "model"
