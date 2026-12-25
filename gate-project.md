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
Pause ESP32 purchases if not already ordered. First test the identified QIACHIP switch. If it meets all requirements, reuse it; add only missing functionality. ESP32 remains an optional fallback or feedback/integration device. No electrical measurements or live tests have been performed. The exact PCB model is now verified visually. GitHub repository existence was verified, but README retrieval returned 404 and ESP32 code search returned no matches; implementation remains unverified. Purchase status is unknown. Findings are based on the supplied photographs, manual pages and conversation; seller specifications are not independently validated.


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
IP camera (RTSP/ONVIF or other supported stream)
  -> Ubuntu server: video processing / plate OCR
  -> authorized plate matching + safety and position checks
  -> authenticated gate adapter (Home Assistant + SonoffLAN candidate)
  -> existing QIACHIP relay via LAN or supported cloud connection
  -> Beninca controller -> gate movement
```
The camera does not need to connect to the QIACHIP directly. The server makes the decision; the relay only issues a command. Prefer LAN operation, but cloud control may be a fallback if explicitly accepted. Do not expose gate controls publicly.

### Server and repository
- Existing HP ProDesk 600 G1, Intel i5-4570, 8 GB RAM, Ubuntu and Docker. Benchmark recognition alongside existing workloads before choosing frame rate/model; performance is not yet measured.
- Repository: https://github.com/fabjoncela/ai-car-gate-cam (main). GitHub connector confirmed repository exists; README fetch returned 404 and ESP32 search returned no matches. No source implementation was verified or modified.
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
6. Verify a deterministic open-only command or reliable closed-position feedback and controller behavior. Relay state is not gate position. AUX/SCA may be insufficient; independent sensors may be needed. Unknown position, stale status or unsafe conditions must block automatic activation.
7. Add allowlist, confidence and multi-frame checks, duplicate suppression, cooldown, authenticated access, audit log and manual disable. Plates can be copied; consider a second authorization factor for higher security. Facial recognition is optional, consent-based and not a prerequisite. Minimize retention of identifiable footage and plate data.
8. Verify power loss, network loss, reboot, repeated detections and uncertain command outcomes. No queued/replayed movement commands. Keep AI automatic opening disabled until supervised acceptance and safety checks pass. Do not implement AI-triggered closing.

### Purchase decision
Hold ESP32, relay, terminal adapter, converter, resistors and jumper wires. Enclosure and sensors only if needed. Camera and existing server remain the intended AI components. Existing QIACHIP is the preferred actuator, not a proven integration yet. If local/cloud control cannot be made reliable, revisit ESP32 or a supported dry-contact relay. No hardware purchases or repository changes were made in this update.
