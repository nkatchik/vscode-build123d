"""Build the project model and show it in the integrated browser."""
from __future__ import annotations

import argparse
from pathlib import Path

from .model_loader import ModelLoadError, load_model
from .project import ProjectError
from .viewer_client import ViewerError, show_model, wait_for_viewer


def main() -> int:
    args = parse_args()
    try:
        # Fail early if the browser never connected. Headless builds need no server.
        if not args.no_viewer:
            port = wait_for_viewer(args.port, args.viewer_timeout)
        loaded = load_model(args.model)
        if args.topology:
            print(loaded.part.show_topology(limit_class="Face"))
        if not args.no_viewer:
            show_model(loaded.part, loaded.name, port)
    except (ModelLoadError, ProjectError) as exc:
        print(f"Model load failed: {exc}")
        return 1
    except (ViewerError, OSError) as exc:
        print(f"Viewer unavailable: {exc}")
        return 2
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="Override the configured model file.")
    parser.add_argument("--no-viewer", action="store_true", help="Build without starting a viewer.")
    parser.add_argument("--port", type=int, help="Bind this checkout’s YACV server to this port.")
    parser.add_argument("--viewer-timeout", default=30., type=float,
                        help="Seconds to wait for the browser tab to connect.")
    parser.add_argument("--topology", action="store_true", help="Print face-level topology.")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(main())
