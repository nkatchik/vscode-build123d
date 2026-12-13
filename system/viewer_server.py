"""Local YACV viewer and VS Code launch action for a single checkout.

VS Code passes literal arguments to command inputs. Prepare binds a short-lived
loopback redirect before the browser action runs. Only the redirect uses a fixed
port. Each workspace has its own renderer and a private control socket.
"""
from __future__ import annotations

import errno
import fcntl
import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
from functools import partial
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from socketserver import StreamRequestHandler, UnixStreamServer

from .cache_paths import CACHE_ROOT, workspace_cache, workspace_id
from .project import ROOT, TOOLS

# Importing yacv_server normally starts a second server on a global port.
os.environ["YACV_DISABLE_SERVER"] = "1"
HOST = "127.0.0.1"
OPEN_PORT = 39391
OPEN_PATH = "/ezbuild123d"
OPEN_TIMEOUT = 15
IDLE_TIMEOUT = 90
STATE = workspace_cache(ROOT)
# A running tab has the page it started with. Reconnect on the next View
# after a UI upgrade, keeping the socket path short enough for macOS.
PAGE = Path(__file__).with_name("viewer_page.html").read_text(encoding="utf-8")
SESSION_ID = hashlib.sha256((workspace_id(ROOT) + PAGE).encode()).hexdigest()[:16]
CONTROL = CACHE_ROOT / f"yacv-{SESSION_ID}.sock"


class ViewerError(RuntimeError):
    pass


def viewer_url(port: int | str) -> str:
    return f"http://{HOST}:{port}/viewer?ezbuild123d=1&loadHelpers=false&shadowIntensity=0.65&exposure=1.35"


class _OpenTab(BaseHTTPRequestHandler):
    timeout = 2  # Do not let an unused browser preconnection hold the launch port.

    def do_GET(self):
        if (self.path != OPEN_PATH
                or self.headers.get("Host") != f"{HOST}:{self.server.server_port}"
                or self.headers.get("Sec-Fetch-Mode", "navigate") != "navigate"
                or self.headers.get("Sec-Fetch-Dest", "document") != "document"):
            self.send_error(404)
            return
        if not self.server.viewer.connected:
            self.send_response(302)
            self.send_header("Location", viewer_url(self.server.port))
        else:
            # A 204 leaves the existing document, camera and part visibility intact.
            self.send_response(204)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.server.opened = True


def _open_once(viewer, port):
    # Serialize only the launch, never the CAD builds or open viewer sessions.
    deadline = time.monotonic() + OPEN_TIMEOUT
    while True:
        try:
            http = HTTPServer((HOST, OPEN_PORT), _OpenTab)
            break
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE or time.monotonic() >= deadline:
                raise ViewerError(
                    f"Cannot open the viewer on {HOST}:{OPEN_PORT}. "
                    f"Check for a port conflict or run system.view_model directly. {exc}"
                ) from exc
            time.sleep(.1)

    def handoff():
        with http:
            http.timeout = .25
            http.viewer, http.port, http.opened = viewer, port, False
            end = time.monotonic() + OPEN_TIMEOUT
            while not http.opened and time.monotonic() < end:
                http.handle_request()

    threading.Thread(target=handoff, daemon=True).start()
    return http.server_port


class _Viewer:
    """One YACV instance with a live updates stream per connected tab."""

    def __init__(self, port):
        from yacv_server import YACV
        from yacv_server.myhttp import FRONTEND_BASE_PATH, HTTPHandler

        self.yacv = YACV()
        self.rendered = threading.Event()
        self.previous = None
        self.last_use = time.monotonic()
        viewer = self
        index = (Path(FRONTEND_BASE_PATH) / "index.html").read_text()
        index = index.replace("<title>Yet Another CAD Viewer</title>", f"<title>YACV · {escape(ROOT.name)}</title>")
        page = index.replace("</head>", PAGE + "</head>").encode()

        class Handler(HTTPHandler):
            def send_header(self, keyword, value):
                # YACV puts the raw part name in a Latin-1 header. The browser
                # already receives the UTF-8 name via the update stream.
                if keyword != "Content-Disposition":
                    super().send_header(keyword, value)

            def end_headers(self):
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy",
                                 "default-src 'self' blob: data:; script-src 'self' 'unsafe-inline' blob:; "
                                 "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
                # Skip the upstream wildcard CORS policy for private models.
                BaseHTTPRequestHandler.end_headers(self)

            def send_head(self):
                if self.headers.get("Host") != f"{HOST}:{self.server.server_port}":
                    self.send_error(403)
                    return
                if self.path.partition("?")[0] == "/viewer":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(page)))
                    self.end_headers()
                    return io.BytesIO(page)
                return super().send_head()

            def do_POST(self):
                origin = f"http://{HOST}:{self.server.server_port}"
                if self.path != "/rendered" or self.headers.get("Origin") != origin:
                    self.send_error(403)
                    return
                viewer.rendered.set()
                self.send_response(204)
                self.end_headers()

        self.server = ThreadingHTTPServer((HOST, port), partial(Handler, yacv=self.yacv))
        self.port = self.server.server_port

    @property
    def connected(self):
        return self.yacv.frontend_lock.num_r > 0

    def show(self, models):
        if not self.connected:
            raise ViewerError("The viewer closed during the build. Retry View.")
        # A batch must fit even if every old part is being removed. YACV
        # normally buffers only the last 100 updates for a reconnecting tab.
        events = self.yacv.show_events
        events.max_buffer_size = len(events.buffer()) + len(models)
        if models != self.previous:
            self.rendered.clear()
            # When a part disappears the last event must still load a mesh
            # to redraw the scene. Change the hashes on membership changes.
            self.yacv.show(*models.values(), names=list(models), assembly=hash(tuple(models)))
            self.previous = models
            for event in events.buffer():
                if event.is_remove:
                    events.delete(event)  # No need to replay deletions for a new tab.
        if not self.rendered.wait(20):
            raise ViewerError(f"No render confirmation from {viewer_url(self.port)}. Retry View.")


