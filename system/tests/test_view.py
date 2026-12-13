"""Exercise the editor bindings and browser lifecycle without a desktop session."""
import json
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from system import project, view_model, viewer_client, viewer_server
from system.viewer_server import ViewerError


class ViewTests(TestCase):
    def test_task_opens_the_integrated_browser_after_preparing_the_server(self):
        config = json.loads((project.TOOLS / "tasks.json").read_text())
        tasks = {task["label"]: task for task in config["tasks"]}
        view = tasks["View"]
        prepare = tasks[view["dependsOn"]]
        self.assertEqual(prepare["dependsOn"], "Bootstrap")
        self.assertEqual(prepare["args"], ["-m", "system.viewer_server"])
        self.assertNotIn("--model", view["args"])
        self.assertNotIn("${file", json.dumps(view))
        self.assertNotIn("${relativeFile", json.dumps(view))
        trigger, = (i for i in config["inputs"] if i["id"] == "openViewer")
        self.assertIn("${input:openViewer}", view["options"]["env"].values())
        command, = trigger["args"]["commands"]
        self.assertEqual(command["command"], "workbench.action.browser.open")
        args = command["args"]
        self.assertEqual(args["url"], f"http://127.0.0.1:{viewer_server.OPEN_PORT}/ezbuild123d")
        self.assertTrue(args["openToSide"])
        self.assertEqual(args["reuseUrlFilter"], viewer_server.viewer_url("*").split("&")[0] + "*")

    def test_view_loads_the_project_default(self):
        model = SimpleNamespace(part=object(), name="sample")
        with (patch("sys.argv", ["view"]),
              patch.object(view_model, "load_model", return_value=model) as load,
              patch.object(view_model, "wait_for_viewer", return_value=3941),
              patch.object(view_model, "show_model") as show):
            self.assertEqual(view_model.main(), 0)
        load.assert_called_once_with(None)
        show.assert_called_once_with(model.part, model.name, 3941)

    def test_missing_viewer_skips_expensive_build(self):
        with (patch("sys.argv", ["view", "--viewer-timeout", "0"]),
              patch.object(viewer_client, "session", return_value={"port": 3941, "connected": False}),
              patch.object(view_model, "load_model") as load,
              redirect_stdout(StringIO()) as message):
            self.assertEqual(view_model.main(), 2)
        load.assert_not_called()
        self.assertIn(viewer_server.viewer_url(3941), message.getvalue())

    def test_headless_build_needs_no_viewer(self):
        with (patch("sys.argv", ["view", "--no-viewer"]),
              patch.object(view_model, "wait_for_viewer") as wait,
              patch.object(view_model, "load_model") as load):
            self.assertEqual(view_model.main(), 0)
        wait.assert_not_called()
        load.assert_called_once_with(None)

    def test_waits_until_browser_attaches(self):
        waiting = {"port": 3941, "connected": False}
        ready = {"port": 3941, "connected": True}
        with (patch.object(viewer_client, "session", return_value=waiting),
              patch.object(viewer_client, "viewer_state", side_effect=[waiting, ready]) as read,
              patch.object(viewer_client.time, "sleep"), redirect_stdout(StringIO())):
            self.assertEqual(viewer_client.wait_for_viewer(None, 2), 3941)
        self.assertEqual(read.call_count, 2)

    def test_closed_or_replaced_session_rejects_model(self):
        for state in ({"port": 3941, "connected": False}, {"port": 3942, "connected": True}):
            with (patch.object(viewer_client, "viewer_state", return_value=state),
                  patch.object(viewer_client, "publish") as publish, self.assertRaises(ViewerError)):
                viewer_client.show_model(object(), "sample", 3941)
            publish.assert_not_called()

    def test_invalid_port_rejected_before_launch(self):
        for port in (0, -1, 65536):
            with self.assertRaises(ViewerError):
                viewer_server.session(port=port)

    def test_component_names_preserve_groups_and_repeated_instances(self):
        from build123d import Box, Compound

        def row():
            first, second, third = (Box(1, 1, 1) for _ in range(3))
            first.label = second.label = "pin"
            return Compound(label="tray", children=[first, second, third])

        root = Compound(children=[row(), row()])
        names = [name for name, _ in viewer_client.components(root, "test")]
        self.assertEqual(len(set(names)), 6)
        self.assertEqual(names[0], "tray › pin")
        self.assertEqual(names[4], "tray (2) › pin (2)")
        self.assertIn("Box", names[-1])

    def test_nested_branches_keep_repeated_names_separate(self):
        from build123d import Box, Compound

        def branch(name):
            part = Box(2, 2, 2)
            part.label = "pin"
            pair = Compound(label="hinge", children=[part])
            return Compound(label=name, children=[pair])

        assembly = Compound(children=[branch("front"), branch("rear")])
        paths = [path for path, _ in viewer_client.components(assembly, "machine")]
        self.assertEqual(paths, ["front › hinge › pin", "rear › hinge › pin"])

    def test_mesh_retains_units_placement_and_selectable_faces_edges_vertices(self):
        from build123d import Box, Color, Pos
        from pygltflib import GLTF2

        part = Pos(5, 10, 15) * Box(2, 4, 6)
        part.color = Color("red")
        mesh = GLTF2.load_from_bytes(viewer_client.to_glb(part))
        faces, edges, points = mesh.meshes[0].primitives
        self.assertEqual([p.mode for p in (faces, edges, points)], [4, 1, 0])
        coords = mesh.accessors[faces.attributes.POSITION]
        self.assertEqual(coords.min, [4, 12, -12])
        self.assertEqual(coords.max, [6, 18, -8])
        self.assertEqual(mesh.accessors[faces.attributes.COLOR_0].min, [1, 0, 0, 1])
        self.assertEqual(mesh.accessors[points.indices].count, 8)
        for primitive, key, count in ((faces, "face_triangles_end", 6), (edges, "edge_points_end", 12)):
            offsets = primitive.extras[key]
            self.assertEqual(len(offsets), count)
            self.assertEqual(offsets[-1], mesh.accessors[primitive.indices].count)
        self.assertEqual(tuple(part.bounding_box().min), (4, 8, 12))

    def test_standalone_curve_is_more_than_its_endpoints(self):
        from build123d import Edge
        from pygltflib import GLTF2

        edge = Edge.make_line((1, 2, 3), (9, 2, 3))
        mesh = GLTF2.load_from_bytes(viewer_client.to_glb(edge))
        self.assertEqual([p.mode for p in mesh.meshes[0].primitives], [1, 0])
