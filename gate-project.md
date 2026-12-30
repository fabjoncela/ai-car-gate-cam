# Smart gate project — current findings and next steps

## Objective
Control the existing sliding gate remotely from a phone and automatically open it for authorized license plates detected by camera AI running on the Ubuntu server. Optional facial recognition and custom dashboard integration are secondary goals; reliable position feedback and safe opening are required. Avoid unnecessary hardware purchases and preserve all existing safety functions.

## Confirmed from supplied photos and manual
- Motor: Benincà BULL624SW (label shows product code 959003503).
- Mains input: 115/230 V AC, 50/60 Hz; motor supply: 24 V DC.
- Motor enclosure rating: IP44; manual operating temperature: −20 to +50 °C.
- Accessory output: 24 V DC, 500 mA maximum total, not necessarily spare capacity.
- Energy-saving mode (ESA): manual says standby can begin within 240 seconds after operation and completion of timed functions when enabled.
- Actual controller terminal labels match the manual: SHIELD, ANT, COM, PP, STOP, PHOTO, BLINK, +24V, −, AUX.
- A QIACHIP smart switch is present in the installation area; its packaging is marked DC 5–48 V, two channels, Wi-Fi IEEE 802.11 b/g/n 2.4 GHz, Google Home and Alexa compatibility. The user confirms the app is eWeLink. Photos IMG_8030.jpeg and IMG_8031.jpeg identify the actual board as QIACHIP KR0548B-2CH-W.
- Photos show existing wiring at the controller, including accessory power terminals. Wire colors alone do not establish destinations. The switch is identified; exact end-to-end wiring remains unverified.

## Controller terminal reference
| Terminal | Function / intended use |
|---|---|
| SHIELD / ANT | Radio antenna connections; leave unchanged. |
| COM | Common for command inputs. |
| PP | Step-by-step gate command input; manual depicts normally open pushbutton to COM. Actual sequence depends on configuration. |
| STOP | Safety/stop input; do not modify or bypass. |
| PHOTO | Photocell safety input; do not modify or bypass. |
| BLINK | 24 V DC flashing warning lamp output; not a continuous power supply. |
| +24V / − | Accessory supply, subject to current budget and standby behavior. |
| AUX (two terminals) | Configurable auxiliary contact; manual lists SCA / second-channel options. Verify mode and electrical characteristics before using for feedback. |

## Revised plan: investigate QIACHIP first
The existing smart switch may already replace the ESP32 and relay for remote gate activation. Its presence is confirmed, but successful installation, wiring and operation are not yet confirmed. Do not buy duplicate hardware until tested.

If it provides a suitable isolated normally open dry contact with momentary/inching operation, it can potentially emulate the gate's PP pushbutton. The gate controller remains responsible for movement and safety. A second relay channel does not automatically provide separate open and close commands or position feedback.

| Capability | QIACHIP | ESP32 alternative |
|---|---|---|
| Phone remote activation | Likely; verify app and operation | Can implement |
| Open/close commands | Depends on PP sequence and controller configuration | Same limitation unless additional supported interface exists |
| Actual position feedback | Unknown; relay state is not gate state | Can implement with verified feedback or separate sensors |
| Local/offline control | Unknown | Can implement |
| Custom dashboard integration | Depends on exact model, API and local support | Can implement |

## Information still needed
- [x] Photograph actual QIACHIP device and identify PCB model and terminal labels.
- [x] Confirm eWeLink is the app.
- [ ] Verify wiring destinations with power isolated.
- [ ] Ask installer whether the switch is already installed, commissioned and paired; identify the app and account ownership.
- [ ] Confirm whether its output is voltage-free/dry contact, and whether NO/COM contacts are wired to gate PP/COM.
- [ ] Confirm momentary/inching mode, pulse duration supported by controller, and relay OFF behavior after reboot or power restoration.
- [ ] Verify PP operating sequence, automatic closing settings and behavior during movement; do not assume a toggle is a deterministic open or close command.
- [ ] Verify remote operation from phone, including outside home Wi-Fi, and whether physical remotes still work.
- [ ] Determine whether actual gate position is needed, and whether AUX/SCA provides useful status. If not, consider independent weather-rated position sensors. Never infer position from last command alone.
- [ ] Confirm ESA setting and whether accessory power remains available in standby; check actual spare current after existing accessories and startup loads.
- [ ] Check Wi-Fi coverage at the closed motor/enclosure location.
- [ ] If custom integration is wanted, identify supported API/local protocol, authentication, cloud dependence and behavior during internet outage.

## ESP32 fallback — previously considered shopping list
| Item | Specification / notes |
|---|---|
| ESP32 | HORNA XYS-style 30-pin development board shown, approximately 51 × 28 mm; USB connector and exact board variant to verify. |
| Screw terminal adapter | Aitver 30-pin ESP32 adapter, approximately 66 × 63 mm, advertised 26 mm header spacing. Verify actual header spacing and pin mapping before purchase. |
| Relay | DZQJ 5 V single-channel module, selectable high/low trigger. Seller specifies high trigger 3–5 V, low 0–1.5 V, trigger current 3–5 mA; maximum module current listed 190 mA. Verify actual 3.3 V compatibility and boot behavior. |
| DC converter | 12/24 V DC to 5 V 3 A step-down module, preferably bare-wire output for distributing 5 V to both boards, or USB-C if appropriate for ESP32 with a separate verified relay supply connection. Verify input voltage range and actual load. |
| Resistor | 10 kΩ, 1/4 W, 1% metal film; optional external GPIO pull-down for active-high relay control, subject to actual input circuit. Not a substitute for testing startup safety. |
| Enclosure | IP65 ABS 150 × 110 × 70 mm candidate; verify internal dimensions, mounting, cable bends and outdoor suitability. |
| Cable glands | IP-rated glands matching actual cable diameters and enclosure openings. |
| Wiring | Suitable insulated stranded low-voltage wire, ferrules where appropriate, mounting standoffs and secure terminals. Dupont jumpers optional for bench testing, not preferred for permanent outdoor wiring. |
| USB cable | Data-capable cable matching ESP32 connector, for initial programming. |

