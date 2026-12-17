from dataclasses import dataclass
from pathlib import Path
from threading import Condition, Event, Thread
from time import monotonic


@dataclass(frozen=True, slots=True)
class Frame:
    source_id: str
    frame_id: int
    generation: int
    source_time: float | None
    arrived_at: float
    pixels: object


class Video:
    """Decode in a worker and publish a single, replaceable frame."""

    def __init__(self, source: Path | str, *, notice, camera_health=None):
        self.source = source
        self.live = isinstance(source, str)
        self.notice = notice
        self.camera_health = camera_health
        self.condition = Condition()
        self.stop = Event()
        self.thread = Thread(target=self._read, daemon=True)
        self.latest: Frame | None = None
        self.done = False
        self.failed = False
        self.generation = 0
        self.frame_id = 0

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=8)

    def next_frame(self, after: int) -> Frame | None:
        with self.condition:
            self.condition.wait_for(
                lambda: self.done or (self.latest is not None and self.latest.frame_id > after)
            )
            if self.latest is not None and self.latest.frame_id > after:
                return self.latest
            if self.failed:
                raise RuntimeError("could not read replay video")
            return None

    def current(self, frame: Frame, max_age: float) -> bool:
        with self.condition:
            return (
                self.generation == frame.generation
                and self.latest is not None
                and monotonic() - frame.arrived_at <= max_age
            )

    def _decode(self):
        import av

        options = {"rtsp_transport": "tcp"} if self.live else {}
        timeout = (4.0, 3.0) if self.live else None
        with av.open(self.source, options=options, timeout=timeout) as container:
            stream = container.streams.video[0]
            rate = float(stream.average_rate or 0)
            replay_start = monotonic()
            first_pts = None
            previous_offset = None
            for index, decoded in enumerate(container.decode(stream)):
                if self.stop.is_set():
                    break
                source_time = decoded.time
                if not self.live:
                    if source_time is not None and first_pts is None:
                        first_pts = source_time - (index / rate if rate > 0 else 0)
                    if source_time is not None:
                        offset = source_time - first_pts
                    elif rate > 0:
                        offset = 0 if previous_offset is None else previous_offset + 1 / rate
                    else:
                        raise ValueError("video needs timestamps or a known frame rate")
                    if previous_offset is not None:
                        offset = max(offset, previous_offset)
                    previous_offset = offset
                    if self.stop.wait(max(0, replay_start + offset - monotonic())):
                        break
                    if source_time is None:
                        source_time = offset
                arrived_at = monotonic()
                pixels = decoded.to_ndarray(format="bgr24")
                self.frame_id += 1
                with self.condition:
                    self.latest = Frame(
                        "rtsp" if self.live else "replay", self.frame_id, self.generation,
                        source_time, arrived_at, pixels,
                    )
                    self.condition.notify_all()
                if self.camera_health is not None:
                    self.camera_health.frame()
            if self.frame_id == 0 and not self.live:
                raise ValueError("video contains no decoded frames")

    def _read(self):
        try:
            while not self.stop.is_set():
                error = None
                try:
                    self._decode()
                except Exception as exc:
                    # FFmpeg exceptions may include the full stream URL.
                    error = type(exc).__name__
                if not self.live:
                    self.failed = error is not None
                    if error:
                        self.notice("video_error", error=error)
                    break
                if self.stop.is_set():
                    break
                with self.condition:
                    self.generation += 1
                    self.latest = None
                    self.condition.notify_all()
                if self.camera_health is not None:
                    self.camera_health.disconnect()
                self.notice("stream_interrupted", error=error or "end_of_stream")
                self.stop.wait(1)
        finally:
            with self.condition:
                self.done = True
                self.condition.notify_all()
