"""The View task uses the configured model even with no active text editor."""
import json
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from system import project, view_model
from system.ocp_viewer import ViewerError


class ViewTests(TestCase):
    def test_task_does_not_capture_a_tab(self):
        config = json.loads((project.TOOLS / "tasks.json").read_text())
        view, = (t for t in config["tasks"] if t["label"] == "View")
        self.assertEqual(view["dependsOn"], "Bootstrap")
        self.assertNotIn("--model", view["args"])
        self.assertNotIn("${file", json.dumps(view))
        self.assertNotIn("${relativeFile", json.dumps(view))
        trigger, = (i for i in config["inputs"] if i["id"] == "openOcpViewer")
        self.assertEqual(trigger["args"]["commands"][0], "ocpCadViewer.ocpCadViewer")

    def test_view_loads_the_project_default(self):
        model = SimpleNamespace(part=object(), name="sample")
        with (patch("sys.argv", ["view"]),
              patch.object(view_model, "load_model", return_value=model) as load,
              patch.object(view_model, "wait_for_ocp_viewer", return_value=3941),
              patch.object(view_model, "show_in_ocp_viewer") as show,
              redirect_stdout(StringIO())):
            self.assertEqual(view_model.main(), 0)
        load.assert_called_once_with(None)
        show.assert_called_once_with(model.part, model.name, 3941)

    def test_missing_viewer_skips_expensive_build(self):
        with (patch("sys.argv", ["view"]),
              patch.object(view_model, "wait_for_ocp_viewer", side_effect=ViewerError("offline")),
              patch.object(view_model, "load_model") as load,
              redirect_stdout(StringIO())):
            self.assertEqual(view_model.main(), 2)
        load.assert_not_called()

    def test_headless_build_needs_no_viewer(self):
        with (patch("sys.argv", ["view", "--no-viewer"]),
              patch.object(view_model, "wait_for_ocp_viewer") as wait,
              patch.object(view_model, "load_model") as load):
            self.assertEqual(view_model.main(), 0)
        wait.assert_not_called()
        load.assert_called_once_with(None)
