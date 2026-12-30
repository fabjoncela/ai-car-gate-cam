"""Bounded RTSP diagnostics that do not load the ALPR models or print credentials."""

from time import monotonic, process_time, sleep


def _rate(stream):
    try:
        value = float(stream.average_rate or 0)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return round(value, 3) if value > 0 else None


def probe_rtsp(source: str, *, seconds: float = 30.0, stall_timeout: float = 5.0) -> int:
    """Decode a live RTSP feed for a bounded interval and report safe diagnostics.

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

    print(
        '{"event":"probe_started","seconds":%.3f,"stall_timeout":%.3f}' %
        (seconds, stall_timeout),
        flush=True,
    )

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
                        print(
                            '{"event":"probe_interruption","reason":"frame_gap",'
                            '"gap_seconds":%.3f}' % (now - last_frame_at),
                            flush=True,
                        )
                    last_frame_at = now
                    frame_count += 1
                    width, height = frame.width, frame.height
                    profile = (codec, width, height, nominal_fps)
                    if profile not in profiles:
                        profiles.add(profile)
                        print(
                            '{"event":"probe_video","codec":"%s","width":%d,'
                            '"height":%d,"advertised_fps":%s}' %
                            (codec, width, height,
                             "null" if nominal_fps is None else "%.3f" % nominal_fps),
                            flush=True,
                        )
                    observed_profile = True

                if monotonic() - started >= seconds:
                    break
                interruptions += 1
                last_frame_at = None
                reason = "stream_ended" if observed_profile else "no_frames"
                print(
                    '{"event":"probe_interruption","reason":"%s"}' % reason,
                    flush=True,
                )
        except Exception as exc:
            if monotonic() - started >= seconds:
                break
            interruptions += 1
            last_frame_at = None
            print(
                '{"event":"probe_interruption","error_class":"%s"}' %
                type(exc).__name__,
                flush=True,
            )

        remaining = seconds - (monotonic() - started)
        if remaining > 0:
            sleep(min(1.0, remaining))

    elapsed = max(0.001, monotonic() - started)
    cpu_seconds = process_time() - cpu_started
    status = "ok" if frame_count and not interruptions else (
        "warning" if frame_count else "failed"
    )
    print(
        '{"event":"probe_summary","status":"%s","frames":%d,'
        '"elapsed_seconds":%.3f,"decoded_fps":%.3f,"interruptions":%d,'
        '"average_cpu_cores":%.3f,"profiles":%s}' %
        (
            status,
            frame_count,
            elapsed,
            frame_count / elapsed,
            interruptions,
            cpu_seconds / elapsed,
            __import__("json").dumps(
                [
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
                separators=(",", ":"),
            ),
        ),
        flush=True,
    )
    if not frame_count:
        return 1
    return 2 if interruptions else 0
