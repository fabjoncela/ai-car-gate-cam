import base64
from http.client import HTTPConnection
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.parse import urlencode

from gate.activity import Activity
from gate.benchmark_report import summarize
from gate.dashboard import Dashboard, server
from gate.decision import Allowlist
from gate.ha_mock import snapshot


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db = Path(self.folder.name)/"plates.sqlite3"
        self.activity = Path(self.folder.name)/"events.sqlite3"
        self.app = Dashboard(self.db, self.activity, "test-password-123456")
        self.http = server(self.app, port=0)
        self.thread = Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.http.shutdown)
        self.auth = "Basic "+base64.b64encode(b"admin:test-password-123456").decode()

    def request(self, method, path, body=None, auth=True):
        header = {"Authorization": self.auth} if auth else {}
        if body is not None:
            header["Content-Type"] = "application/x-www-form-urlencoded"
        conn = HTTPConnection("127.0.0.1", self.http.server_port, timeout=4)
        try:
            conn.request(method, path, body, header)
            response = conn.getresponse()
            return response.status, response.read().decode(), dict(response.getheaders())
        finally:
            conn.close()

    def post(self, path, **fields):
        return self.request("POST", path, urlencode({"csrf": self.app.csrf, **fields}))

    def test_authenticated_dashboard_and_security_headers(self):
        status, body, headers = self.request("GET", "/", auth=False)
        self.assertEqual(status, 401)
        self.assertNotIn("Gate dashboard", body)
        self.assertIn("WWW-Authenticate", headers)
        status, body, headers = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Physical gate control disabled", body)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(self.request("POST", "/plates/add", "plate=ABC123", auth=False)[0], 401)

    def test_plate_add_disable_enable_shared_and_persistent(self):
        self.assertEqual(self.post("/plates/add", plate="abc 123")[0], 303)
        self.assertIn("ABC123", self.request("GET", "/")[1])
        allowlist = Allowlist(self.db)
        try:
            self.assertTrue(allowlist.enabled("ABC123"))
            self.assertEqual(self.post("/plates/disable", plate="ABC123")[0], 303)
            self.assertFalse(allowlist.enabled("ABC123"))
            self.assertEqual(self.post("/plates/add", plate="ABC123")[0], 303)
            self.assertTrue(allowlist.enabled("ABC123"))
        finally:
            allowlist.close()
        new = Dashboard(self.db, self.activity, "test-password-123456")
        self.assertIn("ABC123", new.page())
        self.assertNotIn("ABC123", str(new.activity.recent()))

    def test_csrf_missing_wrong_nonascii_and_duplicate_fields(self):
        for body in ("plate=ABC123", "csrf=wrong&plate=ABC123",
                     urlencode({"csrf": "é", "plate": "ABC123"})):
            self.assertEqual(self.request("POST", "/plates/add", body)[0], 403)
        self.assertEqual(self.request("POST", "/plates/add",
             f"csrf={self.app.csrf}&plate=ABC123&plate=XYZ")[0], 400)
        self.assertNotIn("ABC123", self.request("GET", "/")[1])

    def test_invalid_plate_and_no_live_routes(self):
        self.assertEqual(self.post("/plates/add", plate="<script>")[0], 400)
        self.assertEqual(self.post("/gate/open")[0], 404)
        self.assertEqual(self.post("/gate/close")[0], 404)
        self.assertEqual(self.post("/simulation/run", live="true")[0], 400)

    def test_demo_disabled_by_default_and_persistent_toggle(self):
        self.assertFalse(self.app.activity.enabled())
        self.assertEqual(self.post("/simulation/run")[0], 303)
        self.assertEqual(self.app.activity.recent()[0][1], "demo_blocked")
        self.assertEqual(self.post("/simulation/enable")[0], 303)
        self.assertTrue(Activity(self.activity).enabled())
        self.assertEqual(self.post("/simulation/run")[0], 303)
        self.assertEqual(self.app.activity.recent()[0][1], "demo_simulated")
        self.assertEqual(self.post("/simulation/disable")[0], 303)
        self.assertFalse(Activity(self.activity).enabled())
        self.assertIn("no command sent", self.request("GET", "/")[1])

    def test_activity_shared_between_instances(self):
        Activity(self.activity).record("recognition_would_open")
        self.assertIn("Recognition: would open", self.request("GET", "/")[1])

    def test_weak_password_rejected(self):
        with self.assertRaises(ValueError):
            Dashboard(self.db, self.activity, "short")


