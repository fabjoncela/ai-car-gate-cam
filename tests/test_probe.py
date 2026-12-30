import json
import sys
import types
import unittest
from fractions import Fraction
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from gate.probe import probe_rtsp


class ProbeTests(unittest.TestCase):
    def _run_with_clock(self, source, seconds, behavior):
        clock = [0.0]

        def monotonic():
            clock[0] += 0.1
            return clock[0]

        def sleep(duration):
            clock[0] += duration

        fake_av = types.ModuleType("av")
        fake_av.open = behavior
        output = StringIO()
        with (
            patch.dict(sys.modules, {"av": fake_av}),
            patch("gate.probe.monotonic", side_effect=monotonic),
            patch("gate.probe.process_time", side_effect=[0.0, 0.5]),
            patch("gate.probe.sleep", side_effect=sleep),
            patch("sys.stdout", output),
        ):
            result = probe_rtsp(source, seconds=seconds, stall_timeout=2)
        events = [json.loads(line) for line in output.getvalue().splitlines()]
        return result, events, output.getvalue()

    def test_reports_decoded_video_without_printing_url(self):
        class Container:
            streams = [
                SimpleNamespace(
                    type="video",
                    codec_context=SimpleNamespace(name="hevc"),
                    average_rate=Fraction(15, 1),
                )
            ]

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return None

            def decode(self, _stream):
                while True:
                    yield SimpleNamespace(width=2560, height=1440)

        result, events, output = self._run_with_clock(
            "rtsp://secret:password@camera.example/live",
            5,
            lambda *_args, **_kwargs: Container(),
        )

        self.assertEqual(result, 0)
        video = next(event for event in events if event["event"] == "probe_video")
        summary = events[-1]
        self.assertEqual(video["codec"], "hevc")
        self.assertEqual((video["width"], video["height"]), (2560, 1440))
        self.assertEqual(video["advertised_fps"], 15.0)
        self.assertGreater(summary["frames"], 0)
        self.assertEqual(summary["interruptions"], 0)
        self.assertEqual(summary["status"], "ok")
        self.assertNotIn("secret", output)
        self.assertNotIn("password", output)

    def test_reports_read_errors_without_leaking_credentials(self):
        def fail(*_args, **_kwargs):
            raise RuntimeError("failed for rtsp://secret:password@camera.example/live")

        result, events, output = self._run_with_clock(
            "rtsp://secret:password@camera.example/live",
            5,
            fail,
        )

        self.assertEqual(result, 1)
        summary = events[-1]
        self.assertEqual(summary["status"], "failed")
        self.assertEqual(summary["frames"], 0)
        self.assertGreater(summary["interruptions"], 0)
        self.assertEqual(events[1]["error_class"], "RuntimeError")
        self.assertNotIn("secret", output)
        self.assertNotIn("password", output)


if __name__ == "__main__":
    unittest.main()
