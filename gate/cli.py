import argparse
from collections import Counter
import json
from math import isfinite
import os
from pathlib import Path
import sys
import sqlite3
from time import monotonic, process_time, time
from uuid import uuid4

from .activity import Activity
from .decision import Allowlist, Approach, GateOutput, OpenRequest, PlateRead
from .video import Video
from .vision import FastRecognizer, MotionTrigger, crop_image
from .probe import probe_rtsp


def emit(event, **fields):
    print(json.dumps({"event": event, "unix_time": time(), **fields}), flush=True)


class SimulatedGate:
    def request_open(self, request: OpenRequest) -> str:
        return "simulated" if time() < request.expires_unix else "expired"


def scripted_recognizer(path: Path):
    content = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(content, dict) or any(
        not key.isascii() or not key.isdecimal() or int(key) < 1
        or not isinstance(values, list)
        or not all(value is None or isinstance(value, str) for value in values)
        for key, values in content.items()
    ):
        raise ValueError("scripted reads must map frame numbers to lists of text or null")
    reads = {int(key): [PlateRead(value, 1.0) for value in values]
             for key, values in content.items()}
    return lambda _pixels, frame_id: reads.get(frame_id, [])


def run(args, allowlist: Allowlist):
    source = os.environ.get("GATE_RTSP_URL", "") if args.rtsp else args.file
    if args.rtsp and not source.startswith(("rtsp://", "rtsps://")):
        raise ValueError("set GATE_RTSP_URL to an RTSP or RTSPS URL")
    recognize = (scripted_recognizer(args.scripted_reads) if args.scripted_reads
                 else FastRecognizer(args.detector_size, args.threads))
    motion = MotionTrigger(args.motion_area, args.motion_hold) if args.mode == "motion" else None
    approach = Approach(
        allowlist, reads=args.reads, window=args.window,
        clear_after=args.clear_after, confidence=args.confidence,
    )
    output: GateOutput = SimulatedGate()
    stats = Counter()
    last_id = 0
    last_generation = None
    last_frame_at = float("-inf")
    next_sample = float("-inf")
    interval = 1 / args.fps
    sample_tolerance = min(0.025, interval / 5)
    motion_active = False
    activity = Activity(args.activity_db) if args.activity_db else None
    def notice(event, **fields):
        emit(event, **fields)
        if activity and event == "stream_interrupted":
            activity.record("stream_interrupted")
    if activity:
        activity.record("recognition_started")
    started = monotonic()
    cpu_started = process_time()
    try:
        with Video(source, notice=notice) as video:
            while (frame := video.next_frame(last_id)) is not None:
                stats["dropped"] += frame.frame_id - last_id - 1
                last_id = frame.frame_id
                if (frame.generation != last_generation
                        or frame.arrived_at - last_frame_at > args.max_age):
                    approach.reset_observations()
                    if motion:
                        motion.reset()
                    motion_active = False
                    next_sample = float("-inf")
                last_generation = frame.generation
                last_frame_at = frame.arrived_at
                if not video.current(frame, args.max_age):
                    stats["stale"] += 1
                    continue

                driveway = crop_image(frame.pixels, args.crop)
                if motion:
                    motion_pixels = (crop_image(frame.pixels, args.motion_crop)
                                     if args.motion_crop else driveway)
                    active = motion.active(motion_pixels, frame.arrived_at)
                    if active and not motion_active:
                        emit("motion_trigger", frame_id=last_id, source_time=frame.source_time)
                    if not active and motion_active and not approach.latched:
                        approach.reset_observations()
                    motion_active = active
                    if not active and not approach.latched:
                        stats["idle_skipped"] += 1
                        continue
                if frame.arrived_at < next_sample - sample_tolerance:
                    stats["rate_skipped"] += 1
                    continue
                next_sample = max(next_sample + interval, frame.arrived_at + interval - sample_tolerance)
                inference_start = monotonic()
                plates = recognize(driveway, last_id)
                finished = monotonic()
                stats["inferences"] += 1
                if args.trace_frames:
                    emit("inference", source=frame.source_id, frame_id=last_id,
                         source_time=frame.source_time,
                         arrival_offset_ms=round((frame.arrived_at - started) * 1000, 1),
                         recognition_end_offset_ms=round((finished - started) * 1000, 1),
                         inference_ms=round((finished - inference_start) * 1000, 1),
                         plate_count=len(plates))
                if not video.current(frame, args.max_age):
                    approach.reset_observations()
                    stats["stale"] += 1
                    continue
                first_match = approach.observe(last_id, frame.arrived_at, plates)
                if first_match is not None:
                    request = OpenRequest(uuid4().hex, time() + 2)
                    acknowledgement = output.request_open(request)
                    stats["would_open"] += 1
                    if activity:
                        activity.record("recognition_would_open")
                    emit("would_open", request_id=request.request_id, frame_id=last_id,
                         source_time=frame.source_time, acknowledgement=acknowledgement,
                         first_match_to_decision_ms=round((finished - first_match) * 1000, 1),
                         frame_arrival_to_decision_ms=round((finished - frame.arrived_at) * 1000, 1))
    except Exception:
        if activity:
            activity.record("recognition_error")
        raise
    finally:
        if activity:
            activity.record("recognition_stopped")
        elapsed = monotonic() - started
        cpu_seconds = process_time() - cpu_started
        emit("summary", wall_seconds=round(elapsed, 3), process_cpu_seconds=round(cpu_seconds, 3),
             average_cpu_cores=round(cpu_seconds / max(elapsed, 0.001), 3), decoded=last_id,
             **{key: stats[key] for key in (
                 "dropped", "stale", "idle_skipped", "rate_skipped", "inferences", "would_open"
             )})