class _Control(StreamRequestHandler):
    def handle(self):
        viewer = self.server.viewer
        viewer.last_use = time.monotonic()
        self.connection.settimeout(5)
        try:
            command = json.loads(self.rfile.readline())
            if command.get("port") and command["port"] != viewer.port:
                raise ViewerError(f"The workspace viewer is already running at {viewer_url(viewer.port)}.")
            if command.get("open"):
                _open_once(viewer, viewer.port)
            if sizes := command.get("sizes"):
                models = {}
                for name, size in sizes.items():
                    data = self.rfile.read(size)
                    if len(data) != size:
                        raise ViewerError("Incomplete model. Retry View.")
                    models[name] = data
                viewer.show(models)
            reply = {"port": viewer.port, "connected": viewer.connected}
        except (OSError, ValueError, ViewerError) as exc:
            reply = {"error": str(exc)}
        self.wfile.write(json.dumps(reply).encode())


def _serve(port):
    viewer = _Viewer(port)
    with viewer.server, UnixStreamServer(str(CONTROL), _Control) as control:
        CONTROL.chmod(0o600)
        control.viewer = viewer
        control.timeout = .5
        threading.Thread(target=viewer.server.serve_forever, daemon=True).start()
        try:
            while time.monotonic() - viewer.last_use < IDLE_TIMEOUT:
                if viewer.connected:
                    viewer.last_use = time.monotonic()
                control.handle_request()
        finally:
            CONTROL.unlink(missing_ok=True)
            viewer.server.shutdown()


def _request(*, open_tab=False, port=None, models=None):
    command = {"open": open_tab, "port": port}
    if models:
        command["sizes"] = {name: len(data) for name, data in models.items()}
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(30)
        conn.connect(str(CONTROL))
        conn.sendall(json.dumps(command).encode() + b"\n")
        if models:
            for data in models.values():
                conn.sendall(data)
        try:
            with conn.makefile("rb") as pipe:
                state = json.load(pipe)
        except json.JSONDecodeError as exc:
            raise ViewerError("The workspace viewer did not respond. Retry View.") from exc
    if "error" in state:
        raise ViewerError(state["error"])
    return state


def viewer_state():
    """Never implicitly start a replacement if the original tab was closed."""
    try:
        return _request()
    except (FileNotFoundError, ConnectionRefusedError) as exc:
        raise ViewerError("The workspace viewer stopped. Retry View.") from exc


def publish(port, models):
    if not models:
        raise ViewerError("The assembly has no parts.")
    _request(port=port, models=models)


def session(*, open_tab=False, port=None):
    """Create or reuse the viewer owned by this workspace only."""
    if port is not None and not 1 <= port <= 65535:
        raise ViewerError("The viewer port must be between 1 and 65535.")
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "viewer.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            return _request(open_tab=open_tab, port=port)
        except FileNotFoundError:
            pass
        except ConnectionRefusedError:
            # A stale Unix socket may remain after an interrupted session.
            if not CONTROL.is_socket():
                raise
            CONTROL.unlink()

        log = STATE / "viewer.log"
        env = dict(os.environ, PYTHONPATH=str(TOOLS))
        with log.open("wb") as output:
            child = subprocess.Popen(
                [sys.executable, "-u", "-m", "system.viewer_server", "--serve", str(port or 0)],
                cwd=ROOT, env=env, start_new_session=True, stdin=subprocess.DEVNULL,
                stdout=output, stderr=subprocess.STDOUT,
            )
        deadline = time.monotonic() + 15
        while child.poll() is None and time.monotonic() < deadline:
            try:
                return _request(open_tab=open_tab, port=port)
            except (FileNotFoundError, ConnectionRefusedError):
                time.sleep(.1)
        raise ViewerError(f"Could not start the workspace viewer. See {log}")


def main():
    if sys.argv[1:2] == ["--serve"]:
        _serve(int(sys.argv[2]))
    else:
        try:
            print(viewer_url(session(open_tab=True)["port"]))
        except (OSError, ViewerError) as exc:
            raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
