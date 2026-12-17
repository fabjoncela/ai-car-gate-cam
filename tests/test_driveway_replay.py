import json
from pathlib import Path
import subprocess
import sys
import unittest

from gate.driveway_replay import DrivewayReplay


def track(zone, identifier="car", kind="vehicle", plate="DEMO123", score=0.99):
    return {"id": identifier, "kind": kind, "zone": zone, "plate": plate, "confidence": score}


def frame(at, *tracks, healthy=True, view="clear", approach_clear=None):
    if approach_clear is None:
        approach_clear = not any(t["zone"] in ("approach", "gate") for t in tracks)
    return {"at": at, "healthy": healthy, "gate_view": view,
            "approach_clear": approach_clear, "tracks": list(tracks)}


class DrivewayTests(unittest.TestCase):
    def setUp(self):
        self.replay = DrivewayReplay(["DEMO123"])

    def step(self, *args, **kwargs):
        return self.replay.step(frame(*args, **kwargs))

    def approach(self):
        self.step(0)
        self.step(0.5)
        self.step(1, track("outside"))
        first = self.step(1.25, track("approach"))
        self.assertEqual(first["directions"], [{"track": "car", "event": "approaching"}])
        self.assertFalse(self.step(1.5, track("approach"))["would_open"])
        self.assertTrue(self.step(1.75, track("approach"))["would_open"])

    def test_one_open_despite_stopped_car_or_obscured_plate(self):
        self.approach()
        for i in range(8, 24):
            result = self.step(i / 4, track("approach", plate=None if i < 20 else "DEMO123"))
            self.assertFalse(result["would_open"])
            self.assertFalse(result["armed"])

    def test_disappearance_is_not_clear_and_fresh_exit_can_rearm(self):
        self.approach()
        for i in range(8, 16):
            self.assertFalse(self.step(i / 4, view="unknown", approach_clear=False)["armed"])
        self.step(4, track("gate"))
        self.assertEqual(self.step(4.25, track("inside"))["directions"],
                         [{"track": "car", "event": "entered"}])
        self.step(4.75)
        self.assertTrue(self.step(5.25)["armed"])
        self.step(5.5, track("outside", "next"))
        for t in (5.75, 6.0):
            self.assertFalse(self.step(t, track("approach", "next"))["would_open"])
        self.assertTrue(self.step(6.25, track("approach", "next"))["would_open"])

    def test_pedestrian_in_gate_overrides_clear_input(self):
        self.step(0)
        self.step(0.5)
        self.step(1, track("outside"))
        person = track("gate", "walker", "person", None)
        for i in range(5, 12):
            result = self.step(i / 4, track("approach"), person, approach_clear=True)
            self.assertEqual(result["occupancy"], "occupied")
            self.assertFalse(result["would_open"])

    def test_pedestrian_behind_car_keeps_gate_occupied(self):
        self.approach()
        self.step(2, track("gate"))
        result = self.step(2.25, track("inside"), track("gate", "walker", "person", None))
        self.assertEqual(result["occupancy"], "occupied")
        self.assertFalse(result["armed"])

    def test_two_vehicles_do_not_combine_evidence(self):
        self.step(0)
        self.step(0.5)
        self.step(1, track("outside"), track("outside", "other"))
        for i in range(5, 13):
            result = self.step(i / 4, track("approach"), track("approach", "other"))
            self.assertFalse(result["would_open"])
        self.assertFalse(self.step(3.25, track("approach"))["would_open"])

    def test_passing_and_exiting_vehicle_do_not_open(self):
        self.step(0)
        self.step(0.5)
        self.step(1)
        for i in range(5, 10):
            self.assertFalse(self.step(i / 4, track("outside", "passing"))["would_open"])
        self.step(2.5, track("inside"))
        result = self.step(2.75, track("gate"))
        self.assertEqual(result["directions"], [{"track": "car", "event": "exiting"}])
        for i in range(12, 17):
            self.assertFalse(self.step(i / 4, track("approach"))["would_open"])

    def test_restart_with_vehicle_already_in_approach_starts_disarmed(self):
        for i in range(8):
            result = self.step(i / 4, track("approach"))
            self.assertFalse(result["armed"])
            self.assertFalse(result["would_open"])

    def test_stream_gap_and_explicit_camera_fault_are_unknown(self):
        self.approach()
        for result in (self.step(3.25, track("gate")), self.step(3.5, healthy=False)):
            self.assertEqual(result["occupancy"], "unknown")
            self.assertFalse(result["armed"])
        self.assertEqual(self.step(3.75)["occupancy"], "unknown")
        self.step(4.25)
        self.assertEqual(self.step(4.75)["occupancy"], "clear")

    def test_duplicate_timestamps_and_ids_rejected(self):
        self.step(0)
        with self.assertRaises(ValueError):
            self.step(0)
        with self.assertRaises(ValueError):
            self.step(0.25, track("outside"), track("gate"))

    def test_low_confidence_and_plate_change_dont_complete_match(self):
        self.step(0)
        self.step(0.5)
        self.step(1, track("outside"))
        self.assertFalse(self.step(1.25, track("approach"))["would_open"])
        self.assertFalse(self.step(1.5, track("approach", score=0.79))["would_open"])
        self.assertFalse(self.step(1.75, track("approach"))["would_open"])
        self.assertFalse(self.step(2, track("approach", plate="OTHER"))["would_open"])
        self.assertFalse(self.step(2.25, track("approach"))["would_open"])

    def test_fixture_through_command_line(self):
        fixture = Path(__file__).parent / "fixtures" / "driveway-arrival.jsonl"
        result = subprocess.run(
            [sys.executable, "-m", "gate.driveway_replay", str(fixture), "--allow", "DEMO123"],
            capture_output=True, text=True, check=True,
        )
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([r["at"] for r in rows if r["would_open"]], [1.75])
        self.assertIn("occupied", [r["occupancy"] for r in rows])
        self.assertIn("unknown", [r["occupancy"] for r in rows])
        self.assertNotIn("DEMO123", result.stdout)


if __name__ == "__main__":
    unittest.main()