The 5 V relay variant is the intended fallback; 12 V and 24 V coil variants are not needed for the proposed 5 V supply. The converter's 3 A output rating does not mean the gate can supply that much power. Check the 24 V accessory budget and standby behavior first. Use an appropriate separate supply if necessary.

## Beginner implementation sequence (only if ESP32 is needed)
1. Connect ESP32 to computer with a data USB cable, away from the gate.
2. Install programming tools/drivers, identify the board and upload a simple test program.
3. Configure Wi-Fi and authenticated control; bench-test relay using a suitable 5 V supply and safe GPIO selection.
4. Verify relay stays off during boot, resets, updates, Wi-Fi loss and power restoration; commands must be bounded momentary pulses with no automatic replay.
5. Verify isolated relay contacts using a multimeter before connection to gate.
6. Have a qualified installer confirm supply, command wiring and safety systems; install in suitable enclosure with power isolated.
7. Test locally under supervision with clear gate travel, then test remote access and any feedback. Preserve existing remotes and photocells.

## Safety and security
- Gate controller contains exposed mains connections. Isolate mains and any backup battery before wiring or internal inspection; have a qualified gate technician handle final installation and live measurements.
- Do not connect mains, 24 V or ESP32 GPIO voltage to PP/COM; use verified voltage-free relay contacts for command input.
- Do not bypass STOP, PHOTO, limit switches, encoder or obstruction protection.
- Avoid unattended remote closing until the installer verifies safety protections and applicable requirements.
- Use authenticated access, avoid public unauthenticated endpoints, and distinguish command acknowledgement from actual gate movement/position.

## Current decision and limitations
Pause ESP32 purchases if not already ordered. First test the identified QIACHIP switch. If it meets all requirements, reuse it; add only missing functionality. ESP32 remains an optional fallback or feedback/integration device. No electrical measurements or live tests have been performed. The exact PCB model is now verified visually. The repository's existing Part 1 context and RTSP reader have been reviewed; live gate control and QIACHIP integration remain unverified. Purchase status is unknown. Findings are based on the supplied photographs, manual pages and conversation; seller specifications are not independently validated.


## Update — 2026-12-25: QIACHIP and server-first AI architecture

### Confirmed from the actual board photos
- PCB model: `KR0548B-2CH-W`; brand: QIACHIP; PCB marking: `20241225`.
- Two relays, each with NC, COM and NO terminals. PCB output labels: NC2, COM2, NO2, NC1, COM1, NO1.
- Power markings: `AC-DC 7-48V`, L/N, and `USB 5V`. Packaging says DC 5–48 V. These markings differ; do not infer AC compatibility or polarity. Installer must verify the exact revision's supply requirements. Never connect mains to this low-voltage input.
- Relay coil markings indicate 5 V; onboard circuitry already exists. No separate ESP32, relay or converter is needed for this switch if integration works.
- User confirms eWeLink. Exact firmware, device ID, LAN support, pairing status and actual relay wiring are not yet verified.
- Product-family information discussed earlier suggests inching and LAN control; exact revision compatibility is not established by the photographs.

### Preferred architecture
```text
IP camera (direct RTSP stream; ONVIF optional for discovery)
  -> Ubuntu server: video processing / plate OCR
  -> authorized plate matching + safety and position checks
  -> authenticated gate adapter (Home Assistant + SonoffLAN candidate)
  -> existing QIACHIP relay via LAN or supported cloud connection
  -> Beninca controller -> gate movement
```
The camera does not need to connect to the QIACHIP directly. The server makes the decision; the relay only issues a command. Prefer LAN operation, but cloud control may be a fallback if explicitly accepted. Do not expose gate controls publicly.

### Server and repository
- Existing HP ProDesk 600 G1, Intel i5-4570, 8 GB RAM, Ubuntu and Docker. Benchmark recognition alongside existing workloads before choosing frame rate/model; performance is not yet measured.
- Repository: https://github.com/fabjoncela/ai-car-gate-cam (main). `PART1_CONTEXT.md` documents simulated recognition requests (`would_open`); `gate/video.py` confirms direct PyAV/FFmpeg RTSP-over-TCP decoding with a single replaceable latest frame and reconnect handling. No live gate-control code was added or tested in this update.
- Candidate integration: https://github.com/AlexxIT/SonoffLAN — investigate exact device compatibility and supported Home Assistant setup; do not assume every eWeLink device works.
- Keep gate control behind an interchangeable adapter so ESP32 or another relay can be substituted only if necessary.

### Next steps in order
1. Finish installer commissioning; pair switch with eWeLink and verify supervised phone control. Ask installer to confirm PP/COM wiring, standby supply and safety systems.
2. Capture eWeLink Device Information and Settings: model, firmware, LAN control, inching, power-on state. Do not share passwords or device keys.
3. Put server and switch on the same reachable LAN (2.4 GHz for switch; server may be wired). Check discovery from Ubuntu:
   ```bash
   sudo apt install avahi-utils -y
   avahi-browse -rt _ewelink._tcp
   ```
   Discovery is read-only and does not move the gate. No results do not prove incompatibility; network segmentation or firmware may prevent discovery.
