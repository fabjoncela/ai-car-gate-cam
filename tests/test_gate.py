import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gate.cli import main
from gate.decision import Allowlist, Approach, PlateRead


class ApproachTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.allowlist = Allowlist(Path(folder.name) / "allowlist.sqlite3")
        self.addCleanup(self.allowlist.close)
        self.allowlist.set_enabled("wx 120o", True)
        self.approach = Approach(self.allowlist, reads=3, window=2, clear_after=2, confidence=0.8)
        self.plate = PlateRead("WX120O", .95)

    def test_exact_match_and_distinct_frames(self):
        for i in range(1, 5):
            self.assertIsNone(self.approach.observe(i, i / 5, [PlateRead("WX1200", .99)]))
        self.assertIsNone(self.approach.observe(5, 1.0, [self.plate]))
        self.assertIsNone(self.approach.observe(5, 1.1, [self.plate]))
        self.assertIsNone(self.approach.observe(6, 1.2, [self.plate]))
        self.assertEqual(self.approach.observe(7, 1.4, [self.plate]), 1.0)

    def test_ambiguity_and_low_confidence_reset_evidence(self):
        frames = [[self.plate], [self.plate], [self.plate, PlateRead(None)],
                  [self.plate], [PlateRead("WX120O", .2)], [self.plate], [self.plate]]
        for i, reads in enumerate(frames, start=1):
            self.assertIsNone(self.approach.observe(i, i / 5, reads))
        self.assertEqual(self.approach.observe(8, 1.6, [self.plate]), 1.2)

    def test_one_open_until_clear_even_after_reconnect(self):
        for i in range(1, 3):
            self.assertIsNone(self.approach.observe(i, i / 5, [self.plate]))
        self.assertIsNotNone(self.approach.observe(3, .6, [self.plate]))
        self.approach.reset_observations()
        for i in range(4, 7):
            self.assertIsNone(self.approach.observe(i, i / 5 + 5, [self.plate]))
        self.assertIsNone(self.approach.observe(7, 7, []))
        self.assertIsNone(self.approach.observe(8, 9.1, []))
        self.assertIsNone(self.approach.observe(9, 9.2, [self.plate]))
        self.assertIsNone(self.approach.observe(10, 9.4, [self.plate]))
        self.assertEqual(self.approach.observe(11, 9.6, [self.plate]), 9.2)

    def test_expired_reads_and_disabled_plate(self):
        self.assertIsNone(self.approach.observe(1, 0, [self.plate]))
        self.assertIsNone(self.approach.observe(2, .2, [self.plate]))
        self.assertIsNone(self.approach.observe(3, 3, [self.plate]))
        self.allowlist.set_enabled("WX120O", False)
        self.assertIsNone(self.approach.observe(4, 3.2, [self.plate]))
        self.assertIsNone(self.approach.observe(5, 3.4, [self.plate]))
        self.assertEqual(self.allowlist.entries(), [("WX120O", 0)])


class ReplayTests(unittest.TestCase):
    def test_paced_video_and_simulated_gate(self):
        import av
        import numpy as np

        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            clip = directory / "test.mp4"
            script = directory / "reads.json"
            db = directory / "allowlist.sqlite3"
            with av.open(clip, "w") as container:
                stream = container.add_stream("libx264", rate=5)
                stream.width = 320
                stream.height = 180
                stream.pix_fmt = "yuv420p"
                for n in range(9):
                    image = np.full((180, 320, 3), n * 20, dtype=np.uint8)
                    frame = av.VideoFrame.from_ndarray(image, format="bgr24")
                    container.mux(stream.encode(frame))
                container.mux(stream.encode())
            script.write_text(json.dumps({n: ["ABC123"] for n in range(1, 10)}), encoding="utf-8")
            argv = ["gate", "--db", str(db)]
            with patch("sys.argv", [*argv, "add", "ABC 123"]):
                self.assertEqual(main(), 0)
            with patch("sys.argv", [*argv, "run", "--file", str(clip),
                                    "--scripted-reads", str(script)]):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main(), 0)
            events = [json.loads(line) for line in output.getvalue().splitlines()]
            requests = [event for event in events if event["event"] == "would_open"]
            self.assertEqual(len(requests), 1)
            self.assertEqual(requests[0]["acknowledgement"], "simulated")
            self.assertEqual(events[-1]["decoded"], 9)
            self.assertGreaterEqual(events[-1]["wall_seconds"], 1.5)


if __name__ == "__main__":
    unittest.main()
