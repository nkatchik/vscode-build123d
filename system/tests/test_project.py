"""Shared tasks resolve model and verification code from the host project."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from system import model_loader, project, verify


class ProjectTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        location = patch.object(project, "ROOT", self.root)
        location.start()
        self.addCleanup(location.stop)
        self.config = self.root / "pyproject.toml"

    def test_default_model_and_override(self):
        self.config.write_text('[tool.ezbuild123d]\nmodel = "parts/sample.py"\n')
        model = self.root / "parts" / "sample.py"
        model.parent.mkdir()
        model.write_text("from build123d import Box\nMODEL = Box(1, 2, 3)\n")
        override = self.root / "alternative.py"
        override.write_text("from build123d import Box\nMODEL = Box(2, 3, 4)\n")
        self.assertAlmostEqual(model_loader.load_model().part.volume, 6.)
        self.assertAlmostEqual(model_loader.load_model(override).part.volume, 24.)

    def test_project_can_choose_entry_point_and_export_hook(self):
        self.config.write_text(
            '[tool.ezbuild123d]\nmodel = "gear.py"\nentry = "wheel"\n'
            'export = "save_profile"\noutput_dir = "generated"\n'
        )
        model = self.root / "gear.py"
        model.write_text(
            "from build123d import Box\n"
            "def wheel(): return Box(2, 3, 5)\n"
            "def save_profile(directory, step, shape): return directory / 'profile.dxf'\n"
        )
        loaded = model_loader.load_model()
        self.assertAlmostEqual(loaded.part.volume, 30.)
        self.assertEqual(loaded.name, "gear")
        self.assertEqual(loaded.output_dir, self.root / "generated")
        self.assertEqual(loaded.export_hook.__name__, "save_profile")

        override = self.root / "alternative.py"
        override.write_text("from build123d import Box\nMODEL = Box(1, 1, 1)\n")
        other = model_loader.load_model(override)
        self.assertIsNone(other.export_hook)
        self.assertEqual(other.name, "alternative")

    def test_missing_hook_affects_export_only(self):
        self.config.write_text('[tool.ezbuild123d]\nmodel = "item.py"\nexport = "missing"\n')
        (self.root / "item.py").write_text("from build123d import Box\nMODEL = Box(1, 1, 1)\n")
        loaded = model_loader.load_model()
        self.assertAlmostEqual(loaded.part.volume, 1.)
        with self.assertRaisesRegex(model_loader.ModelLoadError, "missing"):
            _ = loaded.export_hook

    def test_project_verifier(self):
        self.config.write_text('[tool.ezbuild123d]\nverify = "checks.package"\n')
        with patch("system.verify.runpy.run_module") as run:
            verify.main()
        run.assert_called_once_with("checks.package", run_name="__main__", alter_sys=True)

    def test_missing_and_invalid_settings(self):
        for config in ("", "[tool.ezbuild123d]\nmodel = 123", "[tool.ezbuild123d]\nmodel = ''"):
            self.config.write_text(config)
            with self.assertRaisesRegex(project.ProjectError, "model"):
                model_loader.load_model()
            with self.assertRaisesRegex(SystemExit, "verify"):
                verify.main()
