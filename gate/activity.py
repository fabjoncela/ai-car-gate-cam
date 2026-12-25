"""Small persistent, plate-free activity log shared by dashboard and recognition."""
from contextlib import closing
from pathlib import Path
import sqlite3
from time import time

EVENTS = {
    "plate_added", "plate_disabled", "simulation_enabled", "simulation_disabled",
    "demo_simulated", "demo_blocked", "recognition_would_open", "stream_interrupted",
    "recognition_started", "recognition_stopped", "recognition_error",
}


class Activity:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS activity ("
                       "id INTEGER PRIMARY KEY, at REAL NOT NULL, event TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS settings ("
                       "name TEXT PRIMARY KEY, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))")
            db.execute("INSERT OR IGNORE INTO settings VALUES ('simulation', 0)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=5)

    @staticmethod
    def _record(db, event):
        if event not in EVENTS:
            raise ValueError("unknown activity event")
        db.execute("INSERT INTO activity(at,event) VALUES (?,?)", (time(), event))
        # Bounded retention by count, no footage/plate text or credentials.
        db.execute("DELETE FROM activity WHERE id NOT IN "
                   "(SELECT id FROM activity ORDER BY id DESC LIMIT 1000)")

    def record(self, event):
        with closing(self.connect()) as db, db:
            self._record(db, event)

    def enabled(self):
        with closing(self.connect()) as db:
            return bool(db.execute("SELECT enabled FROM settings WHERE name='simulation'").fetchone()[0])

    def set_enabled(self, enabled):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE settings SET enabled=? WHERE name='simulation'", (int(enabled),))
            self._record(db, "simulation_enabled" if enabled else "simulation_disabled")

    def recent(self, limit=30):
        with closing(self.connect()) as db:
            return db.execute("SELECT at,event FROM activity ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def run_demo(self, demo):
        # Serialize toggle and demo across browser requests/processes.
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            enabled = db.execute("SELECT enabled FROM settings WHERE name='simulation'").fetchone()[0]
            if not enabled:
                self._record(db, "demo_blocked")
                return False
            result = demo()
            self._record(db, "demo_simulated" if result else "demo_blocked")
            return result
