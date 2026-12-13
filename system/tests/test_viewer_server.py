"""Exercise the one-shot VS Code handoff without touching an existing viewer."""
from http.client import HTTPConnection
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from system import viewer_server as server


def request(port, path, **headers):
    client = HTTPConnection(server.HOST, port, timeout=3)
    try:
        client.request("GET", path, headers=headers)
        response = client.getresponse()
        response.read()
        return response.status, response.getheader("Location"), response.getheader("Cache-Control")
    finally:
        client.close()


class BrowserHandoffTests(TestCase):
    def launch(self, connected=False):
        viewer = SimpleNamespace(connected=connected)
        # Let the OS choose the short-lived launch port for this test too.
        with patch.object(server, "OPEN_PORT", 0):
            return server._open_once(viewer, 45123)

    def test_first_open_goes_to_only_the_requested_workspace(self):
        port = self.launch()
        self.assertEqual(request(port, server.OPEN_PATH),
                         (302, server.viewer_url(45123), "no-store"))

    def test_connected_tab_does_not_reload(self):
        port = self.launch(connected=True)
        self.assertEqual(request(port, server.OPEN_PATH), (204, None, "no-store"))

    def test_other_requests_cannot_consume_the_handoff(self):
        port = self.launch()
        for path, headers in (("/favicon.ico", {}), (server.OPEN_PATH, {"Host": "example.com"}),
                              (server.OPEN_PATH, {"Sec-Fetch-Mode": "cors"})):
            self.assertEqual(request(port, path, **headers)[0], 404)
        self.assertEqual(request(port, server.OPEN_PATH)[0], 302)


class ViewerTests(TestCase):
    def setUp(self):
        self.viewer = server._Viewer(0)
        self.addCleanup(self.viewer.server.server_close)

    def test_disconnected_tab_rejects_new_geometry(self):
        with self.assertRaisesRegex(server.ViewerError, "closed"):
            self.viewer.show({"body": b"first"})

    def test_acknowledgment_required_for_changed_models(self):
        with (self.viewer.yacv.frontend_lock.r_locked(),
              patch.object(self.viewer.rendered, "wait", return_value=False),
              self.assertRaisesRegex(server.ViewerError, "confirmation")):
            self.viewer.show({"body": b"first"})

    def test_replacement_and_removal_with_more_than_one_hundred_parts(self):
        items = {f"washer {i}": bytes([i]) for i in range(103)}
        with (self.viewer.yacv.frontend_lock.r_locked(),
              patch.object(self.viewer.rendered, "wait", return_value=True)):
            self.viewer.show(items)
            yacv = self.viewer.yacv
            self.assertEqual(set(yacv.shown_object_names()), set(items))
            self.assertEqual(yacv.export("washer 0")[0], bytes([0]))
            before = yacv.export("washer 0")[1]
            self.viewer.show({"washer 0": bytes([0])})
            self.assertNotEqual(yacv.export("washer 0")[1], before)
            self.assertEqual(len(yacv.show_events.buffer()), 1)
            self.viewer.show({"washer 0": b"new"})
            self.assertEqual(yacv.export("washer 0")[0], b"new")

    def test_page_serves_bundled_yacv_and_only_accepts_local_render_events(self):
        from threading import Thread

        http = self.viewer.server
        worker = Thread(target=http.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(http.shutdown)
        with self.subTest("assets"):
            client = HTTPConnection(server.HOST, self.viewer.port, timeout=3)
            self.addCleanup(client.close)
            client.request("GET", "/viewer")
            reply = client.getresponse()
            self.assertIsNone(reply.getheader("Access-Control-Allow-Origin"))
            page = reply.read()
            self.assertIn(b"YACV", page)
            self.assertIn(b"Filter by part or assembly", page)
            self.assertIn(b"assembly-group", page)
            self.assertIn(b"Show or hide matching parts", page)
            self.assertIn(b"Show or hide this part", page)
            self.assertIn(b"assembly-modes", page)
            self.assertIn(b"aria-pressed", page)
        for origin, expected in (("https://example.com", 403),
                                 (f"http://127.0.0.1:{self.viewer.port}", 204)):
            client.request("POST", "/rendered", headers={"Origin": origin})
            response = client.getresponse()
            response.read()
            self.assertEqual(response.status, expected)
            self.assertEqual(self.viewer.rendered.is_set(), expected == 204)
