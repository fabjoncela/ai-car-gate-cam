import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from gate.camera_health import CameraHealth, snapshot_healthy


class CameraHealthTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.events = []
        self.health = CameraHealth(self.notice, clock=lambda: self.now,
                                   outage_after=3, report_interval=2)

    def notice(self, event, **fields):
        self.events.append((event, fields))

    def advance(self, seconds):
        self.now += seconds
        self.health.sample()

    def named(self, event):
        return [fields for name, fields in self.events if name == event]

    def test_startup_outage_without_any_good_frame(self):
        self.health.sample()
        self.health.disconnect()
        self.advance(3)
        self.advance(3)
        self.assertEqual(self.named("camera_health")[0]["status"], "starting")
        alerts = self.named("camera_outage")
        self.assertEqual(len(alerts), 1)
        self.assertIsNone(alerts[0]["seconds_since_last_good_frame"])
        self.assertEqual(alerts[0]["outage_seconds"], 3)
        self.health.frame()
        self.assertTrue(self.named("camera_recovered")[0]["first_good_frame"])

    def test_good_frames_reset_age_without_recognition(self):
        self.health.frame()
        self.advance(2)
        self.assertEqual(self.named("camera_health")[-1]["seconds_since_last_good_frame"], 2)
        self.health.frame()
        self.advance(2)
        self.assertEqual(self.named("camera_health")[-1]["status"], "healthy")
        self.assertEqual(self.named("camera_health")[-1]["seconds_since_last_good_frame"], 2)
        self.assertFalse(self.named("camera_outage"))
        self.assertFalse(self.named("camera_recovered"))

    def test_long_stall_alerts_once_then_reports_recovery(self):
        self.health.frame()
        self.advance(5)
        self.advance(4)
        self.assertEqual(len(self.named("camera_outage")), 1)
        self.assertEqual(self.named("camera_health")[-1]["status"], "outage")
        self.health.frame()
        self.assertEqual(self.named("camera_recovered")[-1]["gap_seconds"], 9)
        self.assertTrue(self.named("camera_recovered")[-1]["prolonged"])
        self.advance(3)
        self.assertEqual(len(self.named("camera_outage")), 2)

    def test_brief_reconnect_reports_recovery_without_outage(self):
        self.health.frame()
        self.health.disconnect()
        self.advance(2)
        self.assertEqual(self.named("camera_health")[-1]["status"], "reconnecting")
        self.health.frame()
        self.assertFalse(self.named("camera_outage"))
        self.assertFalse(self.named("camera_recovered")[-1]["prolonged"])

    def test_watch_raises_outage_while_no_frame_callback_is_running(self):
        fired = Event()
        def notice(event, **_):
            if event == "camera_outage":
                fired.set()
        health = CameraHealth(notice, outage_after=0.06, report_interval=1)
        with health:
            self.assertTrue(fired.wait(2), "watcher did not report missing frames")
        self.assertFalse(health.thread.is_alive())

    def test_snapshot_requires_fresh_monitor_and_frame(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "health.json"
            self.health.snapshot_path = path
            good = lambda: snapshot_healthy(path, clock=lambda: self.now)
            self.health.sample()
            self.assertFalse(good())
            self.health.frame()
            self.health.sample()
            self.assertTrue(good())
            self.now += 3
            self.assertFalse(good())  # even before the monitor updates the file
            self.health.frame()
            self.health.sample()
            self.assertTrue(good())
            self.now += 6
            self.assertFalse(good())
            path.write_text("{invalid", encoding="utf-8")
            self.assertFalse(good())
            path.unlink()
            self.assertFalse(good())

    def test_stale_monitor_fails_even_if_frame_threshold_is_long(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "health.json"
            path.write_text(json.dumps({"status": "healthy", "observed_monotonic": 4,
                                        "last_frame_monotonic": 3, "outage_after_seconds": 30}))
            self.assertFalse(snapshot_healthy(path, clock=lambda: 10))

    def test_bad_snapshot_path_does_not_stop_logging(self):
        with TemporaryDirectory() as root:
            self.health.snapshot_path = Path(root) / "missing" / "health.json"
            self.health.sample()
            self.advance(4)
        self.assertEqual(len(self.named("camera_health_snapshot_error")), 1)
        self.assertEqual(len(self.named("camera_outage")), 1)


if __name__ == "__main__":
    unittest.main()
