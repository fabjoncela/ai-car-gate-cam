"""Summarize local recognition JSONL measurements; never controls the gate."""
import argparse
import json
from math import ceil, isfinite
from pathlib import Path


def summarize(rows):
    samples = []
    decisions = []
    summaries = []
    for row in rows:
        if row.get("event") == "inference":
            samples.append(row.get("inference_ms"))
        elif row.get("event") == "would_open":
            decisions.append(row.get("frame_arrival_to_decision_ms"))
        elif row.get("event") == "summary":
            summaries.append({k: row.get(k) for k in ("wall_seconds", "average_cpu_cores",
                "decoded", "dropped", "stale", "inferences", "would_open")})
    def stats(values):
        numbers = sorted(v for v in values if type(v) in (int, float) and isfinite(v) and v >= 0)
        if not numbers:
            return {"count": 0, "median_ms": None, "p95_ms": None}
        n = len(numbers)
        return {"count": n, "median_ms": (numbers[(n-1)//2]+numbers[n//2])/2,
                "p95_ms": numbers[ceil(.95*n)-1]}
    return {"inference": stats(samples), "decoded_frame_to_decision": stats(decisions),
            "runs": summaries, "capture_latency_measured": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    with args.log.open(encoding="utf-8") as source:
        print(json.dumps(summarize(json.loads(line) for line in source if line.strip()), indent=2))


if __name__ == "__main__":
    main()
