from collections import deque
from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3
from typing import Protocol


def normalize_plate(value: str) -> str:
    value = "".join(value.split())
    if not re.fullmatch(r"[A-Za-z0-9]{1,16}", value):
        raise ValueError("plate must contain 1 to 16 ASCII letters or digits")
    return value.upper()


class Allowlist:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS plates ("
            "plate TEXT PRIMARY KEY, enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)))"
        )
        self.db.commit()

    def close(self):
        self.db.close()

    def set_enabled(self, plate: str, enabled: bool):
        plate = normalize_plate(plate)
        with self.db:
            if enabled:
                self.db.execute(
                    "INSERT INTO plates VALUES (?, 1) ON CONFLICT(plate) "
                    "DO UPDATE SET enabled = 1", (plate,)
                )
            elif not self.db.execute(
                "UPDATE plates SET enabled = 0 WHERE plate = ?", (plate,)
            ).rowcount:
                raise ValueError("plate is not in the allowlist")

    def enabled(self, plate: str) -> bool:
        return self.db.execute(
            "SELECT 1 FROM plates WHERE plate = ? AND enabled = 1", (plate,)
        ).fetchone() is not None

    def entries(self):
        return self.db.execute("SELECT plate, enabled FROM plates ORDER BY plate").fetchall()


@dataclass(frozen=True, slots=True)
class PlateRead:
    text: str | None
    confidence: float = 0.0


@dataclass(frozen=True, slots=True)
class OpenRequest:
    request_id: str
    expires_unix: float


class GateOutput(Protocol):
    def request_open(self, request: OpenRequest) -> str: ...


class Approach:
    def __init__(self, allowlist: Allowlist, *, reads: int, window: float,
                 clear_after: float, confidence: float):
        self.allowlist = allowlist
        self.reads = reads
        self.window = window
        self.clear_after = clear_after
        self.confidence = confidence
        self.latched = False
        self.empty_since: float | None = None
        self.last_frame = -1
        self.candidate: str | None = None
        self.matches: deque[float] = deque()

    def reset_observations(self):
        # A stream gap is not evidence that the previous vehicle left.
        self.empty_since = None
        self.candidate = None
        self.matches.clear()

    def observe(self, frame_id: int, at: float, plates: list[PlateRead]) -> float | None:
        if frame_id <= self.last_frame:
            return None
        self.last_frame = frame_id

        if not plates:
            if self.empty_since is None:
                self.empty_since = at
            if at - self.empty_since >= self.clear_after:
                self.latched = False
                self.reset_observations()
            return None

        self.empty_since = None
        if self.latched:
            return None

        # Even a box with unreadable text makes a second plate ambiguous.
        plate = plates[0] if len(plates) == 1 else None
        candidate = None
        if plate and plate.text and plate.confidence >= self.confidence:
            try:
                candidate = normalize_plate(plate.text)
            except ValueError:
                pass
        if candidate != self.candidate:
            self.candidate = candidate
            self.matches.clear()
        if candidate is None:
            return None

        while self.matches and at - self.matches[0] > self.window:
            self.matches.popleft()
        self.matches.append(at)
        if len(self.matches) >= self.reads and self.allowlist.enabled(candidate):
            self.latched = True
            return self.matches[0]
        return None
