"""Provision the shared ezbuild123d Python runtime and CAD environment."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager, nullcontext
from pathlib import Path

# Keep --check read-only even when run in a fresh checkout.
if __name__ == "__main__":
    sys.dont_write_bytecode = True

if __package__:
    from .cache_paths import CACHE_ROOT
    from .project import ROOT, TOOLS
    from .python_runtime import PYTHON_VERSION, RELEASE, install_runtime, runtime_python
else:  # Run directly from the workspace before Python is provisioned.
    from cache_paths import CACHE_ROOT
    from project import ROOT, TOOLS
    from python_runtime import PYTHON_VERSION, RELEASE, install_runtime, runtime_python


VENV = CACHE_ROOT / "venv"
BASE = VENV / f"cpython-{PYTHON_VERSION}-{RELEASE}"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STATE = VENV / ".bootstrap-state.json"
PREVIOUS = CACHE_ROOT / "bootstrap-previous-venv"
LOCK = CACHE_ROOT / "bootstrap.lock"


def dependency_list(project: dict) -> list[str]:
    """Merge model and tool requirements before fingerprinting and installing."""
    lines = (TOOLS / "requirements.txt").read_text(encoding="utf-8").splitlines()
    tools = {line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")}
    return sorted(tools.union(project.get("dependencies", [])))


def requirements() -> list[str]:
    # Parse TOML with our pinned Python, even on hosts with an older bootstrap Python.
    read = "import json, sys, tomllib; print(json.dumps(tomllib.load(sys.stdin.buffer)['project']))"
    data = subprocess.check_output(
        [str(runtime_python(BASE)), "-I", "-B", "-c", read],
        input=(ROOT / "pyproject.toml").read_bytes(),
    )
    return dependency_list(json.loads(data))


def fingerprint(packages: list[str]) -> str:
    return hashlib.sha256(json.dumps([BASE.name, packages]).encode()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Show pending work without installing.")
    parser.add_argument("--force", action="store_true", help="Reinstall shared dependencies.")
    parser.add_argument("--run", nargs=argparse.REMAINDER, help="Run in this workspace using shared Python.")
    args = parser.parse_args()
    if args.run == []:
        parser.error("--run requires command arguments")
    os.environ.setdefault("PYTHONPYCACHEPREFIX", str(CACHE_ROOT / "pycache"))

    try:
        lock = nullcontext() if args.check else bootstrap_lock()
        with lock:
            # An interrupted replacement may have left the last working venv here.
            if os.path.lexists(PREVIOUS) and not args.check:
                if STATE.exists() and owns_runtime():
                    discard_environment(PREVIOUS)
                else:
                    restore_previous()

            owned = owns_runtime()
            if owned:
                packages = requirements()
                reasons = dependency_reasons(fingerprint(packages), args.force)
            else:
                reasons = [f"provision shared ezbuild123d CPython {PYTHON_VERSION}"]

            if args.check:
                if os.path.lexists(PREVIOUS):
                    reasons.append("finish interrupted environment replacement")
                if reasons:
                    print("Python environment would be updated:")
                    for reason in reasons:
                        print(f"- {reason}")
                else:
                    print("Python environment is current.")
                return 0

            if not owned:
                replace_environment()
            elif reasons:
                install_dependencies(packages)
            else:
                print("Python environment is current.")
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Bootstrap failed: {exc}", file=sys.stderr)
        return 1

    if args.run is not None:
        # Keep the model and its tests in the parent project. The tool package
        # lives in the submodule and is never installed into the shared venv.
        env = os.environ.copy()
        paths = [str(TOOLS)]
        if env.get("PYTHONPATH"):
            paths.append(env["PYTHONPATH"])
        env["PYTHONPATH"] = os.pathsep.join(paths)
        return subprocess.run([str(PYTHON), *args.run], cwd=ROOT, env=env).returncode
    print(f"Python environment ready: {PYTHON}")
    return 0


@contextmanager
def bootstrap_lock():
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+b") as lock:
        if os.name == "nt":
            import errno
            import msvcrt

            lock.seek(0)
            while True:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError as exc:
                    # LK_LOCK times out after ten seconds of contention.
                    if exc.errno not in (errno.EACCES, errno.EDEADLK):
                        raise
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        yield  # Closing the file also releases the lock on process exit.


def owns_runtime() -> bool:
    if not PYTHON.is_file() or not runtime_python(BASE).is_file():
        return False
    # A legacy venv can have the right version while linking to an external stdlib.
    check = (
        "import sys; from pathlib import Path; "
        "sys.exit(not (Path(sys.base_prefix).resolve() == Path(sys.argv[1]) "
        "and Path(sys._base_executable).resolve().is_relative_to(Path(sys.argv[1])) "
        "and Path(sys.prefix).resolve() == Path(sys.argv[2]) "
        "and sys.version.split()[0] == sys.argv[3]))"
    )
    try:
        probe = subprocess.run(
            [str(PYTHON), "-I", "-B", "-c", check, str(BASE), str(VENV), PYTHON_VERSION],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return False
    return probe.returncode == 0


def dependency_reasons(fingerprint: str, force: bool) -> list[str]:
    if force:
        return ["forced reinstall"]
    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    if not isinstance(state, dict) or state.get("fingerprint") != fingerprint:
        return ["dependency metadata changed"]
    if check_imports(quiet=True).returncode:
        return ["required Python packages are missing or broken"]
    return []


def check_imports(*, quiet: bool) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(PYTHON), "-I", "-B", "-c", "import build123d, yacv_server, ocp_tessellate"],
        env=dict(os.environ, YACV_DISABLE_SERVER="1"),
        cwd=CACHE_ROOT,
        stdout=subprocess.DEVNULL if quiet else None,
        stderr=subprocess.DEVNULL if quiet else None,
    )


def replace_environment() -> None:
    # Download and smoke-test the new base before touching the existing venv.
    with tempfile.TemporaryDirectory(prefix="bootstrap-", dir=CACHE_ROOT) as stage:
        downloaded = Path(stage) / "runtime"
        print(f"Preparing verified shared CPython {PYTHON_VERSION}.", flush=True)
        install_runtime(downloaded)
        subprocess.run([str(runtime_python(downloaded)), "-I", "-c", "import ssl, venv"], check=True)
        if os.path.lexists(VENV):
            VENV.rename(PREVIOUS)
        try:
            VENV.mkdir()
            downloaded.rename(BASE)
            install_dependencies(requirements())
        except BaseException:
            restore_previous()
            raise
        discard_environment(PREVIOUS)


def discard_environment(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def restore_previous() -> None:
    discard_environment(VENV)
    if os.path.lexists(PREVIOUS):
        PREVIOUS.rename(VENV)


def install_dependencies(packages: list[str]) -> None:
    STATE.unlink(missing_ok=True)
    # Run at the final path for script shebangs. Repeating venv creation also
    # completes ensurepip and activation scripts after an interrupted first run.
    subprocess.run([str(runtime_python(BASE)), "-m", "venv", str(VENV)], check=True)
    if not owns_runtime():
        raise RuntimeError("The environment did not select the shared ezbuild123d Python.")
    # Install only the CAD packages. An editable install would put checkout-specific
    # metadata in the shared environment and create egg-info inside the workspace.
    print(f"Installing shared dependencies with CPython {PYTHON_VERSION}.", flush=True)
    subprocess.run(
        [str(PYTHON), "-I", "-m", "pip", "--no-input", "--cache-dir", str(CACHE_ROOT / "pip"),
         "install", "--", *packages],
        cwd=CACHE_ROOT,
        check=True,
    )
    check_imports(quiet=False).check_returncode()
    tmp = STATE.with_suffix(".tmp")
    state = {"fingerprint": fingerprint(packages), "python": str(PYTHON)}
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(STATE)


if __name__ == "__main__":
    raise SystemExit(main())