4. Test Home Assistant/SonoffLAN compatibility, starting with read-only discovery and state. Confirm local versus cloud transport, authentication and availability. Test a supervised momentary command only with installer-approved settings and clear gate travel; never blindly retry an uncertain command.
5. Identify camera model, RTSP/ONVIF support, stream credentials, placement, night lighting and plate readability. Run AI in detection/log-only mode first; measure false matches and server load.
6. Verify a dedicated open-only command, independent reliable gate-position feedback and controller behavior, in line with `PART1_CONTEXT.md`. Relay state is not gate position. AUX/SCA may be insufficient; independent sensors may be needed. Unknown position, stale status or unsafe conditions must block automatic activation.
7. Add allowlist, confidence and multi-frame checks, duplicate suppression, cooldown, authenticated access, audit log and manual disable. Plates can be copied; consider a second authorization factor for higher security. Facial recognition is optional, consent-based and not a prerequisite. Minimize retention of identifiable footage and plate data.
8. Verify power loss, network loss, reboot, repeated detections and uncertain command outcomes. No queued/replayed movement commands. Keep AI automatic opening disabled until supervised acceptance and safety checks pass. Do not implement AI-triggered closing.

### Purchase decision
Hold ESP32, relay, terminal adapter, converter, resistors and jumper wires. Enclosure and sensors only if needed. Camera and existing server remain the intended AI components. Existing QIACHIP is the preferred actuator, not a proven integration yet. If local/cloud control cannot be made reliable, revisit ESP32 or a supported dry-contact relay. No hardware purchases or live installation changes have been made.

## Camera selection — direct low-latency streaming

The camera model is still undecided. The Ubuntu ProDesk (i5-4570, 8 GB RAM) will handle license plate recognition locally; the camera only needs to provide sharp, timely video. The current RTSP reader in `gate/video.py` receives video directly, without screen recording, a camera app, or a cloud video relay.

| Specification | Priority / selection guidance |
|---|---|
| Local RTSP | Required for the existing live-stream implementation. Verify the exact model/firmware exposes a usable authenticated RTSP stream on the LAN without cloud dependency. |
| H.264 | Preferred for the existing CPU-based pipeline; confirm the camera can output it, not H.265-only or proprietary formats. |
| ONVIF | Preferred for discovery/configuration; it is not a substitute for verifying direct RTSP access. |
| Outdoor protection | IP65 minimum candidate; preferably IP66/IP67 with suitable installation and sealed connectors. |
| Resolution | Prefer 4–5 MP or higher when useful; usable plate pixel size, lens, exposure and optical quality matter more than the advertised megapixels. |
| Lens | Prefer adjustable varifocal (e.g. 2.8–12 mm) until the distance, angle and plate-reading zone are measured. A suitable fixed lens is also acceptable. |
| Day/night readability | Prioritize sharp plates on approaching cars, adjustable exposure/shutter and gain, adjustable IR or suitable lighting, and control of headlight glare. A generic night-vision claim is not proof of usable plates. |
| Network | Wired Ethernet/PoE preferred for predictable delivery; Wi-Fi acceptable if stable. Check whether PoE injector/switch or a separate power supply is required. |
| Video configuration | Adjustable frame rate, including 5–10 FPS where supported, bitrate, resolution and keyframe interval; low-latency mode and independent main/substreams are useful. |
| Storage | microSD optional for backup or event recordings. Continuous recording is not required for recognition; optional server-side clips/snapshots can be retained briefly with an explicit retention policy. |
| Built-in AI/cloud | Built-in recognition is unnecessary. No mandatory cloud subscription or app running to obtain local video. |

**Suggested shopping search:** `5MP PoE IP camera RTSP ONVIF H264 IP66 varifocal low latency`.

### Before buying and commissioning
- Check the exact model, datasheet/manual and seller confirmation; reject unsupported assumptions based on a marketing image. Confirm RTSP access, H.264, supported resolution/FPS combinations, power accessories and local/offline operation.
- Measure the approach distance, mounting angle and desired plate-reading zone before choosing the lens. Test day and night with real moving vehicles; preserve existing gate safety devices.
- Connect the camera to the same reachable LAN as the ProDesk and configure the RTSP URL privately via `GATE_RTSP_URL`; use `GATE_CROP` for the driveway crop. Never commit stream credentials or personal footage.
- Run `would_open` simulation only initially. Compare 5 and 10 FPS H.264 streams with the same crop and recognition sample rates; benchmark CPU/memory alongside normal services and Jellyfin transcoding. Tune resolution, bitrate, keyframe interval and exposure based on plate readability and latency.
- Measure capture-to-recognition delay with a visible timing reference and test camera/network interruption, frozen frames and recovery. Latest-frame decoding avoids a growing application-level inference backlog, but it does not eliminate camera, encoder or network buffering. No guaranteed latency is assumed.
- Follow `PART1_CONTEXT.md` for independent gate-state verification, dedicated open-only interface, authenticated replay-resistant commands and installer-verified safety before any live gate activation.

### Reusable camera evaluation prompt
Check whether this camera is suitable for my AI gate project using an Ubuntu HP ProDesk server (i5-4570, 8 GB RAM) for real-time license plate recognition. I need an outdoor IP65/IP66/IP67 camera with direct local RTSP streaming, H.264 encoding, preferably ONVIF support, low latency, preferably 4 MP or higher resolution, good daytime and nighttime license plate visibility, adjustable exposure/shutter speed, configurable FPS and bitrate, preferably a varifocal lens (2.8–12 mm) and Ethernet/PoE connectivity, although Wi-Fi is acceptable. A microSD slot is optional, built-in AI is unnecessary, and the camera must support local streaming without a mandatory cloud subscription. Check the supplied photo, research the exact model, identify missing specifications, and tell me whether it is worth buying.


## Part 2 checkpoint — QIACHIP simulation only

Part 2 now has an offline adapter contract for the existing QIACHIP KR0548B-2CH-W / eWeLink setup. Home Assistant/SonoffLAN remains the candidate for eventual device integration; the exact device firmware, supported local protocol, channel mapping, and authenticated API are not yet verified. No real device API, credentials, networking, physical relay pulse, or live activation switch is implemented. Part 1's live RTSP and file replay are unchanged and still emit simulated recognition requests.

