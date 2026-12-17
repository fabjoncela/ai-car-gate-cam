# Part 1 context

The target is an HP ProDesk 600 G1 TWR with an i5-4570 and 8 GB of RAM. It runs Ubuntu and already hosts Jellyfin, Stremio, and Nextcloud in Docker. The intended gate deployment is a separate headless Compose service. The camera and ESP32 models are undecided. The driveway is quiet, with a few unrelated cars passing per week.

## What this implementation does

- Python uses PyAV/FFmpeg to read a paced video file or a persistent generic RTSP stream. Both use a replaceable latest frame. The RTSP reader uses TCP and clears its latest frame at disconnect. Stream URLs come from an environment variable and application errors redact the input.
- FastALPR runs locally through ONNX Runtime on the CPU with the 384-input plate detector and CCT-XS v2 OCR. The 256 detector can be selected for comparison. The first real recognizer run retrieves the pretrained weights if they are missing.
- Default behavior is direct recognition on a configured driveway crop at up to 5 samples per second. Motion mode uses downscaled OpenCV MOG2 with a timed recognition burst. An optional motion crop can extend ahead of the plate-reading zone. Once an approach fires, the pipeline continues checking for clearance even if motion stops.
- SQLite stores an enabled allowlist. The decision code requires three distinct frames and exact normalized agreement within two seconds. The default OCR confidence threshold is 0.8 per character when the model returns per-character scores. Decisions emit a unique, expiring simulated request and log `would_open`. The service never sends a gate command.
- Preview and recordings are unnecessary for running it. JSON logs include decisions, optional frame timing, and a CPU summary. Plate text is omitted from runtime events. Allowlist administration displays plate text when requested.

## Run a local replay

Use Python 3.11 or newer with the project installed in an isolated environment. These commands are examples for the future ProDesk benchmark. Use your own clip and enter the test plate locally.

```sh
python -m pip install .
ai-car-gate add 'WX 12345'
ai-car-gate list
ai-car-gate run --file clips/gate-5fps.mp4 --crop 0.20,0.35,0.85,0.95 --trace-frames
ai-car-gate run --file clips/gate-5fps.mp4 --crop 0.20,0.35,0.85,0.95 --mode motion
ai-car-gate disable 'WX 12345'
python -m unittest discover -s tests -v
```

Crop coordinates are left, top, right, and bottom as fractions of the image. Replay defaults to the full frame. RTSP requires an explicit crop. Replay-only `--scripted-reads` accepts a JSON object keyed by 1-based decoded frame numbers. Values are arrays of plate strings or nulls for detected but unreadable plates. This tests gate decisions without downloading models. Use the real recognizer for performance measurements.

For a generic RTSP test, set `GATE_RTSP_URL` privately and use `ai-car-gate run --rtsp --crop …`. For Docker, set `GATE_CROP` as well, then use `docker compose up --build gate`. Compose publishes no ports and stores the allowlist and model cache in named volumes. To administer the same allowlist, use `docker compose run --rm gate add 'WX 12345'`. For Docker-based replay, bind-mount the clip directory read-only and override the service command with `run --file /clips/gate-5fps.mp4` and the desired crop. Keep any local environment file and private footage out of Git.

## Benchmark without buying hardware

1. Use a phone or existing clips. Include an empty stretch, pedestrians, a passing authorized car, a turning authorized car, and an unauthorized car. Note the clip timestamp where each plate first becomes readable. Prepare 5 and 10 FPS H.264 files at the same resolution, using the same source clip and comparable encoding settings. Time those files at normal speed.
2. Record the ProDesk baseline with the gate stopped, once under its usual load and once during a confirmed Jellyfin transcode. Repeat the same playback for each trial. On Ubuntu, use `vmstat 1` for total host CPU, memory pressure, and swap activity, and `free -m` for available RAM. If running in Docker, sample `docker stats` for per-container CPU and memory. One fully used core is 25% of the four-core host.
3. Replay at 5 FPS in direct mode, then repeat with `--mode motion`. Repeat at 10 source FPS with the recognition sample limit held at five to isolate decode cost. Raise recognition sampling to 10 in a separate run if the plate is readable only briefly. Use the same crop in each comparison. If testing the smaller detector, compare it on the same footage with the same recognition rate.
4. Save JSON stdout only if needed for the comparison. The final `summary` includes process CPU seconds divided by elapsed wall time in `average_cpu_cores`, skipped frames, inferences, and simulated requests. It excludes model startup. Use `--trace-frames` in diagnostic runs. Compare `would_open.source_time` to the first readable timestamp on the same clip timeline and check the per-frame timings for processing delay. Measure empty intervals and arrivals separately or use separate clips for each. Check misses and false positives alongside CPU usage and whether Jellyfin stutters.
5. If a second LAN device is available, serve the same clip as RTSP from that device and use the live reader on the ProDesk. Test interruption and recovery. File replay covers local compute. Camera startup, actual end-to-end video delay, and night exposure remain Part 3 checks.

