"""Replay synthetic tracks without a camera, gate controller, or model."""
import argparse
from dataclasses import dataclass, field
import json
from math import isfinite
from pathlib import Path

from .decision import normalize_plate


ZONES = {"outside", "approach", "gate", "inside"}
ACTIVE = {"approach", "gate"}


@dataclass
class Vehicle:
    zone: str
    inbound: bool = False
    plate: str | None = None
    matches: list[float] = field(default_factory=list)


def number(value):
    return type(value) in (int, float) and isfinite(value)


def parse_sample(sample):
    at = sample["at"]
    healthy = sample["healthy"]
    view = sample["gate_view"]
    approach_clear = sample["approach_clear"]
    tracks = sample["tracks"]
    if (not number(at) or at < 0 or type(healthy) is not bool
            or view not in ("clear", "occupied", "unknown")
            or type(approach_clear) is not bool or not isinstance(tracks, list)):
        raise ValueError("invalid sample")
    ids = set()
    for track in tracks:
        identifier = track["id"]
        if (not isinstance(identifier, str) or not identifier or identifier in ids
                or track["kind"] not in ("vehicle", "person") or track["zone"] not in ZONES):
            raise ValueError("invalid or duplicate track")
        ids.add(identifier)
        plate = track.get("plate")
        score = track.get("confidence", 0)
        if ((plate is not None and not isinstance(plate, str))
                or not number(score) or not 0 <= score <= 1):
            raise ValueError("invalid plate observation")
    return at, healthy, view, approach_clear, tracks


class DrivewayReplay:
    """Consumes fixture observations; deliberately has no hardware output."""

    def __init__(self, allowed):
        self.allowed = {normalize_plate(p) for p in allowed}
        self.last = None
        self.gate_clear_since = None
        self.corridor_clear_since = None
        self.armed = False
        self.vehicles = {}

    def _output(self, at, occupancy, directions=(), would_open=False):
        return {"at": at, "occupancy": occupancy, "armed": self.armed,
                "directions": list(directions), "would_open": would_open}

    def step(self, sample):
        at, healthy, view, approach_clear, tracks = parse_sample(sample)
        if self.last is not None and at <= self.last:
            raise ValueError("sample times must be strictly increasing")
        gap = self.last is not None and at - self.last > 1.0
        self.last = at
        if not healthy or gap or view == "unknown":
            self.gate_clear_since = self.corridor_clear_since = None
            self.armed = False
            self.vehicles = {}
            return self._output(at, "unknown")

        gate_blocked = view == "occupied" or any(t["zone"] == "gate" for t in tracks)
        if gate_blocked:
            self.gate_clear_since = None
            occupancy = "occupied"
        else:
            if self.gate_clear_since is None:
                self.gate_clear_since = at
            occupancy = "clear" if at - self.gate_clear_since >= 1.0 else "unknown"

        if gate_blocked or not approach_clear or any(t["zone"] in ACTIVE for t in tracks):
            self.corridor_clear_since = None
        else:
            if self.corridor_clear_since is None:
                self.corridor_clear_since = at
            if at - self.corridor_clear_since >= 1.0:
                self.armed = True

        vehicles = {}
        directions = []
        in_approach = sum(t["kind"] == "vehicle" and t["zone"] == "approach" for t in tracks)
        would_open = False
        for track in tracks:
            if track["kind"] != "vehicle":
                continue
            identifier, zone = track["id"], track["zone"]
            previous = self.vehicles.get(identifier)
            current = Vehicle(zone)
            vehicles[identifier] = current
            if previous is None:
                continue
            pair = previous.zone, zone
            if pair == ("outside", "approach"):
                directions.append({"track": identifier, "event": "approaching"})
                current.inbound = True
            elif pair == ("approach", "approach"):
                current.inbound = previous.inbound
            elif pair == ("gate", "inside"):
                directions.append({"track": identifier, "event": "entered"})
            elif pair == ("inside", "gate"):
                directions.append({"track": identifier, "event": "exiting"})
            elif pair == ("approach", "outside"):
                directions.append({"track": identifier, "event": "returned_outside"})

            if not current.inbound or in_approach != 1:
                continue
            plate = track.get("plate")
            if plate is None or track.get("confidence", 0) < 0.8:
                continue
            try:
                current.plate = normalize_plate(plate)
            except ValueError:
                continue
            if previous.plate == current.plate:
                current.matches = [t for t in previous.matches if at - t <= 2.0]
            current.matches.append(at)
            if (self.armed and occupancy == "clear" and len(current.matches) >= 3
                    and current.plate in self.allowed):
                would_open = True
                self.armed = False

        # A missing track loses direction and OCR evidence; absence never asserts clearance.
        self.vehicles = vehicles
        return self._output(at, occupancy, directions, would_open)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path, help="synthetic JSONL file")
    parser.add_argument("--allow", action="append", required=True, help="synthetic plate (repeatable)")
    args = parser.parse_args()
    try:
        replay = DrivewayReplay(args.allow)
        with args.observations.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                try:
                    print(json.dumps(replay.step(json.loads(line))))
                except (KeyError, ValueError, TypeError) as error:
                    parser.error(f"line {line_number}: {error}")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