| File | Purpose |
|---|---|
| `gate/qiachip.py` | Simulated QIACHIP status/command guard and persistent SQLite ledger |
| `gate/qiachip_replay.py` | Offline driveway-recognition fixture to simulated QIACHIP intent |
| `tests/fixtures/qiachip-arrival.jsonl` | Synthetic authorized-car approach with explicit fictional hardware status |
| `tests/test_qiachip.py` | Offline acceptance, failure, replay, persistence, concurrent duplicate and end-to-end simulation tests |

### Run on a computer without gate hardware

From the repository root, with Python 3.11+ (these simulation modules use only the standard library):

```sh
python -m gate.qiachip_replay tests/fixtures/qiachip-arrival.jsonl --allow DEMO123 --ledger data/qiachip-simulation.sqlite3 --run-id demo-arrival
python -m unittest discover -s tests -p 'test_qiachip.py' -v
```

Expected: one `would_open` decision with `qiachip_result: simulated_open_intent`, and every event has `simulation_only: true` and `gate_command_sent: false`. A repeat of the same run ID/timeline against the same ledger returns `duplicate`, not another intent. Use a separate simulation database for a new unrelated virtual timeline; never use it as a live authorization or real hardware ledger.

The simulator uses the fixture's relative time, not real device timestamps. It requires explicitly supplied synthetic authentication, online status, independent fresh fully-closed feedback, a verified open-only interface and verified safety. Missing, future, stale, moving, open or unknown status is rejected. A request expires after at most two seconds; the default ten-second cooldown and duplicate ledger survive a restart. Uncertain simulated transport outcomes latch the ledger closed, including across restart, rather than being retried. No simulated acknowledgement implies physical gate movement. The "authenticated" flag is fictional evidence for tests; real authenticated transport and replay protection are deferred.

### Remaining work before any live integration

- [ ] Confirm eWeLink app pairing, exact device firmware, LAN availability and read-only discovery from the Ubuntu server.
- [ ] Prove the exact QIACHIP variant works with the selected local integration; document supported entity/channel mapping and momentary behavior without using relay state as position.
- [ ] Obtain independent reliable gate-state feedback and a dedicated open-only interface; qualified installer must verify gate safety, power and stop/reversal protections.
- [ ] Design and test actual authenticated transport, durable command/replay contract, startup disarming, clock/freshness checks, failure recovery and explicit operator reconciliation of uncertain outcomes. Never use a toggle for AI movement or expose unauthenticated control.
- [ ] Verify real camera and ProDesk performance, incoming track/plate evidence and latency. Keep decision logging only until supervised acceptance.

Physical gate activation remains disabled by design. The existing simulation has no command sender, no live option, and no automatic close function.

### Part 2 verification
- All 13 new offline QIACHIP tests passed, including duplicate admission under concurrency and persistence across restart.
- Of 16 pre-existing tests, 15 passed; the paced video replay test was blocked by missing PyAV (`av`) in the development environment, and installing it was unavailable. Run the full suite with video dependencies on the target server before deployment.
- Python compilation and a direct synthetic replay passed. No hardware, network integration or real camera test was performed.

## Dashboard and offline preparation checkpoint

A private, simulation-only dashboard is now available in code. It uses Python's standard library, the same SQLite allowlist as Part 1, and a separate persistent plate-free activity database. It does not contain open/close routes, cloud credentials, a QIACHIP network transport, or a physical activation setting.

- `gate/dashboard.py`: authenticated responsive dashboard, add/disable/re-enable plates, simulation toggle (default off), independent fictional arrival demo, and recent activity. Gate/camera status is explicitly unverified; it is not derived from relay state.
- `gate/activity.py`: durable simulation settings and bounded activity history (last 1,000 events), with no plate text or footage in activity records. Part 1 recognition can optionally record starts, stops, interrupted streams, errors and simulated opening decisions with `--activity-db`. The demo toggle governs the fictional dashboard demo only; it does not start/stop Part 1 or enable anything physical.
- `gate/ha_mock.py`: pure mocked Home Assistant entity parser; independent closed-position and safety evidence must be present and fresh. It deliberately never asserts actual authentication or sends any service calls.
- `gate/benchmark_report.py`: summarizes existing JSONL trace logs with median/p95 inference and decoded-frame-to-decision delay. Capture-to-server latency still requires real camera timing; no performance numbers have been invented.
- `Dockerfile.dashboard` and `compose.dashboard.yaml`: optional lightweight dashboard container, no AI dependencies required, restart policy, shared allowlist/activity storage, non-root user, read-only container filesystem and loopback-only host port 8098. Existing recognition service remains simulation-only and can share activity logs.

### Run only the dashboard (no camera or QIACHIP needed)

From the repository root on the ProDesk, first create a strong, unique dashboard password in a private ignored directory. The password file is mounted into the container read-only; do not commit, print in logs, or reuse your other passwords.

```sh
umask 077
mkdir -p data
chmod 700 data
# Create once; don't overwrite an existing password.
test -f data/dashboard-password || openssl rand -hex 24 > data/dashboard-password
# Allow the non-root container user to read the Docker-mounted secret.
# The enclosing host directory remains private (0700).
chmod 644 data/dashboard-password
docker compose -f compose.yaml -f compose.dashboard.yaml up -d --build dashboard
```

Open `http://127.0.0.1:8098/` locally and sign in as `admin` using the password in that file. For phone access, configure a private HTTPS Tailscale Serve proxy to this loopback port only after checking existing Serve routes (the server already hosts other services). Do not use Funnel or expose the dashboard publicly. HTTP Basic authentication is suitable here only over loopback or a trusted HTTPS reverse proxy; it is not a substitute for TLS, tailnet ACLs or a public-facing authentication system. Forms use a CSRF token and credentials are not logged. No Tailscale configuration has been changed. No device access is needed for the dashboard demo.