**Keep direct recognition** if playback stays smooth and the app makes timely decisions with sufficient headroom. **Enable motion mode** if idle inference competes with transcoding or causes skipped or late arrivals, provided replay shows motion mode still catches slow approaches. If decoding is the bottleneck, reduce the camera output rate while preserving enough readable frames or test Intel hardware-assisted H.264 decoding. A car detector is only worth adding if framing and approach tests still show nuisance or ambiguous decisions.

## Verification at this checkpoint

The Windows workspace tests cover paced H.264 replay, exact matches, repeated frames, ambiguous detections, low confidence, disabled plates, and preserving the opening latch across a simulated disconnect. The real FastALPR models ran on ONNX CPU and produced one simulated opening per synthetic 1080p clip in four smoke runs across 5 and 10 source FPS and both recognition modes. A separate static-then-motion replay with scripted reads verified that idle frames bypass inference and the simulated decision still fires. These runs establish integration on the development machine. The Ubuntu ProDesk benchmark, Docker execution, and RTSP test remain to be run on the target setup.

## Boundaries for Parts 2 and 3

- The ESP32 request contract will need authenticated transport and durable replay protection before live use. A remote that cycles through gate states requires fresh, independent fully closed feedback. The existing gate controller retains its safety functions.
- Clearance is currently inferred from sustained frames with no detected plate. A stationary plate obscured long enough could appear to leave. Validate this on real footage and add tracking or gate-state linkage before live use if the replay exposes it. A stream loss itself preserves an already-fired latch in memory. A process restart clears it.
- Frame freshness here measures time since decoding on the server. RTSP media timestamps alone do not establish wall-clock capture time. Test camera buffering end to end once the camera is chosen.
- The later remote is [fabjoncela/ai-car-gate-cam](https://github.com/fabjoncela/ai-car-gate-cam). This checkpoint uses local Git commits.


## Driveway direction and occupancy prototype (replay only)

Keep plate authorization, direction, and occupancy separate. FastALPR uses the small YOLO plate detector and CCT-XS v2 OCR on CPU. On the i5-4570 ProDesk, compare the existing `--detector-size 256` and `384` settings on the same daylight/night clips while Jellyfin is transcoding. Pick the smaller mode only if it still catches authorized arrivals on time. Do not add a full-scene model to every frame before measuring decode and inference headroom.

After mounting a fixed camera, mark the outside road, driveway approach before the gate, full gate movement/hazard area, and inside driveway. An outside-to-approach transition by the same vehicle track is an arrival candidate; a car staying on the road is not. Outside-to-inside and the reverse describe entry and exit. Direction is independent of occupancy: a stopped vehicle or a pedestrian moving either way can still be in the gate area. Do not choose image coordinates or infer movement from plate text before seeing the actual installation.

An authorized arrival needs three exact, agreeing, high-confidence plate reads on distinct samples of the same inbound track. Treat multiple candidate vehicles as ambiguous. After a simulated request, do not re-arm on loss of the plate or disappearance of a track. Require sustained, fresh observations that both the approach and gate area are clear. Start disarmed; reset on a gap, unhealthy frame, or frozen feed. Unknown is never clear. A moving gate, poor visibility, and occlusion may require a different camera angle or additional independent sensing.

**Not a closing interlock.** Camera observations are advisory only and never authorize gate movement or closing. Do not drive a toggle relay or send a close command from this prototype. Before any live integration, have a qualified installer verify the manufacturer's monitored obstruction and entrapment protections for the full movement area and confirm that the controller handles any needed stop/reversal independently. Use verified gate state and a dedicated open-only interface for any later integration. See [powered-gate safety guidance](https://www.hse.gov.uk/work-equipment-machinery/powered-gates/safety.htm).

### Try it without a camera

```sh
python -m gate.driveway_replay tests/fixtures/driveway-arrival.jsonl --allow DEMO123
python -m unittest discover -s tests -p 'test_driveway_replay.py' -v
```

Each JSONL row is one synthetic observation: monotonic seconds in `at`, a `healthy` flag, `gate_view` (`clear`, `occupied`, or `unknown`), an explicit `approach_clear` flag, and a list of tracks. Tracks carry a stable `id`, `kind` (`vehicle` or `person`), and `zone` (`outside`, `approach`, `gate`, or `inside`). A track can carry a `plate` and `confidence` for that sample only. The two clear inputs are explicit fixture observations, not inferences from missing boxes. This runner emits occupancy, direction events, and `would_open` for review; it reads no camera, drives no motor, and does not change the existing RTSP or file replay paths.

The fixture demonstrates an inbound vehicle with one simulated open. The tests include passing and exiting vehicles, multiple approaches, stopped/obscured tracks, pedestrians, and startup or stream gaps. After the camera is installed, validate direction/occupancy against annotated real footage, including glare, tailgating, blind spots and very slow approaches. Keep footage and real plates out of the repository.

## RTSP camera health

The RTSP reader reports health based on frames that decoded and reached the local frame buffer, independently of recognition. File replay does not start the camera monitor. There is no new network port or dependency, and the gate output remains simulated.

- `camera_health` reports `starting`, `healthy`, `reconnecting`, or `outage` and `seconds_since_last_good_frame` (null until the first frame). It logs at startup and every 30 seconds by default.
- `camera_outage` warns once per gap of at least 10 seconds, including a camera that never produces its first frame. `camera_recovered` marks the first usable frame after an interruption and includes the gap length. Short reconnects have a recovery event without a prolonged-outage warning.
- Compose reports the service as unhealthy if the RTSP stream is interrupted for consecutive probes, the last good frame is too old, or the health snapshot stops updating. Docker's health status is a signal, not a restart rule. Read it with `docker compose ps`; see the events with `docker compose logs -f gate`.
- Tune `GATE_CAMERA_OUTAGE_AFTER` or `GATE_CAMERA_HEALTH_INTERVAL` in Compose, or use `--camera-outage-after` and `--camera-health-interval` for a direct run.

A healthy stream means the server received usable decoded frames. It does not establish when the camera captured them, detect a camera sending a repeated image, verify recognition, or prove that a gate path is clear. These health events do not include the RTSP URL, video, or plate data.

## Planned phone dashboard and manual gate controls

**Status: plan only.** The current service reports camera health and simulates gate decisions. No live gate commands, web listener, or external route are part of this change.

### Phone screen

- Put verified gate position first: **Closed**, **Open**, **Opening**, **Closing**, or **Unknown / offline**. Read position and motion from the gate controller or independent feedback. Do not infer them from a camera, the last request, or elapsed time.
- Show controller connection and safety status separately from RTSP health. Use the existing health snapshot to show frame age, outages, and recovery. Mark stale readings clearly.
- Show two large buttons: **Open gate** and **Close gate**. In the first release they are simulated only. For live use, offer one explicit command, with the other disabled as appropriate. Confirm a close request separately. Disable movement requests when gate state or the required safeguards cannot be verified, and don't let repeated taps queue more commands.
- Show **Request sent**, **Accepted**, and **Position confirmed** as separate outcomes. If the response is uncertain, check the controller again instead of automatically resending.

### Access and safety

- Run as a separate loopback web service on the ProDesk and expose it **only through private [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve)**. Do not use Funnel or any public route. The owner's phone connects through Tailscale, including on cellular. Restrict access to the owner; enforce authorization on the server for every action and use expiring sessions. Keep the relay, controller API, and camera URL private.
- Use distinct, manufacturer-supported **open** and **close** commands and fresh controller feedback. A single toggle input is not a safe substitute. Start with open-only after supervised verification; keep close disabled unless a qualified gate installer confirms this particular installation is safe and supported for unattended remote closing. The controller's independent obstruction and entrapment protection must handle stopping/reversal and faults, even if the web service, camera, or network fails. A healthy camera or an image that looks clear cannot authorize closing. If a required view or feedback is stale, block the request. Keep the site's existing local stop and manual operation available. See [powered-gate safety guidance](https://www.hse.gov.uk/work-equipment-machinery/powered-gates/safety.htm).

### What to build next

1. **Read-only dashboard:** controller state when available, last good camera frame, and outage/recovery history. No live video or plate records on a public endpoint.
2. **Simulated controls:** test blocked/unknown state, dropped connection, double taps, expired requests, and authorization. Show why a button is disabled.
3. **Supervised rollout:** have the installer verify the interface, state feedback, protective devices, and behavior during faults. Validate opening first. If safe unattended closing cannot be established, leave **Close gate** local-only.
4. **Useful additions:** a short action log (who requested what, when, and the outcome), a local maintenance switch that disables remote actions, and an optional notification when the camera goes offline or the gate stays open longer than expected. A gate-left-open alert is not an automatic close command.

## Next improvements checklist

**Scope:** Planning only. Keep gate movement simulated (`would_open`) until supervised hardware verification. The live RTSP path currently matches plates without the replay prototype's vehicle direction logic.

### 1. Make one simulated request per confirmed arrival

**Effort:** Medium. Start with synthetic tracks, then validate with a fixed camera and real driveway footage.

- [ ] Expand replay cases for a car passing on the road, turning in, exiting, stopping with its plate obscured, backing out, backing in, and two closely spaced or overlapping vehicles.
- [ ] Use the same vehicle track across road → approach → gate → inside. Road-to-approach creates the candidate; passing or exiting does not. Judge direction of travel, not where the front of the vehicle points. Backing out cancels the candidate; clearly backing in can still qualify.
- [ ] Preserve the arrival state when a stopped car's plate disappears. Require fresh evidence before re-arming after a lost track or restart. Do not transfer an authorized plate to a second vehicle or use closing to stop a follower; record the ambiguity.
- [ ] Bring the replay arrival rules into the RTSP path in simulated mode. Verify one request for a clear authorized arrival and none for an ambiguous or unauthorized one. Measure false opens, missed arrivals, and time from the first readable plate to `would_open`.
- [ ] On the ProDesk, compare the 256 and 384 plate detectors and direct versus motion mode on the same cropped day/night clips while Jellyfin transcodes. Choose the lightest setting that still catches slow arrivals without affecting playback.

### 2. Define controller feedback and review physical protection

**Effort:** Medium for simulated feedback; hardware and installer effort depend on the gate model. Confirm compatibility before buying sensors.

- [ ] Define the read-only controller status: fully open, fully closed, moving and direction if supported, obstruction or safety fault, local/maintenance mode, and the age of the reading. Identify the controller model and supported feedback in its manual, then validate on the actual gate with the installer.
- [ ] Simulate stale feedback, stuck or contradictory limit signals, blocked/failed/disconnected sensors, and a lost command acknowledgment. Show **Unknown** when readings cannot establish position. Keep **request sent**, **controller accepted**, and **position confirmed** separate. Never automatically retry uncertain movement or replay a stale request after a reconnect.
- [ ] Have a qualified gate installer verify monitored obstruction and entrapment protection across the movement area and independent stop/reverse and fault handling. Use controller-compatible protection selected for this site; neither camera health nor a single beam proves the area is safe. If stopped vehicles are still hard to track, ask about a vehicle presence loop as a convenience input, not pedestrian protection. See [powered-gate safety guidance](https://www.hse.gov.uk/work-equipment-machinery/powered-gates/safety.htm) and a [vehicle-loop example](https://www.liftmaster.com/architect-resource-center/protecting-people-and-property).
- [ ] Keep **Close gate** local-only unless a qualified installer verifies the particular installation is safe and supported for unattended closing. Leave the controller's existing local controls and independent protections in charge.

### 3. Build the read-only phone dashboard, then simulate controls

**Effort:** Low to medium. Start with existing events and a simulated controller.

- [ ] Show gate position and reading freshness, plus separate camera, recognition, and controller status. Add **Why didn't it open?** with reasons such as passing vehicle, unreadable plate, camera offline, and stale controller state.
- [ ] Show the short action history and gate-left-open alert without auto-closing. Retain the local disable switch and add a maintenance pause for automatic opening without changing local operation.
- [ ] Serve privately through Tailscale Serve only, not Funnel. Before setup, verify current Serve and Funnel listeners and choose a distinct unused private HTTPS port and a separate loopback port without replacing existing routes.
- [ ] Test camera, recognition, and controller failures independently; the phone should report the specific cause. Verify fresh evidence is required after restart/reconnect. Add simulated Open/Close buttons only after the status view passes. Consider live opening only after supervised verification; closing remains behind the installer approval above.

**Defer:** A full-frame AI model running continuously, continuous cloud video, and auto-close timers.
