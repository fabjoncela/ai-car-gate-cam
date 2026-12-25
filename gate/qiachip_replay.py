"""Run Part 2 against synthetic driveway and QIACHIP observations only."""
import argparse
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .decision import OpenRequest
from .driveway_replay import DrivewayReplay
from .qiachip import QiachipSimulator, SimulatedStatus


def replay(rows, allowed, simulator, run_id):
    planner = DrivewayReplay(allowed)
    for sample in rows:
        result = planner.step(sample)
        event = {**result, "simulation_only": True, "gate_command_sent": False}
        if result["would_open"]:
            now = result["at"]
            request = OpenRequest(
                uuid5(NAMESPACE_URL, f"qiachip-sim:{run_id}:{now}").hex, now + 2
            )
            # Missing or malformed fictional controller evidence fails closed.
            raw = sample.get("qiachip")
            try:
                status = SimulatedStatus(**raw) if isinstance(raw, dict) else None
            except TypeError:
                status = None
            event.update(request_id=request.request_id,
                         qiachip_result=simulator.request_open(request, now, status))
        yield event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("--allow", action="append", required=True)
    parser.add_argument("--ledger", type=Path, required=True,
                        help="SQLite simulation ledger; use a separate file per timeline")
    parser.add_argument("--run-id", required=True,
                        help="stable fixture ID; repeating it prevents duplicate intents")
    args = parser.parse_args()
    simulator = QiachipSimulator(args.ledger)
    try:
        with args.observations.open(encoding="utf-8") as source:
            rows = (json.loads(line) for line in source if line.strip())
            for event in replay(rows, args.allow, simulator, args.run_id):
                print(json.dumps(event))
    finally:
        simulator.close()


if __name__ == "__main__":
    main()
