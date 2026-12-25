from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from gate.decision import OpenRequest
from gate.qiachip import QiachipSimulator, SimulatedStatus
from gate.qiachip_replay import replay


FIXTURE = Path(__file__).parent / "fixtures" / "qiachip-arrival.jsonl"


def healthy(at):
    return SimulatedStatus(at, online=True, authenticated=True, position="closed",
                           independent_feedback=True, open_only_verified=True,
                           safety_verified=True)


class QiachipTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "simulation.sqlite3"
        self.sim = QiachipSimulator(self.path)
        self.addCleanup(self.sim.close)

    def request(self, identifier, now=100, status=None, expires=None):
        return self.sim.request_open(
            OpenRequest(identifier, now + 2 if expires is None else expires),
            now, status,
        )

    def test_success_only_records_simulated_intent_and_duplicate(self):
        self.assertEqual(self.request("a", status=healthy(100)), "simulated_open_intent")
        self.assertEqual(self.request("a", status=healthy(100)), "duplicate")
        self.assertEqual(self.sim.db.execute(
            "SELECT request_id, outcome FROM qiachip_simulation").fetchall(),
            [("a", "simulated_open_intent")])

    def test_replay_and_cooldown_persist_across_restart(self):
        self.assertEqual(self.request("a", status=healthy(100)), "simulated_open_intent")
        other = QiachipSimulator(self.path)
        self.addCleanup(other.close)
        self.assertEqual(other.request_open(OpenRequest("a", 103), 101, healthy(101)), "duplicate")
        self.assertEqual(other.request_open(OpenRequest("b", 103), 101, healthy(101)), "cooldown")
        self.assertEqual(other.request_open(OpenRequest("b", 113), 111, healthy(111)), "duplicate")
        self.assertEqual(other.request_open(OpenRequest("c", 113), 111, healthy(111)), "simulated_open_intent")

    def test_expired_and_excessive_ttl_consumed(self):
        self.assertEqual(self.request("a", expires=100, status=healthy(100)), "expired")
        self.assertEqual(self.request("b", expires=103, status=healthy(100)), "invalid_expiry")
        self.assertEqual(self.request("a", status=healthy(100)), "duplicate")

    def test_missing_or_unverified_status_blocks(self):
        checks = [
            (None, "status_unknown"),
            (replace(healthy(98)), "stale_or_future_status"),
            (healthy(101), "stale_or_future_status"),
            (replace(healthy(100), online=False), "offline"),
            (replace(healthy(100), authenticated=False), "unauthenticated"),
            (replace(healthy(100), position="open"), "closed_position_unverified"),
            (replace(healthy(100), position="moving"), "closed_position_unverified"),
            (replace(healthy(100), position="unknown"), "closed_position_unverified"),
            (replace(healthy(100), independent_feedback=False), "closed_position_unverified"),
            (replace(healthy(100), open_only_verified=False), "open_only_unverified"),
            (replace(healthy(100), safety_verified=False), "safety_unverified"),
            (replace(healthy(100), transport_outcome="unexpected"), "invalid_transport_outcome"),
            (replace(healthy(100), online=1), "offline"),
        ]
        for i, (status, expected) in enumerate(checks):
            with self.subTest(expected=expected, status=status):
                self.assertEqual(self.request(f"r{i}", status=status), expected)
        self.assertEqual(self.sim.db.execute(
            "SELECT COUNT(*) FROM qiachip_simulation WHERE outcome='simulated_open_intent'"
        ).fetchone()[0], 0)

    def test_uncertain_outcome_latches_even_for_new_ids_after_restart(self):
        status = replace(healthy(100), transport_outcome="uncertain")
        self.assertEqual(self.request("a", status=status), "simulated_uncertain")
        other = QiachipSimulator(self.path)
        self.addCleanup(other.close)
        self.assertEqual(other.request_open(OpenRequest("a", 202), 200, healthy(200)), "duplicate")
        self.assertEqual(other.request_open(OpenRequest("b", 202), 200, healthy(200)), "uncertain_latched")

    def test_clock_regression_consumes_request(self):
        self.assertEqual(self.request("a", status=healthy(100)), "simulated_open_intent")
        self.assertEqual(self.request("b", now=99, status=healthy(99)), "clock_regressed")
        self.assertEqual(self.request("b", now=111, status=healthy(111)), "duplicate")

    def test_invalid_request_never_admitted(self):
        for identifier, now, expires in (("", 100, 102), ("a", float("nan"), 102),
                                     ("a", 100, float("inf")), ("a", True, 102)):
            self.assertEqual(self.sim.request_open(OpenRequest(identifier, expires), now,
                                                   healthy(100)), "invalid_request")

    def test_two_independent_connections_cannot_admit_same_id_twice(self):
        barrier = Barrier(2)
        def submit():
            other = QiachipSimulator(self.path)
            try:
                barrier.wait(timeout=5)
                return other.request_open(OpenRequest("race", 102), 100, healthy(100))
            finally:
                other.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: submit(), range(2)))
        self.assertCountEqual(results, ["simulated_open_intent", "duplicate"])

    def test_new_closed_feedback_required_even_without_cooldown(self):
        other = QiachipSimulator(self.path, cooldown=0)
        self.addCleanup(other.close)
        self.assertEqual(other.request_open(OpenRequest("a", 102), 100, healthy(100)),
                         "simulated_open_intent")
        self.assertEqual(other.request_open(OpenRequest("b", 102.5), 100.5, healthy(100)),
                         "feedback_not_renewed")


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "simulation.sqlite3"
        self.rows = [json.loads(line) for line in FIXTURE.read_text().splitlines()]

    def run_fixture(self, rows, allowed=("DEMO123",)):
        sim = QiachipSimulator(self.path)
        try:
            results = list(replay(rows, allowed, sim, "test-arrival"))
        finally:
            sim.close()
        self.assertTrue(all(e["simulation_only"] and not e["gate_command_sent"] for e in results))
        return [e for e in results if e["would_open"]]

    def test_recognition_to_simulated_qiachip_and_replay(self):
        first = self.run_fixture(self.rows)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["qiachip_result"], "simulated_open_intent")
        self.assertEqual(self.run_fixture(self.rows)[0]["qiachip_result"], "duplicate")

    def test_no_authorized_plate_means_no_command_attempt(self):
        self.assertEqual(self.run_fixture(self.rows, ("OTHER999",)), [])

    def test_missing_feedback_never_defaults_to_closed(self):
        for row in self.rows:
            row.pop("qiachip")
        self.assertEqual(self.run_fixture(self.rows)[0]["qiachip_result"], "status_unknown")

    def test_cli_is_offline_only(self):
        command = [sys.executable, "-m", "gate.qiachip_replay", str(FIXTURE),
                   "--allow", "DEMO123", "--ledger", str(self.path), "--run-id", "cli"]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        events = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertTrue(all(not event["gate_command_sent"] for event in events))
        self.assertEqual([e["qiachip_result"] for e in events if e["would_open"]],
                         ["simulated_open_intent"])
