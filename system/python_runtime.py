"""Install the shared ezbuild123d CPython from python-build-standalone."""

from __future__ import annotations

import hashlib
import os
import platform
import sys
import tarfile
import tempfile
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

if __package__:
    from .cache_paths import CACHE_ROOT
else:
    from cache_paths import CACHE_ROOT


PYTHON_VERSION = "3.14.10"
RELEASE = "20261124"
RELEASE_URL = f"https://github.com/astral-sh/python-build-standalone/releases/download/{RELEASE}"

# From the release's SHA256SUMS, for the default GIL-enabled install_only_stripped archives.
SHA256 = {
    "aarch64-apple-darwin": "81fca81fcc8a715288fd12286b66bbdaaf4a0db6818bc91826ddbcffae2ac2cf",
    "aarch64-pc-windows-msvc": "ca7446cb0a7c65782bffecc75f02bc305088fd5ab59c47075d06359372371a68",
    "aarch64-unknown-linux-gnu": "2f5df923b202f9054b665c4b4c6ee3fc08bf1ec46cc640bb68ec52aecc658d30",
    "aarch64-unknown-linux-musl": "802d7af9b1cc34dd7c244fd779f942766fc5bc4b0552dce04761a182b8b46d95",
    "i686-pc-windows-msvc": "6ec54e5aa57495af4f06b435fcb5066ed64627b1a6797d50ca58f6c71d3b57cd",
    "x86_64-apple-darwin": "8198777467d9d3900417dc1cfd9d512956deaebabe293d08aea5cfa5c70d6957",
    "x86_64-pc-windows-msvc": "72d45d2d16c509293999550c684003b0411ab9ec6e473675d1df2af5be050790",
    "x86_64-unknown-linux-gnu": "73ee0629c19e9f87077f318cd50d7e703137c274479ce8e8fd5723e75c86c9bc",
    "x86_64-unknown-linux-musl": "2a72041fae1fad4084e976a86ea64c0afec3d3b8ef76042d7e98c99d11032710",
}


def runtime_python(directory: Path) -> Path:
    return directory / ("python.exe" if os.name == "nt" else "bin/python3")


def _host_target() -> str:
    machine = platform.machine().lower()
    aliases = {"amd64": "x86_64", "arm64": "aarch64", "x86": "i686", "i386": "i686"}
    arch = aliases.get(machine, machine)
    systems = {"darwin": "apple-darwin", "win32": "pc-windows-msvc"}
    system = systems.get(sys.platform, sys.platform)
    if sys.platform == "linux":
        libc = platform.libc_ver()[0]
        if libc == "glibc":
            system = "unknown-linux-gnu"
        elif libc == "musl" or Path(f"/lib/ld-musl-{arch}.so.1").exists():
            system = "unknown-linux-musl"
    target = f"{arch}-{system}"
    if target not in SHA256:
        raise RuntimeError(f"No pinned CPython {PYTHON_VERSION} distribution for {target}.")
    return target


def _verified_archive(target: str) -> Path:
    """Cache only complete, verified downloads. Check the digest on every reuse."""
    filename = f"cpython-{PYTHON_VERSION}+{RELEASE}-{target}-install_only_stripped.tar.gz"
    archive = CACHE_ROOT / "python" / filename
    expected = SHA256[target]
    if archive.is_file():
        digest = hashlib.sha256()
        with archive.open("rb") as cached:
            while block := cached.read(1024 * 1024):
                digest.update(block)
        if digest.hexdigest() == expected:
            return archive

    url = f"{RELEASE_URL}/{filename.replace('+', '%2B')}"
    archive.parent.mkdir(parents=True, exist_ok=True)
    # Different workspaces can bootstrap in parallel. A reader can only see
    # a complete archive, even when both writers started with an empty cache.
    with tempfile.TemporaryDirectory(dir=archive.parent) as tmp:
        pending = Path(tmp) / filename
        digest = hashlib.sha256()
        try:
            with urlopen(url, timeout=60) as response, pending.open("wb") as output:
                while block := response.read(1024 * 1024):
                    digest.update(block)
                    output.write(block)
        except (OSError, HTTPException) as exc:
            raise RuntimeError(f"Could not download CPython from {url}: {exc}") from exc
        if digest.hexdigest() != expected:
            raise RuntimeError(
                f"SHA-256 mismatch for {url}: expected {expected}, got {digest.hexdigest()}"
            )
        pending.replace(archive)
    return archive


def install_runtime(destination: Path) -> None:
    """Populate a new or empty directory with the verified runtime."""
    target = _host_target()
    archive = _verified_archive(target)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        scratch = Path(tmp)
        with tarfile.open(archive, mode="r:gz") as package:
            # Older system Pythons lack extraction filters. The digest is verified above.
            options = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            package.extractall(scratch, **options)

        extracted = scratch / "python"
        if not runtime_python(extracted).is_file():
            raise RuntimeError(f"Missing interpreter in the CPython archive for {target}.")
        if destination.exists():
            destination.rmdir()  # Only an empty destination may be replaced.
        extracted.rename(destination)
