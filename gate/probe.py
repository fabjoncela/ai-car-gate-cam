"""Bounded RTSP diagnostics that do not load ALPR models or print credentials."""

import json
from time import monotonic, process_time, sleep


def _rate(stream):
    try:
        value = float(stream.average_rate or 0)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return round(value, 3) if value > 0 else None


def _emit(event: str, **fields) -> None:
    print(json.dumps({"event": event, **fields}, separators=(",", ":")), flush=True)


def probe_rtsp(source: str, *, seconds: float = 30.0, stall_timeout: float = 5.0) -> int:
    """Decode RTSP for a bounded interval and report safe diagnostics.

    Returns 0 for a clean sample, 2 when frames arrived but the stream had
    interruptions, and 1 when no frames could be decoded.
    """
    import av

    started = monotonic()
    cpu_started = process_time()
    frame_count = 0
    interruptions = 0
    last_frame_at = None
    profiles = set()

    _emit("probe_started", seconds=round(seconds, 3),
          stall_timeout=round(stall_timeout, 3))

    while monotonic() - started < seconds:
        try:
            timeout = (min(10.0, stall_timeout), stall_timeout)
            with av.open(
                source,
                options={"rtsp_transport": "tcp"},
                timeout=timeout,
            ) as container:
                streams = [stream for stream in container.streams if stream.type == "video"]
                if not streams:
                    raise ValueError("no video stream")
                stream = streams[0]
                codec = stream.codec_context.name or "unknown"
                nominal_fps = _rate(stream)
                observed_profile = False

                for frame in container.decode(stream):
                    now = monotonic()
                    if now - started >= seconds:
                        break
                    if last_frame_at is not None and now - last_frame_at > stall_timeout:
                        interruptions += 1
                        _emit("probe_interruption", reason="frame_gap",
                              gap_seconds=round(now - last_frame_at, 3))
                    last_frame_at = now
                    frame_count += 1
                    width, height = frame.width, frame.height
                    profile = (codec, width, height, nominal_fps)
                    if profile not in profiles:
                        profiles.add(profile)
                        _emit("probe_video", codec=codec, width=width, height=height,
                              advertised_fps=nominal_fps)
                    observed_profile = True

                if monotonic() - started >= seconds:
                    break
                interruptions += 1
                last_frame_at = None
                reason = "stream_ended" if observed_profile else "no_frames"
                _emit("probe_interruption", reason=reason)
        except Exception as exc:
            if monotonic() - started >= seconds:
                break
            interruptions += 1
            last_frame_at = None
            # Decoder exceptions can contain the full URL, including credentials.
            _emit("probe_interruption", error_class=type(exc).__name__)

        remaining = seconds - (monotonic() - started)
        if remaining > 0:
            sleep(min(1.0, remaining))

    elapsed = max(0.001, monotonic() - started)
    cpu_seconds = process_time() - cpu_started
    status = "ok" if frame_count and not interruptions else (
        "warning" if frame_count else "failed"
    )
    _emit(
        "probe_summary",
        status=status,
        frames=frame_count,
        elapsed_seconds=round(elapsed, 3),
        decoded_fps=round(frame_count / elapsed, 3),
        interruptions=interruptions,
        average_cpu_cores=round(cpu_seconds / elapsed, 3),
        profiles=[
            {
                "codec": codec,
                "width": width,
                "height": height,
                "advertised_fps": nominal_fps,
            }
            for codec, width, height, nominal_fps in sorted(
                profiles, key=lambda item: (item[0], item[1], item[2])
            )
        ],
    )
    if not frame_count:
        return 1
    return 2 if interruptions else 0
