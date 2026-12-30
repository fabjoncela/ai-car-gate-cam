# AI car gate camera setup

This guide is for setting up the Xiaomi CW700S video feed on the Ubuntu ProDesk and checking that the repository can decode it. It covers stream setup and recognition only. The project currently simulates gate decisions; this setup does not make the gate move.

## What connects to what

```text
Xiaomi CW700S
    -> Xiaomi connection handled by go2rtc
    -> authenticated local RTSP stream
    -> this repository's PyAV/FFmpeg reader
    -> FastALPR plate recognition
```

The CW700S does not document native RTSP/ONVIF. go2rtc is the bridge. The camera outputs H.265; the probe below checks the actual video without loading the ALPR model. Your server still needs to have enough CPU for H.265 decoding and recognition together.

## Before setup

- Connect and power the camera. Its included power adapter is not waterproof; keep it indoors or in a suitable weatherproof enclosure.
- Put the camera and Ubuntu server on the same local network/subnet. The Ubuntu server needs internet access when go2rtc establishes the Xiaomi camera session to obtain connection keys.
- Install Docker and Docker Compose v2 on Ubuntu.
- Clone this repository or update your checkout to the branch/commit containing the probe and go2rtc integration.

## 1. Prepare local settings

From the repository root:

```sh
if [ -e .env ]; then
  echo ".env already exists; merge the camera settings into it without overwriting your current values."
else
  cp .env.camera.example .env
fi
mkdir -p data/go2rtc
chmod 700 data/go2rtc
```

Generate a private RTSP password:

```sh
openssl rand -hex 24
```

Edit the ignored `.env` file and replace the example password with the generated value. Keep the username, password and stream name consistent with the notes in the file. Do not paste real credentials into GitHub, chat, or screenshots.

The example crop is the full image, just so the Compose command has a valid value. Replace `GATE_CROP` with the actual plate-reading area after you can view the installed camera image. Crop format is `left,top,right,bottom`, with each value from 0 to 1; for example `0.20,0.35,0.85,0.95`.

## 2. Start go2rtc

```sh
docker compose -f compose.yaml -f compose.camera.yaml up -d go2rtc
```

The first start creates `data/go2rtc/go2rtc.yaml` from the safe template. That directory is ignored by Git because it may contain Xiaomi account/session information.

## 3. Pair the camera with go2rtc

On the computer you use for setup, open an SSH tunnel to the server:

```sh
ssh -L 1984:127.0.0.1:1984 USER@SERVER
```

Replace `USER@SERVER` with the SSH username and server address you normally use. Leave the SSH connection open. On that computer, open:

```text
http://127.0.0.1:1984
```

In go2rtc, choose **Add → Xiaomi**, sign in to the Xiaomi account that owns the CW700S, complete any verification challenge, and load the camera. Keep the go2rtc UI private; its API is configured to listen on host loopback only.

Set the resulting stream name to `cw700s`, or change `GO2RTC_STREAM_NAME` in your local `.env` to the actual name go2rtc shows. After changing `.env`, restart the relevant Compose services so they receive the new values:

```sh
docker compose -f compose.yaml -f compose.camera.yaml up -d --force-recreate go2rtc
```

## 4. Probe the video feed before starting ALPR

Run a 30-second decode check:

```sh
docker compose -f compose.yaml -f compose.camera.yaml run --rm gate probe --seconds 30
```

The probe does not load FastALPR weights, access the allowlist database, or send a gate command. It prints JSON events with:

- Video codec and decoded width/height.
- The stream's advertised FPS and the FPS actually decoded during the probe.
- Total frames, interruptions/retries, and average CPU cores used by decoding.
- A summary status: `ok`, `warning`, or `failed`.

Exit codes:

| Code | Meaning |
|---:|---|
| 0 | Frames decoded with no detected interruption during this sample. |
| 2 | Frames decoded, but an interruption or long frame gap was detected. |
| 1 | No video frames could be decoded. |

A clean 30-second run verifies basic connection and decode only. Repeat with `--seconds 60` or longer, and verify recovery after a camera or network interruption before relying on the stream. A browser's black screen alone is inconclusive because some browsers do not play H.265; use the probe result to check actual decoding.

## 5. Run simulated plate recognition

After the probe succeeds and you have set the real plate crop:

```sh
docker compose -f compose.yaml -f compose.camera.yaml up -d gate
docker compose -f compose.yaml -f compose.camera.yaml logs -f gate
```

This starts the repository's existing recognition service. It downloads the FastALPR model weights on first use if they are not already cached. The service reports simulated `would_open` decisions only; it has no physical gate command sender. Check recognition and CPU/memory use with normal ProDesk workloads before depending on it. Test both daylight and night footage, plate readability, frame freshness, false matches, and stream recovery.

Stop the services with:

```sh
docker compose -f compose.yaml -f compose.camera.yaml stop gate go2rtc
```

## Troubleshooting

- **Probe says the RTSP URL is missing:** confirm the camera overlay is used and `.env` contains the required go2rtc values. Do not share the output of `docker compose config`; it can print expanded credentials.
- **No frames:** check that the camera is online in Xiaomi Home, paired to the correct Xiaomi account/region, on the same LAN/subnet as the Ubuntu server, and loaded in go2rtc. Confirm `GO2RTC_STREAM_NAME` matches the stream name.
- **Bad credentials:** confirm the local RTSP username/password in `.env` and generated `data/go2rtc/go2rtc.yaml` are the intended values, then recreate go2rtc.
- **Probe reports interruptions:** check LAN/Wi-Fi stability, go2rtc logs, and whether Xiaomi authentication can reconnect. Run a longer probe; one brief success does not prove long-term stability.
- **High CPU or low decoded FPS:** reduce competing server load and measure again. Do not assume the ALPR will run smoothly just because the bridge can decode a few seconds.
- **Never share secrets:** avoid posting `.env`, `data/go2rtc/go2rtc.yaml`, RTSP URLs with credentials, or unredacted camera logs.

## Notes for AI helpers and maintainers

- Read this README, `gate-project.md`, `compose.camera.yaml`, `go2rtc/go2rtc.example.yaml`, and `gate/probe.py` before changing camera setup.
- Use `ai-car-gate probe` first. It reads `GATE_RTSP_URL`, uses RTSP/TCP, decodes for a bounded duration, reports codec/resolution/FPS/frame gaps/reconnects and CPU cores, and never emits the URL or decoder exception text.
- Probe source: `gate/probe.py`; command wiring: `gate/cli.py`; ALPR source: `gate/video.py` and `gate/vision.py`.
- Keep real Xiaomi account data, RTSP credentials, camera footage, plate values and server identifiers out of tracked files, logs, issues and pull requests.
- Preserve the simulation-only gate output. Do not add or call real gate activation, automatic closing, relay commands, or retries of uncertain physical commands as part of camera setup.
- A successful probe is not a safety approval or a plate-recognition accuracy guarantee. Hardware pairing, sustained stream reliability, H.265 capacity, and real day/night ALPR performance require acceptance on the actual server and camera.

