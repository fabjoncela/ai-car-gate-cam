"""Report RTSP delivery health independently of inference and gate decisions."""

import json
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event, Lock, Thread
from time import monotonic

MAX_SNAPSHOT_AGE = 5.0


class CameraHealth:
    def __init__(self, notice, *, outage_after=10.0, report_interval=30.0,
                 snapshot_path=None, clock=monotonic):
        self.notice = notice
        self.outage_after = outage_after
        self.report_interval = report_interval
        self.snapshot_path: Path | None = snapshot_path
        self.clock = clock
        self.lock = Lock()
        self.stop = Event()
        self.thread = Thread(target=self._watch, name="camera-health", daemon=True)
        self.started = clock()
        self.last_frame = None
        self.next_report = self.started
        self.interrupted = False
        self.outage_reported = False
        self.snapshot_error = False

    def __enter__(self):
        self.sample()
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()
        with self.lock:
            self._write_snapshot(self.clock(), "stopped")

    def _watch(self):
        period = min(1.0, self.outage_after / 4, self.report_interval)
        while not self.stop.wait(period):
            self.sample()

    def _age(self, now):
        return None if self.last_frame is None else now - self.last_frame

    def _gap(self, now):
        start = self.started if self.last_frame is None else self.last_frame
        return now - start

    def _fields(self, now):
        age = self._age(now)
        return {
            "seconds_since_last_good_frame": None if age is None else round(age, 3),
            "outage_after_seconds": self.outage_after,
        }

    def _flag_if_overdue(self, now):
        if self._gap(now) >= self.outage_after and not self.outage_reported:
            self.outage_reported = True
            self.notice("camera_outage", **self._fields(now),
                        outage_seconds=round(self._gap(now), 3))

    def frame(self):
        with self.lock:
            now = self.clock()
            self._flag_if_overdue(now)
            if self.interrupted or self.outage_reported:
                self.notice("camera_recovered", **self._fields(now),
                            gap_seconds=round(self._gap(now), 3),
                            prolonged=self.outage_reported,
                            first_good_frame=self.last_frame is None)
            self.last_frame = now
            self.interrupted = False
            self.outage_reported = False

    def disconnect(self):
        with self.lock:
            # Don't claim a recovery from a failed connection attempt at startup.
            if self.last_frame is not None:
                self.interrupted = True

    def sample(self):
        with self.lock:
            now = self.clock()
            self._flag_if_overdue(now)
            if self.outage_reported:
                status = "outage"
            elif self.last_frame is None:
                status = "starting"
            elif self.interrupted:
                status = "reconnecting"
            else:
                status = "healthy"
            if now >= self.next_report:
                self.notice("camera_health", status=status, **self._fields(now))
                self.next_report = now + self.report_interval
            self._write_snapshot(now, status)

    def _write_snapshot(self, now, status):
        if self.snapshot_path is None:
            return
        tmp = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                    dir=self.snapshot_path.parent) as f:
                tmp = Path(f.name)
                json.dump({"status": status, "observed_monotonic": now,
                           "last_frame_monotonic": self.last_frame,
                           **self._fields(now)}, f)
            tmp.replace(self.snapshot_path)
            self.snapshot_error = False
        except OSError as error:
            if not self.snapshot_error:
                self.notice("camera_health_snapshot_error", error=type(error).__name__)
            self.snapshot_error = True
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass


def snapshot_healthy(path, *, clock=monotonic):
    """A running container without a fresh decoder/monitor snapshot isn't healthy."""
    try:
        with path.open(encoding="utf-8") as source:
            raw = source.read(4097)
        if len(raw) > 4096:
            return False
        data = json.loads(raw)
        now = clock()
        tick = data["observed_monotonic"]
        frame = data["last_frame_monotonic"]
        limit = data["outage_after_seconds"]
        if not all(type(n) in (int, float) and isfinite(n) for n in (tick, frame, limit)):
            return False
        return (data["status"] == "healthy" and 0 <= frame <= tick <= now
                and now - tick <= MAX_SNAPSHOT_AGE and 0 <= now - frame < limit)
    except (OSError, ValueError, TypeError, OverflowError, KeyError):
        return False


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Check a recent RTSP camera health snapshot")
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    return 0 if snapshot_healthy(args.snapshot) else 1


if __name__ == "__main__":
    raise SystemExit(main())
