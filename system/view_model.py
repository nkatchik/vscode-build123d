from __future__ import annotations

import argparse
from pathlib import Path

from .model_loader import ModelLoadError, load_model
from .ocp_viewer import ViewerError, show_in_ocp_viewer, wait_for_ocp_viewer
from .project import ProjectError


def main() -> int:
    args = parse_args()
    viewer_port = args.port

    # Check the viewer before spending time building a large assembly.
    if not args.no_viewer:
        try:
            viewer_port = wait_for_ocp_viewer(args.port, args.viewer_timeout)
        except ViewerError as exc:
            print(exc)
            if exc.__cause__ is not None:
                print(f"{type(exc.__cause__).__name__}: {exc.__cause__}")
            return 2

    try:
        loaded = load_model(args.model)
    except (ModelLoadError, ProjectError) as exc:
        print(f"Model load failed: {exc}")
        return 1

    if args.topology:
        print()
        print(loaded.part.show_topology(limit_class="Face"))

    if args.no_viewer:
        return 0

    try:
        show_in_ocp_viewer(loaded.part, loaded.name, viewer_port)
    except ViewerError as exc:
        print(exc)
        if exc.__cause__ is not None:
            print(f"{type(exc.__cause__).__name__}: {exc.__cause__}")
        return 2

    print(f"Requested OCP CAD Viewer update for {loaded.name}.")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="View a build123d model file.")
    parser.add_argument(
        "--model",
        type=Path,
        help="Override the project model with an explicit Python file.",
    )
    parser.add_argument("--no-viewer", action="store_true", help="Skip OCP CAD Viewer.")
    parser.add_argument("--port", default=3939, type=int, help="OCP CAD Viewer websocket port.")
    parser.add_argument(
        "--viewer-timeout",
        default=10.0,
        type=float,
        help="Seconds to wait for VS Code's OCP CAD Viewer command to open the viewer.",
    )
    parser.add_argument("--topology", action="store_true", help="Print face-level topology.")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(main())
