"""Shared environment and offline runtime reuse. No network or real cache writes."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from system import bootstrap_env, cache_paths, python_runtime


class CacheTests(TestCase):
    def test_shared_environment_and_lock(self):
        root = Path.home() / ".cache" / "ezbuild123d"
        self.assertEqual(cache_paths.CACHE_ROOT, root)
        self.assertEqual(bootstrap_env.VENV, root / "venv")
        self.assertEqual(bootstrap_env.BASE.parent, bootstrap_env.VENV)
        self.assertEqual(bootstrap_env.STATE.parent, bootstrap_env.VENV)
        self.assertEqual(bootstrap_env.LOCK, root / "bootstrap.lock")
        self.assertEqual(bootstrap_env.PREVIOUS.parent, root)

    def test_switching_checkouts_does_not_reinstall(self):
        def key(name, packages):
            project = {"name": name, "dependencies": packages}
            return bootstrap_env.fingerprint(bootstrap_env.dependency_list(project))

        first = key("project-a", ["a", "b"])
        self.assertEqual(first, key("project-b", ["b", "a"]))
        self.assertNotEqual(first, key("project-b", ["a", "b==2"]))

    def test_tools_own_the_viewer_dependency(self):
        packages = bootstrap_env.dependency_list({"dependencies": ["build123d"]})
        for requirement in ("yacv-server", "ocp-tessellate"):
            self.assertTrue(any(pkg.startswith(requirement) for pkg in packages))

    def test_shared_requirements_invalidate_the_cache(self):
        with TemporaryDirectory() as tmp, patch.object(bootstrap_env, "TOOLS", Path(tmp)):
            requirements = Path(tmp) / "requirements.txt"
            project = {"dependencies": ["a", "b"]}
            requirements.write_text("# Tools\n\nb\nc>=1\n")
            first = bootstrap_env.dependency_list(project)
            self.assertEqual(first, ["a", "b", "c>=1"])
            requirements.write_text("b\nc>=2\n")
            second = bootstrap_env.dependency_list(project)
            self.assertNotEqual(bootstrap_env.fingerprint(first), bootstrap_env.fingerprint(second))

    def test_viewer_state_is_separate(self):
        with TemporaryDirectory() as tmp:
            first = Path(tmp) / "one" / "case"
            second = Path(tmp) / "two" / "case"
            cache = cache_paths.workspace_cache
            self.assertNotEqual(cache(first), cache(second))
            self.assertEqual(cache(first), cache(first / "folder" / ".."))

    def test_verified_runtime_reuse_and_repair(self):
        data = b"test runtime"
        target = "test-platform"
        with (TemporaryDirectory() as tmp,
              patch.object(python_runtime, "CACHE_ROOT", Path(tmp)),
              patch.dict(python_runtime.SHA256, {target: sha256(data).hexdigest()}),
              patch.object(python_runtime, "urlopen") as download):
            download.side_effect = [BytesIO(data), BytesIO(b"invalid"), BytesIO(data)]
            archive = python_runtime._verified_archive(target)
            self.assertEqual(archive.parent, Path(tmp) / "python")
            self.assertEqual(python_runtime._verified_archive(target), archive)
            download.assert_called_once()
            archive.write_bytes(b"damaged")
            with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
                python_runtime._verified_archive(target)
            self.assertEqual(archive.read_bytes(), b"damaged")
            self.assertEqual(python_runtime._verified_archive(target).read_bytes(), data)
            self.assertEqual(list(archive.parent.iterdir()), [archive])