Alternative local Python launch, without Docker:
```sh
python -m gate.dashboard --password-file data/dashboard-password
```

Enable the demo on the dashboard and press Run demo arrival. It uses a fictional DEMO123 car and an isolated temporary simulation ledger; it does not add the demo plate to the real allowlist or send any network requests. Saved plates and activity history persist separately.

### Benchmark and read-only preparation

Run the recording replay commands in PART1_CONTEXT.md with `--trace-frames`, saving stdout privately under `results/`. For example, once the AI dependencies and suitable footage are present:
```sh
mkdir -p results
ai-car-gate run --file clips/gate-5fps.mp4 --crop 0.20,0.35,0.85,0.95 --trace-frames > results/replay.jsonl
python -m gate.benchmark_report results/replay.jsonl
```
Compare the existing 5/10 FPS and direct/motion-mode benchmark scenarios on the ProDesk while monitoring Jellyfin. Real device detection, read-only Home Assistant connectivity, camera capture latency, and performance under actual load are still pending. Camera disconnection events are logged without exposing stream URLs. Facial recognition and notifications are deferred; they are not required for the plate workflow.

### Verification checkpoint

All 12 new tests passed, along with 28 earlier offline tests (40 passing total). One pre-existing paced-video test remains blocked by missing PyAV in this development environment. Python compilation and Compose YAML parsing passed. Docker is not installed in the test environment, and Chromium could not launch (browser binary unavailable), so container startup and actual mobile/desktop visual rendering are unverified. No camera, server, or gate was contacted; no deployment occurred. Resume with read-only QIACHIP discovery and real footage testing once available. Keep physical gate activation disabled.


## Dashboard-only live deployment checkpoint — 2026-12-25

