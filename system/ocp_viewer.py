from __future__ import annotations

import http.client
import json
import time
from pathlib import Path
from typing import Any


class ViewerError(RuntimeError):
    pass


def wait_for_ocp_viewer(port: int, timeout: float) -> int:
    try:
        from ocp_vscode.comms import port_check
    except ImportError as exc:
        raise ViewerError(
            'OCP CAD Viewer bridge unavailable. Run python3 .vscode/system/bootstrap_env.py --force.'
        ) from exc

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        active_port = _active_vscode_viewer_port(port_check)
        if active_port is not None:
            return active_port

        if port_check(port) and not _looks_like_standalone_viewer(port):
            return port

        time.sleep(0.25)

    raise ViewerError(
        f"OCP CAD Viewer is not listening on 127.0.0.1:{port}. "
        "In Extensions, enable Python and OCP CAD Viewer for this workspace. "
        "Then run OCP CAD Viewer: Open viewer and retry View."
    )


def show_in_ocp_viewer(part: Any, name: str, port: int) -> None:
    try:
        from ocp_vscode import Camera, set_port, show
    except ImportError as exc:
        raise ViewerError(
            'OCP CAD Viewer bridge unavailable. Run python3 .vscode/system/bootstrap_env.py --force.'
        ) from exc

    try:
        set_port(port)
        show(
            part,
            names=[name],
            port=port,
            axes=True,
            grid=True,
            reset_camera=Camera.KEEP,
        )
    except Exception as exc:
        raise ViewerError(
            "Could not send the model to OCP CAD Viewer. "
            "Make sure the viewer page or VS Code pane is open and rerun the task."
        ) from exc


def _active_vscode_viewer_port(port_check) -> int | None:
    state_path = Path.home() / ".ocpvscode"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None

    active_ports = []
    for port in state.get("services", {}):
        try:
            port_number = int(port)
        except (TypeError, ValueError):
            continue

        if port_check(port_number) and not _looks_like_standalone_viewer(port_number):
            active_ports.append(port_number)

    if not active_ports:
        return None

    return max(active_ports)


def _looks_like_standalone_viewer(port: int) -> bool:
    connection = None
    try:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=0.2)
        connection.request("GET", "/viewer")
        response = connection.getresponse()
        body = response.read(512).decode("utf-8", errors="ignore")
    except OSError:
        return False
    finally:
        if connection is not None:
            connection.close()

    return response.status == 200 and "html" in body.lower()