def bounded(low, high, *, integral=False):
    def parse(value):
        number = int(value) if integral else float(value)
        if not isfinite(number) or not low <= number <= high:
            raise argparse.ArgumentTypeError(f"expected a number between {low} and {high}")
        return number
    return parse


def crop_arg(value):
    try:
        left, top, right, bottom = map(float, value.split(","))
        if 0 <= left < right <= 1 and 0 <= top < bottom <= 1:
            return left, top, right, bottom
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected left,top,right,bottom with increasing coordinates from 0 to 1")


def main():
    parser = argparse.ArgumentParser(description="Local plate recognition with a simulated gate")
    parser.add_argument("--db", type=Path, default=Path("data/allowlist.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("add", "disable"):
        commands.add_parser(command).add_argument("plate")
    commands.add_parser("list")
    probe = commands.add_parser("probe", help="diagnose GATE_RTSP_URL without loading ALPR")
    probe.add_argument("--seconds", type=bounded(5, 600), default=30.0,
                       help="probe duration (5–600 seconds; default: 30)")
    probe.add_argument("--stall-timeout", type=bounded(2, 30), default=5.0,
                       help="seconds without frames before reporting an interruption")
    reader = commands.add_parser("run")
    source = reader.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path)
    source.add_argument("--rtsp", action="store_true", help="read GATE_RTSP_URL")
    reader.add_argument("--scripted-reads", type=Path, help="test reads keyed by decoded frame number")
    reader.add_argument("--crop", type=crop_arg)
    reader.add_argument("--motion-crop", type=crop_arg)
    reader.add_argument("--mode", choices=("direct", "motion"), default="direct")
    reader.add_argument("--motion-area", type=bounded(0.001, 1), default=0.02)
    reader.add_argument("--motion-hold", type=bounded(0.2, 60), default=3.0)
    reader.add_argument("--fps", type=bounded(0.5, 30), default=5.0)
    reader.add_argument("--detector-size", type=int, choices=(256, 384), default=384)
    reader.add_argument("--threads", type=bounded(1, 32, integral=True), default=2)
    reader.add_argument("--reads", type=bounded(2, 10, integral=True), default=3)
    reader.add_argument("--confidence", type=bounded(0, 1), default=0.8)
    reader.add_argument("--window", type=bounded(0.2, 10), default=2.0)
    reader.add_argument("--clear-after", type=bounded(0.2, 60), default=2.0)
    reader.add_argument("--max-age", type=bounded(0.1, 5), default=1.0)
    reader.add_argument("--trace-frames", action="store_true")
    reader.add_argument("--activity-db", type=Path, help="optional plate-free dashboard activity database")
    args = parser.parse_args()
    if args.command == "run":
        if args.rtsp and args.crop is None:
            parser.error("--rtsp requires an explicit --crop")
        if args.rtsp and args.scripted_reads:
            parser.error("--scripted-reads is only available for replay")
        args.crop = args.crop or (0, 0, 1, 1)

    if args.command == "probe":
        source = os.environ.get("GATE_RTSP_URL", "")
        if not source.startswith(("rtsp://", "rtsps://")):
            emit("probe_failed", error_class="MissingRtspUrl")
            return 1
        try:
            return probe_rtsp(
                source,
                seconds=args.seconds,
                stall_timeout=args.stall_timeout,
            )
        except Exception as exc:
            # Decoder errors can contain the full URL, including credentials.
            emit("probe_failed", error_class=type(exc).__name__)
            return 1

    allowlist = Allowlist(args.db)
    try:
        if args.command in ("add", "disable"):
            allowlist.set_enabled(args.plate, args.command == "add")
        elif args.command == "list":
            for plate, enabled in allowlist.entries():
                print(f"{plate}\t{'enabled' if enabled else 'disabled'}")
        else:
            run(args, allowlist)
    except KeyboardInterrupt:
        return 130
    except (ValueError, RuntimeError, OSError, sqlite3.Error) as exc:
        # Avoid leaking decoder paths, credentials, or the input itself.
        if args.command == "run":
            emit("run_error", error=type(exc).__name__)
        else:
            print(str(exc), file=sys.stderr)
        return 1
    finally:
        allowlist.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