The HP ProDesk Ubuntu server now runs the private, simulation-only dashboard from `ddc11890542b646efd12a8e3e222e156ea87fa85` (merged PR #4). The camera/recognition service is not started by this deployment, and no QIACHIP/eWeLink or physical gate connection is configured.

### Installation and private access

- The dedicated Compose project uses `compose.yaml` and `compose.dashboard.yaml`, building and starting only the `dashboard` service with `--no-deps`. The dashboard uses `Dockerfile.dashboard`; the recognition service and its AI models are not needed.
- The host publishes dashboard HTTP only on loopback port **8098**. Tailscale Serve proxies the root path of a separate private HTTPS listener on port **8099** (not Funnel). A dedicated root route is needed because dashboard forms and stylesheet use root-relative URLs; no existing dashboard route is replaced.
- Authorized Tailscale clients can use the server's private tailnet HTTPS hostname and designated port. Do not publish the private hostname, addresses, login details or any credentials in GitHub.
- HTTP Basic authentication is required in addition to private tailnet access. The unique random password is stored in the ignored `data/dashboard-password` file with mode `0600` inside an owner-only host directory (`0700`) and mounted into the non-root container read-only as a Docker Compose secret. It is not embedded in the image or committed. Use the existing credential over HTTPS only and do not put it on a command line or in logs.
- Named Docker volume storage keeps the SQLite allowlist and bounded, plate-free activity history persistent. The service uses `restart: unless-stopped`, a read-only root filesystem, no added capabilities, no-new-privileges, and a bounded writable `/tmp` tmpfs for the fictional simulator ledger (the PR #4 fix). The tmpfs holds no real plate list or hardware state.

### Acceptance tests

- PR #4: all 12 dashboard unit tests passed and the [GitHub-hosted Docker smoke](https://github.com/fabjoncela/ai-car-gate-cam/actions/runs/51835536921) verified authentication, plate management, synthetic arrival and persistence through container recreation.
- On the actual ProDesk private HTTPS dashboard: unauthenticated/wrong-password requests rejected, invalid CSRF rejected, test plate add/disable/re-enable verified, simulated arrival recorded without a physical command, activity history and stylesheet verified, and unsupported opening route rejected. The demo was disabled afterward.
- An authorized Windows tailnet peer reached private HTTPS and received the expected authentication challenge.
- The dashboard container was restarted (not the host). The test plate, activity history and disabled simulation setting persisted. The exact synthetic test plate was removed afterward; no real plates were added, and plate-free test activity was retained.
- All 23 original container IDs remained running and unchanged. Docker, Tailscale and SSH remained active, with Docker and Tailscale enabled at boot. Existing Serve/Funnel routes were preserved; only the new private dashboard listener was added. The existing Cafe private HTTPS route and the existing HTTPS service on port 10000 both returned HTTP 200.
- The pre-existing media-dashboard and Seerr unhealthy statuses remained unchanged. An existing public Funnel root on port 443 returned HTTP 502 after the test; there was no baseline HTTP response recorded for that endpoint, so no new failure or complete health claim can be established. Its existing route was not modified.
- Automatic startup is configured through the restart policy plus enabled Docker/Tailscale services. A complete ProDesk reboot was not performed; actual boot-time availability remains untested.

### Still pending

- Confirm end-to-end sign-in from an iPhone or another authorized client if not already tested; exact private URL and credentials are delivered privately, not in this repository.
- Camera choice/purchase, real stream setup and recognition latency benchmarking remain pending. QIACHIP discovery, physical wiring, verified position feedback, dedicated open-only interface and installer-approved physical commissioning remain unverified.
- No real gate activation, QIACHIP commands, network hardware integration or autonomous movement is authorized by this deployment. Keep real activation disabled.

### Optional Tailscale identity login (no dashboard password prompt)

Basic authentication remains the default and rollback mode. For an installation already verified as a private Tailscale Serve endpoint, the standalone `compose.dashboard.tailnet.yaml` uses the same Compose project name and named `data` volume. It runs only the dashboard with host networking and binds strictly to `127.0.0.1:8098`, with no Docker port publishing. The existing password file remains unchanged for rollback.

1. Confirm the exact private Serve HTTPS authority (hostname with the listener port when non-default), the local loopback target, and that Funnel is **not** enabled on the dashboard listener. Keep existing Serve/Funnel routes unchanged.
2. Store only the exact approved Tailscale account login(s), one per line, in ignored `data/dashboard-tailnet-users`; restrict its host directory and file to the deployment owner while allowing the non-root container to read the mounted secret. Do not commit identity details or credentials. Do not automatically allow other accounts or external shared nodes.
3. Set `GATE_DASHBOARD_SERVE_HOST` locally to the actual private HTTPS authority, then run `docker compose -p <existing-project> -f compose.dashboard.tailnet.yaml up -d --build --no-deps dashboard`. Reuse the exact existing project name to preserve data. No gate/recognition service is started.
4. Verify HTTPS from an approved tailnet peer opens the dashboard without a password prompt. Missing, duplicate, malformed or unapproved identity, unexpected Host, and non-loopback backend requests are rejected. The identity comes from trusted Tailscale Serve, which strips client-supplied identity headers before providing the actual Tailscale identity; see [Tailscale Serve identity headers](https://tailscale.com/docs/features/tailscale-serve#identity-headers). This is not a general-purpose header-auth proxy: local processes on this trusted host could forge headers, so keep the listener local and never forward it via any other proxy or Funnel. CSRF protection and the simulation-only contract remain unchanged.
5. To restore Basic authentication, use the original `docker compose -p <existing-project> -f compose.yaml -f compose.dashboard.yaml up -d --build --force-recreate --no-deps dashboard` with the same project name and original password secret. Verify the login prompt and data; do not delete the named volume.

The test fixtures simulate trusted identity headers from loopback; they do not establish actual Serve identity forwarding on a real tailnet. Verify the real private endpoint and owner identity before replacing a working installation.

## Passwordless owner-only live deployment checkpoint — 2026-12-25

The optional Tailscale Serve identity mode is now active on the existing ProDesk installation, replacing the extra HTTP Basic password prompt for the approved owner's authorized Tailscale devices. The earlier Basic deployment checkpoint above records the original installation, not the current authentication mode. The tested software revision is `c3867d5c4dc850c4a8b17f19fd92690bc3ef3da6` (merged PR #6); the [hosted Docker CI run](https://github.com/fabjoncela/ai-car-gate-cam/actions/runs/51838202532) and all 18 dashboard tests passed. The test suite covers both authentication modes, rejection cases and persistence through a switch back to Basic.

- The existing `ai-gate-dashboard` project now uses standalone `compose.dashboard.tailnet.yaml` with host networking, strictly loopback-only `127.0.0.1:8098`, no published Docker ports, read-only filesystem and `restart: unless-stopped`. The private HTTPS Serve listener on port 8099 and every existing Serve/Funnel route remain unchanged; the dashboard is not published via Funnel.
- Only the owner's verified Tailscale account is approved. Tagged devices and other unapproved identities are not included. The exact Serve authority and account allowlist are server-local configuration; the configuration, allowlist and retained Basic password file are owner-only mode `0600`. No identity, hostname, credential or private network identifier is stored in this repository.
- Real owner Windows peer acceptance: HTTPS dashboard and stylesheet returned 200 without credentials. An incoming incorrect identity header was stripped by Serve and the authenticated owner identity supplied (200); this is not a claim that arbitrary local processes cannot forge headers. Direct tailnet access to port 8098 was unreachable. Local backend requests missing an identity, using an unapproved identity, or using a wrong Host returned 403. An invalid CSRF request returned 403, and the unsupported `/open` route returned 404.
- Both persisted database hashes were unchanged across deployment. Unrelated Docker container IDs and the Serve/Funnel configuration were unchanged. Automatic restart remains configured; the server was not rebooted for this update.
- Simulation remains off and physical gate activation remains disabled. No QIACHIP commands were sent, no camera or recognition service was started, and no gate hardware was contacted. The owner can open the existing private HTTPS link while connected using an authorized personal Tailscale device, without entering a separate dashboard password. An iPhone-specific visual test remains for the owner if desired.

### Recovery to the original password prompt

From the existing installation's repository directory, use the original project name and retained password secret:

```sh
docker compose -p ai-gate-dashboard -f compose.yaml -f compose.dashboard.yaml up -d --build --force-recreate --no-deps dashboard
```

Verify that the original HTTPS endpoint presents the Basic authentication challenge, accepts the retained password, and still has its existing plate list and activity history. Do not delete the named volume, remove the original password secret or alter existing Serve/Funnel routes. The host running the local backend remains a trust boundary in Tailscale identity mode; keep the backend loopback-only and reachable solely through the trusted private Serve route.

## Potential manual Open and Close dashboard integration paths

The private dashboard is deployed and simulation-only. The following are alternatives to investigate for future manual gate control; none currently authorizes live movement.

| Option | Proposed route | Trade-offs and remaining checks |
|---|---|---|
| 1. Existing QIACHIP via local eWeLink integration | Dashboard → ProDesk → Home Assistant/eWeLink LAN integration (or a compatible SonoffLAN integration) → QIACHIP KR0548B-2CH-W | Preferred first because the hardware is already present. Verify the exact firmware and support for LAN mode, installed channel mapping, isolated dry-contact output, pulse/inching behavior, reboot behavior and actual PP/COM wiring. See [eWeLink/Home Assistant](https://ewelink.cc/ewelink-works-with-home-assistant/) and [LAN Control](https://help.ewelink.cc/hc/en-us/articles/61863581103513-How-Does-LAN-Control-Work). |
| 2. Supported eWeLink cloud integration | Authenticated server-side supported integration/API → eWeLink cloud → QIACHIP | Fallback if local control is unavailable. Depends on internet access, service availability and command latency; timeouts and ambiguous acknowledgments must not cause replay. Exact device/API support is unverified; credentials stay server-local. |
| 3. Official Benincà Q.BE accessory | ProDesk → Ethernet/MQTT interface → compatible Benincà controller | The manufacturer lists the [BULL624SW](https://www.beninca.com/en/product/automations-for-sliding-gates/bull624sw.html) as prepared for Q.BE, whose [official product page](https://www.beninca.com/en/q-be.html) describes local browser/MQTT control and input/alarm status. Promising for controller feedback; verify exact control-unit revision, accessory availability, supported firmware commands and whether actual gate position and distinct Open/Close are available. Do not assume every status value is reliable position feedback. |
| 4. ESP32 with isolated relay | Authenticated local integration → ESP32 → installer-verified isolated dry-contact relay, with independent verified position feedback | Fallback if existing QIACHIP cannot provide reliable integration. Requires appropriately rated hardware, safe power and boot behavior, verified input wiring and sensors where needed, and bench/installer acceptance before movement. |
| 5. eWeLink phone app automation or deep link | Dashboard opens the existing app or attempts to automate its UI | Least preferred; opening the app does not guarantee control, and UI automation is fragile with updates, lock state, connectivity, and uncertain acknowledgment. Prefer a supported local or cloud integration instead of automating taps. |

### Safety and acceptance before physical controls

- The CP.B24-SW PP input is step-by-step; a relay pulse is not inherently a dedicated Open or Close command. Determine actual controller configuration and installer-approved command behavior. Do not label two identical toggles as separate commands.
- Require independent fresh verified gate-state feedback (open/closed/moving/unknown), verified directional command support and qualified installer confirmation of installation, photocells, stop/reversal and obstruction protections. With unknown state, stale feedback, uncertain outcome or unsafe conditions, commands must be blocked; no queued/replayed requests or automatic retries.
- Keep manual controls private to the existing authorized Tailscale route with explicit user action and distinguish a requested operation from confirmed physical state. Preserve all existing controls and safety systems. Do not implement AI-triggered closing or silently substitute an unverified toggle. Any prospective physical command requires supervised commissioning and separate approval.
- Physical and network gate activation remains disabled. No device requests, commands, physical wiring changes, credentials, or new deployment are part of this documentation checkpoint.


## Camera decision update — Xiaomi Outdoor Camera CW700S (2026-12-30)

### Identification and documented specifications
- The supplied retail-box photo identifies the camera as **Xiaomi Outdoor Camera CW700S**, model **MJSXJ06HL**. go2rtc's Xiaomi model identifier for this model is **isa.camera.700sa**.
- Xiaomi documents 2560 × 1440 video (4 MP), H.265 encoding, IP66 protection, dual wide/telephoto lenses with hybrid zoom, 2.4 GHz Wi-Fi, wired Ethernet, microSD (8–256 GB) and Xiaomi NAS storage. Xiaomi advertises plate visibility at 30 m; this is not an ALPR accuracy guarantee.
- Ethernet is RJ45 100 Mbps and **does not support PoE**. Camera power is 12 V / 1 A. The supplied power adapter is not waterproof and must stay indoors or inside an appropriate weatherproof enclosure. Properly seal the camera's cable connections as instructed by Xiaomi.
- Xiaomi’s published specs/manual do not document native RTSP or ONVIF, H.264 output, or manual shutter/exposure, bitrate and frame-rate controls. Treat those features as unavailable unless verified on the exact firmware.
- Sources: [Xiaomi product page](https://www.mi.com/global/product/xiaomi-outdoor-camera-cw700s/), [Xiaomi CW700S FAQ](https://www.mi.com/global/support/faq/details/KA-488043/), [go2rtc Xiaomi model list](https://go2rtc.org/internal/xiaomi/DEVICES.html).

### Compatibility with this repository
- **The current reader accepts a CW700S feed through a bridge.** `gate/video.py` opens a live URL with PyAV/FFmpeg and RTSP/TCP. The CLI reads the address from `GATE_RTSP_URL`; Docker Compose already passes that variable to the gate service. FastALPR receives decoded frames through the existing vision pipeline. No CW700S-specific Python decoder is required if go2rtc produces a usable RTSP stream.
- The proposed path is: **CW700S → go2rtc Xiaomi source (CS2) → go2rtc local RTSP output → gate service `GATE_RTSP_URL` → FastALPR**. go2rtc lists model `isa.camera.700sa` and supports Xiaomi local-network connections plus RTSP restreaming.
- This is an integration path, not a completed deployment. The repository currently has no go2rtc service/configuration, no paired Xiaomi account, and no live test from this camera. The gate service still emits simulated `would_open` results; camera integration does not enable physical gate commands.

### Suggested local deployment wiring (not yet applied)
- Add a pinned go2rtc container to the deployment Compose configuration. go2rtc's documentation recommends host networking for camera transports such as UDP. Keep go2rtc's configuration and Xiaomi account/session material in the already ignored `data/` directory; never commit account credentials or generated config.
- Configure go2rtc's RTSP listener on port 8554. Keep its management API bound to host loopback (port 1984) and access it only locally or through a controlled SSH tunnel. Pair the Xiaomi account using go2rtc's setup flow and select the CW700S.
- Because the current `gate` container uses Compose's bridge network while go2rtc would use host networking, map `host.docker.internal:host-gateway` for the gate service and set a private, untracked environment value such as `GATE_RTSP_URL=rtsp://host.docker.internal:8554/cw700s`. Set `GATE_CROP` to the measured plate-reading region. Verify from inside the gate container that the URL is reachable before starting recognition.
- go2rtc requires internet access when establishing Xiaomi sessions to obtain the required connection keys. It connects to the camera locally on the LAN after setup; it is not Xiaomi's paid cloud-recording feature. Test behavior during internet loss rather than assuming the session stays available indefinitely.

### Acceptance checks before relying on it
- [ ] Verify the camera is paired in Xiaomi Home and go2rtc discovers it as `isa.camera.700sa` on the same LAN/subnet.
- [ ] Confirm go2rtc's RTSP output is readable by FFmpeg/PyAV and reports video frames at the desired resolution. A browser black screen alone is inconclusive because browser H.265 support varies; inspect with FFmpeg/VLC as well.
- [ ] Leave the feed running for several hours and check for frozen frames, disconnect/reconnect behavior, and whether internet loss prevents reconnection. Community reports include successful CW700S feed acquisition as well as go2rtc instability; reliability is not yet established for this installation.
- [ ] Benchmark H.265 decode plus FastALPR on the target HP ProDesk 600 G1 (i5-4570, 8 GB) with normal server workloads. Measure frame drops, CPU/RAM, end-to-end delay, plate-read accuracy and day/night behavior on actual gate footage. The server's ability to run the stream smoothly is not yet proven.
- [ ] Confirm the camera stays aimed at the plate zone; avoid relying on PTZ tracking for plate capture. Confirm actual plate pixel size and motion blur at the vehicle's approach speed.
- [ ] Keep recognition in simulation/log-only mode until footage, reliability, false matches and safety/position feedback are accepted. Physical gate activation remains disabled.


## CW700S go2rtc integration implementation — review branch

**Branch:** `codex/cw700s-go2rtc-integration`. This implements optional camera-stream wiring in source only. It has not been merged, deployed, paired with a camera, or tested on the Ubuntu ProDesk. The physical gate remains simulation-only.

### Added files
- `compose.camera.yaml`: optional Compose overlay. It runs go2rtc v1.11.0 with host networking for Xiaomi camera transport, loopback-only management API, authenticated RTSP output, and maps `host.docker.internal` into the gate container. It supplies the RTSP URL to the existing gate service; it does not change the Python reader or enable physical actuation.
- `go2rtc/go2rtc.example.yaml`: first-run template. On first go2rtc start, the overlay copies it into ignored `data/go2rtc/go2rtc.yaml`, where go2rtc can persist the paired account/stream configuration. Keep that generated directory private and untracked.
- `.env.camera.example`: non-secret variable names and placeholder values. Copy/merge them into the repository's ignored `.env`; replace the password with `openssl rand -hex 24` output before starting. Never commit the real `.env` or generated go2rtc config.

### Setup after the camera is available on the LAN
1. Copy the sample settings into the ignored `.env`, generate a unique RTSP password, and set a real `GATE_CROP` based on a camera view of the installed approach. The sample full-frame crop only allows startup; it is not a suitable final ALPR crop.
2. Start only the bridge first:
   ```sh
   docker compose -f compose.yaml -f compose.camera.yaml up -d go2rtc
   ```
3. Create an SSH tunnel from the computer used for setup to the Ubuntu host: `ssh -L 1984:127.0.0.1:1984 <user>@<server>`. Open `http://127.0.0.1:1984`, use **Add → Xiaomi**, sign in, complete any Xiaomi verification, and load the CW700S. Keep Xiaomi credentials and any generated account token in go2rtc's ignored local config only.
4. Set the go2rtc stream name to `cw700s` (or change `GO2RTC_STREAM_NAME` in the ignored `.env` to its actual name). Keep go2rtc's RTSP username/password identical to the generated local .env values.
5. Confirm the RTSP URL with VLC or an FFmpeg probe from the server/LAN and confirm the codec, actual dimensions and moving frames. Then start the recognizer in simulation mode:
   ```sh
   docker compose -f compose.yaml -f compose.camera.yaml up -d gate
   ```
6. Check container logs, CPU/RAM, frame freshness and recognition against real day/night footage. Leave the feed running for hours and verify recovery after a camera/network interruption before relying on it.

The go2rtc Xiaomi source needs internet when establishing a session to obtain Xiaomi connection keys, and the camera and go2rtc host must be on the same local network. The RTSP output is H.265 from this camera; whether the i5-4570 can decode it with enough headroom alongside FastALPR is a target-server benchmark, not yet established. The dashboard stack continues to use its existing Compose command without this optional overlay.


## RTSP camera probe command — added on review branch

The `ai-car-gate probe` command checks the stream configured in `GATE_RTSP_URL` without constructing FastALPR or loading its model weights. It uses PyAV/FFmpeg with RTSP/TCP, decodes frames for a bounded interval (30 seconds by default), and emits JSON events for the detected codec, decoded width/height, advertised FPS, total decoded frames, average decoded FPS, interruptions/retries, and average CPU cores used by the probe. It never prints the RTSP URL or decoder exception text, so credentials are not included in output.

With the CW700S overlay configured and the bridge paired, run:

```sh
docker compose -f compose.yaml -f compose.camera.yaml run --rm gate probe --seconds 30
```

Use `--seconds 60` or another value from 5 to 600 for a longer sample. `--stall-timeout` can be set from 2 to 30 seconds (default 5); a long gap between decoded frames is reported as an interruption. The summary status is `ok` for frames without interruptions, `warning` when frames arrived but an interruption occurred, and `failed` when no video frame could be decoded. Exit codes are 0, 2 and 1 respectively. A clean 30-second probe is an initial connectivity check, not proof of hours-long reliability or adequate plate recognition performance.

Implementation lives in `gate/probe.py`, with the `probe` subcommand registered in `gate/cli.py`. It does not touch gate hardware, the allowlist database, or the physical gate command path.
