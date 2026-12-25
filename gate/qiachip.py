"""Offline contract for the QIACHIP KR0548B-2CH-W integration.

No network transport, credentials, switch services, or physical outputs exist here.
Every observation is synthetic and every accepted request is only a simulation.
"""
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import re
import sqlite3

from .decision import OpenRequest


def finite_number(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True)
class SimulatedStatus:
    observed_at: float
    online: bool = False
    authenticated: bool = False
    position: str = "unknown"
    independent_feedback: bool = False
    open_only_verified: bool = False
    safety_verified: bool = False
    transport_outcome: str = "ok"

    def rejection(self, now):
        if (not finite_number(self.observed_at) or self.observed_at < 0
                or not 0 <= now - self.observed_at <= 1):
            return "stale_or_future_status"
        if self.online is not True:
            return "offline"
        if self.authenticated is not True:
            return "unauthenticated"
        if self.independent_feedback is not True or self.position != "closed":
            return "closed_position_unverified"
        if self.open_only_verified is not True:
            return "open_only_unverified"
        if self.safety_verified is not True:
            return "safety_unverified"
        if self.transport_outcome not in ("ok", "uncertain"):
            return "invalid_transport_outcome"
        return None


class QiachipSimulator:
    """Durable simulation ledger; no code path can move a gate.

    A caller supplies virtual time and explicit fictional hardware evidence.
    A valid request ID is consumed even on rejection; never retry the same ID.
    Uncertain outcomes latch the ledger closed, including across restart.
    """

    def __init__(self, path: Path, *, cooldown: float = 10):
        if not finite_number(cooldown) or cooldown < 0:
            raise ValueError("invalid cooldown")
        self.cooldown = cooldown
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=5)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS qiachip_simulation ("
            "request_id TEXT PRIMARY KEY, at REAL NOT NULL, "
            "expires REAL NOT NULL, observed_at REAL, outcome TEXT NOT NULL)"
        )
        self.db.commit()

    def close(self):
        self.db.close()

    def request_open(self, request: OpenRequest, now: float,
                     status: SimulatedStatus | None) -> str:
        if (not isinstance(request, OpenRequest)
                or not isinstance(request.request_id, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request.request_id)
                or not finite_number(now) or now < 0
                or not finite_number(request.expires_unix)):
            return "invalid_request"

        # Serialize checking and recording across independent processes.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            existing = self.db.execute(
                "SELECT outcome FROM qiachip_simulation WHERE request_id = ?",
                (request.request_id,),
            ).fetchone()
            if existing:
                return "duplicate"
            latest = self.db.execute("SELECT MAX(at) FROM qiachip_simulation").fetchone()[0]
            previous = self.db.execute(
                "SELECT at, observed_at FROM qiachip_simulation "
                "WHERE outcome = 'simulated_open_intent' ORDER BY at DESC LIMIT 1"
            ).fetchone()
            uncertain = self.db.execute(
                "SELECT 1 FROM qiachip_simulation WHERE outcome = 'simulated_uncertain' LIMIT 1"
            ).fetchone()
            observed_at = None
            if isinstance(status, SimulatedStatus) and finite_number(status.observed_at):
                observed_at = status.observed_at
            if latest is not None and now < latest:
                outcome = "clock_regressed"
            elif request.expires_unix <= now:
                outcome = "expired"
            elif request.expires_unix - now > 2:
                outcome = "invalid_expiry"
            elif uncertain:
                outcome = "uncertain_latched"
            elif not isinstance(status, SimulatedStatus):
                outcome = "status_unknown"
            elif (rejection := status.rejection(now)) is not None:
                outcome = rejection
            elif previous and now - previous[0] < self.cooldown:
                outcome = "cooldown"
            elif previous and status.observed_at <= previous[1]:
                outcome = "feedback_not_renewed"
            elif status.transport_outcome == "uncertain":
                outcome = "simulated_uncertain"
            else:
                outcome = "simulated_open_intent"
            self.db.execute(
                "INSERT INTO qiachip_simulation VALUES (?, ?, ?, ?, ?)",
                (request.request_id, now, request.expires_unix, observed_at, outcome),
            )
        return outcome
