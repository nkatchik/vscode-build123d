"""Discover the project and shared tooling suites in one interpreter."""
import unittest

from .project import ROOT, TOOLS


def load_tests(loader, suite, pattern):
    for base, folder in ((TOOLS, TOOLS / "system" / "tests"), (ROOT, ROOT / "tests")):
        if folder.is_dir():
            suite.addTests(loader.discover(str(folder), pattern or "test*.py", top_level_dir=str(base)))
    return suite


if __name__ == "__main__":
    unittest.main()
