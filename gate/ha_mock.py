"""Fictional Home Assistant entity snapshots. No HTTP client or service calls."""
from math import isfinite
from .qiachip import SimulatedStatus


def snapshot(entities, now):
    """Map TEST-ONLY entities to independent fictional status.

    Relay state never implies gate position. Missing/unavailable/malformed
    entities, expired timestamps, and future timestamps fail closed.
    """
    names = ("switch.mock_qiachip", "binary_sensor.mock_gate_closed",
             "binary_sensor.mock_open_only", "binary_sensor.mock_safety")
    readings = []
    for name in names:
        entry = entities.get(name) if isinstance(entities, dict) else None
        if not isinstance(entry, dict):
            return None
        at = entry.get("observed_at")
        if type(at) not in (float, int) or type(now) not in (float, int):
            return None
        try:
            if not isfinite(at) or not isfinite(now) or not 0 <= at <= now or now - at > 1:
                return None
        except OverflowError:
            return None
        if entry.get("state") not in ("on", "off"):
            return None
        readings.append(entry)
    relay, closed, open_only, safety = readings
    return SimulatedStatus(
        min(x["observed_at"] for x in readings),
        online=True, authenticated=False,  # no real authentication implemented
        position="closed" if closed["state"] == "on" else "unknown",
        independent_feedback=True,
        open_only_verified=open_only["state"] == "on",
        safety_verified=safety["state"] == "on",
    )
