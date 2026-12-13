"""Discover the project and shared tooling suites in one interpreter."""
import unittest

from .project import ROOT, TOOLS, settings


def load_tests(loader, suite, pattern):
    pattern = pattern or "test*.py"
    suite.addTests(loader.discover(str(TOOLS / "system" / "tests"), pattern, str(TOOLS)))
    config = settings(optional=("test_dir",))
    folder = ROOT / config.get("test_dir", "tests")
    if folder.is_dir():
        # Package tests can use relative imports. Plain test folders work too.
        top = ROOT if (folder / "__init__.py").is_file() else folder
        suite.addTests(loader.discover(str(folder), pattern, str(top)))
    elif "test_dir" in config:
        raise FileNotFoundError(f"Configured test directory does not exist: {folder}")
    return suite


if __name__ == "__main__":
    unittest.main()