class MockAndReportTests(unittest.TestCase):
    def setUp(self):
        self.entities = {
            name: {"state": "on", "observed_at": 10}
            for name in ("switch.mock_qiachip", "binary_sensor.mock_gate_closed",
                         "binary_sensor.mock_open_only", "binary_sensor.mock_safety")
        }

    def test_mock_relay_state_is_not_position(self):
        self.entities["binary_sensor.mock_gate_closed"]["state"] = "off"
        status = snapshot(self.entities, 10)
        self.assertEqual(status.position, "unknown")
        self.assertFalse(status.authenticated)

    def test_missing_stale_and_unavailable_mock_status(self):
        self.assertIsNone(snapshot({}, 10))
        self.assertIsNone(snapshot(self.entities, 12))
        self.entities["switch.mock_qiachip"]["state"] = "unavailable"
        self.assertIsNone(snapshot(self.entities, 10))

    def test_valid_mock_status_cannot_claim_real_authentication(self):
        status = snapshot(self.entities, 10)
        self.assertEqual(status.position, "closed")
        self.assertEqual(status.rejection(10), "unauthenticated")

    def test_benchmark_percentiles_and_no_capture_latency_claim(self):
        result = summarize([{"event":"inference","inference_ms":5},
                            {"event":"inference","inference_ms":15},
                            {"event":"would_open","frame_arrival_to_decision_ms":25}])
        self.assertEqual(result["inference"]["median_ms"], 10)
        self.assertEqual(result["inference"]["p95_ms"], 15)
        self.assertEqual(result["decoded_frame_to_decision"]["p95_ms"], 25)
        self.assertFalse(result["capture_latency_measured"])
        self.assertIsNone(summarize([])["inference"]["median_ms"])


class RecognitionActivityTest(unittest.TestCase):
    def test_scripted_recognition_writes_plate_free_events_without_video_dependency(self):
        import contextlib
        import io
        import json
        from time import monotonic
        from unittest.mock import patch
        from gate.cli import main
        from gate.video import Frame
        from gate.decision import PlateRead

        class FakeVideo:
            def __init__(self, source, notice):
                self.start = monotonic()
                self.notice = notice
            def __enter__(self):
                self.notice("stream_interrupted", error="synthetic")
                return self
            def __exit__(self, *_):
                pass
            def next_frame(self, after):
                if after >= 3:
                    return None
                return Frame("replay", after+1, 0, after*.25, self.start+after*.25, None)
            def current(self, *_):
                return True

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            db, log = folder/"plates.sqlite3", folder/"activity.sqlite3"
            a = Allowlist(db)
            a.set_enabled("ABC123", True)
            a.close()
            args = ["gate", "--db", str(db), "run", "--file", "fictional.mp4",
                    "--activity-db", str(log)]
            with patch("sys.argv", args), patch("gate.cli.Video", FakeVideo), \
                 patch("gate.cli.FastRecognizer", return_value=lambda *_: [PlateRead("ABC123", .99)]), \
                 patch("gate.cli.crop_image", return_value=None), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(), 0)
            events = [json.loads(line) for line in out.getvalue().splitlines()]
            self.assertEqual([e["acknowledgement"] for e in events if e["event"]=="would_open"], ["simulated"])
            activity = Activity(log).recent()
            self.assertIn("recognition_would_open", [event for _, event in activity])
            self.assertIn("stream_interrupted", [event for _, event in activity])
            self.assertNotIn("ABC123", str(activity))
