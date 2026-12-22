from __future__ import annotations

import argparse
from pathlib import Path

from . import project
from .exports import export_model
from .model_loader import ModelLoadError, load_model


def main() -> int:
    args = parse_args()
    try:
        loaded = load_model(args.model)
        output = args.output_dir or loaded.output_dir
        exported = export_model(
            loaded.part, output, loaded.name,
            export_hook=None if args.model_only else loaded.export_hook,
            publisher=None if args.model_only else loaded.publisher,
        )
    except (ModelLoadError, project.ProjectError, OSError, RuntimeError, ValueError) as exc:
        print(f"Model export failed: {exc}")
        return 1

    print(f"Exported {loaded.name}:")
    print(f"- {exported.step}")
    print(f"- {exported.stl}")
    if exported.extra is not None:
        if (output / exported.step.stem).is_dir():
            print(f"- {output / exported.step.stem}")
        print(f"- {exported.extra}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export a build123d model file.")
    parser.add_argument(
        "--model",
        type=Path,
        help="Override the project model with an explicit Python file.",
    )
    parser.add_argument(
        "--model-only",
        action="store_true",
        help="Write just the STEP and STL, skipping project callbacks.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Override the configured output directory (default: out).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(main())
