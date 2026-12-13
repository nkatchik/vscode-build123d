from __future__ import annotations

import argparse
from pathlib import Path

from .exports import export_model
from .model_loader import ModelLoadError, load_model
from .project import ProjectError


def main() -> int:
    args = parse_args()

    try:
        loaded = load_model(args.model)
        exported = export_model(
            loaded.part, args.output_dir, loaded.name,
            print_export=loaded.export_print_files if args.print_files else None,
        )
    except (ModelLoadError, ProjectError, OSError, RuntimeError, ValueError) as exc:
        print(f"Model export failed: {exc}")
        return 1

    print(f"Exported {loaded.name}:")
    print(f"- {exported.step}")
    print(f"- {exported.stl}")
    if exported.archive is not None:
        print(f"- {args.output_dir / exported.step.stem}")
        print(f"- {exported.archive}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export a build123d model file.")
    parser.add_argument(
        "--model",
        type=Path,
        help="Override the project model with an explicit Python file.",
    )
    parser.add_argument(
        "--print-files",
        action="store_true",
        help="Also export print-ready parts and plates when the model provides them.",
    )
    parser.add_argument(
        "--output-dir",
        default=Path("out"),
        type=Path,
        help="Directory for exported files.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(main())
