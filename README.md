# PaperLink RCP

> [!IMPORTANT]
> This project contains AI-generated code. It was developed iteratively with ChatGPT and tested on physical hardware, but has not undergone a comprehensive human code review or security audit. Treat it as experimental software, review the code before deploying it, and use it at your own risk.

An experimental, standalone [OpenEPaperLink](https://github.com/OpenEPaperLink/OpenEPaperLink) access point powered by an IEEE 802.15.4 radio coprocessor and a Python backend. Repurpose an existing Zigbee coordinator to communicate with electronic shelf labels without requiring a dedicated ESP32-based access point.

PaperLink communicates directly with the radio using Spinel over serial, provides a browser-based management interface, and implements a subset of the OpenEPaperLink API for compatibility with Home Assistant.

## Features

- Automatic discovery of OpenEPaperLink tags on a configured IEEE 802.15.4 channel.
- Battery voltage, temperature, firmware version, signal strength and last-seen telemetry.
- Black/white and black/white/red image uploads, with automatic resizing and rotation for supported tags.
- Block-based wireless transfers with partial retransmission support.
- Web interface with friendly names, configurable check-in intervals, image previews and transfer progress.
- SQLite persistence for tags, settings and image jobs.
- REST API and experimental OpenEPaperLink-compatible HTTP and WebSocket endpoints.
- Docker Compose deployment, including support for hosts with USB device passthrough.

## Hardware compatibility

PaperLink uses a shared Spinel/HDLC driver with profiles for different radio firmware. Standard Zigbee coordinator firmware is not sufficient.

| Radio | Chipset | Firmware | Profile | Status |
| --- | --- | --- | --- | --- |
| ConBee II | ATSAMR21 | Phoscon RCP v0.3.1 beta | `conbee-ii` (default) | Hardware-tested in the previous release |
| SONOFF Zigbee 3.0 USB Dongle Plus V2 (ZBDongle-E) | EFR32MG21 | OpenThread RCP, 460800 baud, no flow control | `sonoff-zbdongle-e` | Experimental; software-tested, hardware validation pending |
| Other Spinel radios | Various | OpenThread RCP | `openthread` | Experimental; untested on hardware |

The Sonoff ZBDongle-P (CC2652P) is a different product and is not supported by the E profile. Neither a Zigbee NCP nor a MultiPAN RCP is the target of this implementation. A radio must be dedicated to PaperLink, not shared with a Zigbee or Thread network. The generic profile is not a guarantee of compatibility with every Spinel implementation.

| Tag | Hardware ID | Resolution | Colors | Validation |
| --- | --- | --- | --- | --- |
| ST-GR26080 | `0x04` | 296 × 152 | Black, white, red | Discovery and monochrome/color transfers tested |
| ST-GR22080 | `0x03` | 212 × 104 | Black, white, red | Discovery tested; image transfers not yet confirmed |

Both tags were tested with OpenEPaperLink firmware `v0028` or, for the ST-GR22080, discovered in the same test setup. Other firmware versions and hardware types are not validated. Unknown tags can be discovered, but image uploads may require explicit dimensions and rotation. Hardware profiles are currently bundled rather than downloaded dynamically.

## Getting started

### Prerequisites

- A radio flashed with the appropriate RCP firmware (see below).
- Electronic shelf labels already running compatible OpenEPaperLink tag firmware.
- Python 3.10 or newer, or Docker with Docker Compose.
- Exclusive access to the radio's serial device. Stop deCONZ, Zigbee2MQTT, or any other process using the same stick.

Flashing the radio replaces its existing coordinator firmware. Back up any existing Zigbee network before repurposing the device. Use a spare radio where possible. This project does not flash radios or tags.

### Flashing the ConBee II

1. Stop other applications accessing the dongle, connect it directly to your computer and open the [Phoscon firmware updater](https://phoscon.de/updater) in a supported desktop browser (e.g. Chrome or Edge).
2. Select your **ConBee II** and connect to its serial device.
3. Choose the **RCP** firmware family, specifically the tested `rcp v0.3.1 beta` release if available. Do not select deCONZ (Zigbee coordinator) or ZShark (sniffer).
4. Start the update, wait until the updater reports success, disconnect it from the browser and reconnect the dongle if required.
5. Use the default `conbee-ii` profile, 115200 baud and no flow control.

See the [Phoscon RCP repository](https://github.com/dresden-elektronik/phoscon-rcp) and [ConBee II installation documentation](https://www.phoscon.de/en/conbee2/install) for upstream instructions.

### Flashing the SONOFF ZBDongle-E

Use an **E-version** dongle, also sold as the Zigbee 3.0 USB Dongle Plus V2. Check the model on the casing before flashing.

1. Back up any existing Zigbee network and stop all applications using this dongle (Zigbee2MQTT, ZHA, OTBR, serial terminals, etc.).
2. Connect the dongle to a computer and open the [Silabs Firmware Flasher](https://darkxst.github.io/silabs-firmware-builder/) in Chrome or Edge.
3. Under **Sonoff ZBDongle-E**, select **Connect** and choose its USB serial port.
4. Choose **OpenThread RCP (Thread Only)**, using the recommended 460800 baud build with no hardware flow control. Do not choose EZSP/Zigbee NCP or MultiPAN RCP.
5. Start flashing and wait for confirmation. Disconnect from the browser and reconnect the dongle if needed.
6. Find the resulting serial port:
   ```sh
   python -m serial.tools.list_ports -v
   # On Linux, also:
   ls -l /dev/serial/by-id/
   ```
7. Select the `sonoff-zbdongle-e` profile with the explicit port.

Alternatively, use the [official SONOFF Dongle Flasher](https://dongle.sonoff.tech/sonoff-dongle-flasher/) and select the ZBDongle-E OpenThread RCP firmware. Check the selected build's baud rate and flow-control settings and override the profile defaults if they differ. Refer to [SONOFF's supported firmware list](https://dongle.sonoff.tech/guide/zbdongle-e/supported_firmware/) for firmware categories.

No Thread network or OpenThread Border Router is needed: PaperLink talks to the RCP directly. The flasher workflow and firmware availability are documented upstream; actual Sonoff OEPL communication is not yet confirmed.

### Radio diagnostics

Install the Python dependencies as shown below. Ensure PaperLink and all other serial clients are stopped. First run a read-only Spinel property probe:

```sh
python -m tools.spinel_probe --profile sonoff-zbdongle-e --port /dev/ttyUSB0
```

This reports the firmware string, Spinel protocol version, capabilities, hardware address and supported channels. OpenThread RCP should advertise a raw-radio capability (34 or 513). Property errors are included in the output.

Then initialize the radio and listen passively for tags on channel 25:

```sh
python -m tools.spinel_probe --profile sonoff-zbdongle-e --port /dev/ttyUSB0 --channel 25 --listen 60
```

Power-cycle a tag while listening. The probe does not respond to PING or send data; run the server for two-way communication. Add `--verbose` for raw Spinel messages. Use another supported channel if the tag is searching elsewhere. Close the probe before starting the server.

Validation checklist for newly supported hardware:

- [ ] Spinel property probe works and reports raw-radio support.
- [ ] Passive probe receives a recognizable OEPL PING or check-in.
- [ ] Server responds to PING and the tag registers and checks in.
- [ ] Upload a monochrome test image and verify the actual screen.
- [ ] Upload a black/white/red image and verify transfer completion and rendering.

These tests remain to be performed on the Sonoff hardware.

### Run locally

From the repository root, on Linux or macOS:

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
OEPL_PORT=/dev/ttyACM0 uvicorn app:app --host 127.0.0.1 --port 8000
```

For the ConBee II, replace `/dev/ttyACM0` with your serial device, or omit `OEPL_PORT` to attempt automatic detection. For the Sonoff E, start with the following command after installing the dependencies:

```sh
OEPL_RADIO_PROFILE=sonoff-zbdongle-e OEPL_PORT=/dev/ttyUSB0 \
  uvicorn app:app --host 127.0.0.1 --port 8000
```

The Sonoff profile defaults to 460800 baud and disabled RTS/CTS and XON/XOFF. Set a different baud rate explicitly only if the flashed firmware requires it. Use the actual serial path (e.g. `/dev/serial/by-id/...` on Linux, `/dev/cu.*` on macOS, or `COM3` on Windows). Open <http://localhost:8000>.

To allow Home Assistant or other trusted LAN clients to connect, use `--host 0.0.0.0` instead. Run exactly one Uvicorn worker; the radio must not be shared between processes.

### Run with Docker

Set the serial device path, preferably a stable `/dev/serial/by-id/` path where available:

```sh
export CONBEE_DEVICE=/dev/ttyACM0
docker compose up --build -d
```

For the Sonoff E instead, use:

```sh
export CONBEE_DEVICE=/dev/ttyUSB0
export OEPL_RADIO_PROFILE=sonoff-zbdongle-e
docker compose up --build -d
```

The host path variable retains its historical name `CONBEE_DEVICE` for backwards compatibility, regardless of the actual radio. Compose maps the device to `/dev/ttyACM0` inside the container.

Open `http://<host>:8000`. The supplied Compose configuration persists data in `./data`. Ensure the host grants access to the USB serial device. Docker deployment has not yet been validated on physical hardware.

## Usage

1. Start the server and power on a compatible tag.
2. Wait for the tag to discover the access point and check in.
3. Select the tag in the web interface and upload an image.
4. Enable color encoding if the tag supports red.
5. Wait for the next check-in and transfer completion.

A queued image is not pushed immediately: the tag requests its update when it wakes. Short check-in intervals are useful during development, while longer intervals reduce wake-ups. Avoid replacing an image during an active transfer. Completion indicates that the tag acknowledged the transfer, not that the physical screen was visually verified.

## Home Assistant

PaperLink aims to work with the existing [OpenEPaperLink Home Assistant integration](https://github.com/OpenEPaperLink/Home_Assistant_Integration), without a separate custom integration.

1. Install the OpenEPaperLink integration through HACS.
2. In Home Assistant, go to **Settings → Devices & services → Add integration**.
3. Select OpenEPaperLink and enter the PaperLink host and port, for example `192.168.1.50:8000`.
4. Once the tags are discovered, use the integration's drawing actions to generate display content.

Example action (replace the device ID with the actual Home Assistant device):

```yaml
action: open_epaper_link.drawcustom
target:
  device_id: YOUR_DISPLAY_DEVICE_ID
data:
  background: white
  payload:
    - type: text
      value: "Hello from Home Assistant!"
      x: 8
      y: 12
      size: 18
      color: black
```

Integration setup has been demonstrated after adding the `/get_wifi_config` compatibility endpoint. End-to-end Home Assistant image uploads are still being validated; the multipart upload compatibility fix is included in this release. Not all integration actions are supported. Do not use tag or AP firmware update actions.

## Configuration

| Environment variable | Default | Description |
| --- | --- | --- |
| `OEPL_RADIO_PROFILE` | `conbee-ii` | Radio profile: `conbee-ii`, `sonoff-zbdongle-e` or `openthread` |
| `OEPL_PORT` | Auto-detect (ConBee only) | Serial device; required for other profiles |
| `OEPL_BAUDRATE` | Profile default | UART speed override (115200 or 460800 by default) |
| `OEPL_RTSCTS` | `false` | Hardware flow control |
| `OEPL_XONXOFF` | `false` | Software flow control |
| `OEPL_CHANNEL` | `25` | IEEE 802.15.4 radio channel |
| `OEPL_MAC` | `0200000000000001` | 64-bit AP radio address; use a unique address per AP |
| `OEPL_DB` | `oepl.db` | SQLite database path (overridden by the Docker image) |
| `CONBEE_DEVICE` | `/dev/ttyACM0` | Host serial device mapped by Docker Compose |

## API

FastAPI provides interactive documentation at `/docs` and an OpenAPI specification at `/openapi.json`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/status` | Radio and AP status |
| GET | `/api/tags` | Discovered tags and telemetry |
| POST | `/api/tags/{mac}/image` | Queue an image using multipart field `file` |
| POST | `/api/tags/{mac}/settings` | Update tag settings |
| GET | `/api/tags/{mac}/preview/{state}` | Retrieve an image preview |

Example upload:

```sh
curl -F 'file=@image.png' \
  'http://localhost:8000/api/tags/0000033506733E1B/image?color=true'
```

The compatibility layer also provides `/get_db`, `/sysinfo`, `/get_ap_config`, `/imgupload`, `/tagtypes/{filename}`, `/current/{mac}.raw` and `/ws`. The `/get_wifi_config` endpoint and flexible multipart upload handler are included in this release. These endpoints emulate a subset of the upstream API; full compatibility is not guaranteed.

## Architecture

```mermaid
flowchart LR
    HA[Home Assistant] --> API[HTTP / WebSocket routers]
    UI[Web interface] --> API
    API --> Services[Application services]
    Services --> Registry[Tag registry]
    Services --> Jobs[Image queue]
    Registry <--> DB[(SQLite)]
    Jobs <--> DB
    Worker[Radio worker] --> AP[OEPL access point]
    AP --> Registry
    AP --> Jobs
    AP --> Transfer[Transfer manager]
    Transfer --> Jobs
    Worker --> Session[Radio session]
    Session <-->|Spinel / HDLC| Radio[IEEE 802.15.4 RCP]
    Radio <-->|802.15.4 / OEPL| Tags[E-paper tags]
```

The HTTP layer and the radio worker share the same application services. SQL is isolated
in the repository, and the radio thread owns all in-flight transmissions and block
scheduling. Cached tag intervals and image jobs allow the AP to reply to a check-in
before performing telemetry database writes.

```text
app.py                         # ASGI entry point
paperlink/
  config.py                    # Configuration from environment variables
  services.py                  # Composition and shared application operations
  models.py                    # Typed shared records
  storage.py                   # SQLite schema and repository
  tags.py                      # Registry and cached settings
  image_queue.py               # Persistent queue and in-memory lookup
  images.py                    # Image encoding and preview generation
  tag_profiles.py              # Display geometry
  access_point.py              # OEPL packet dispatch
  transfers.py                 # Block requests, scheduling and completion
  worker.py                    # Radio thread lifecycle and reconnection
  api/
    application.py             # FastAPI factory and lifespan
    dependencies.py            # Request-scoped access to services
    tags.py                    # Native REST endpoints
    uploads.py                 # Shared multipart upload handling
    legacy.py                  # OpenEPaperLink-compatible HTTP endpoints
    legacy_models.py           # Compatibility response serialization
    websocket.py               # Tag and system events
  oepl/
    constants.py               # OEPL packet/data types and block sizes
    mac.py                     # IEEE 802.15.4 MAC framing
    packets.py                 # OEPL payload encoding and parsing
    blocks.py                  # Image block fragmentation
  radio/
    base.py                    # Radio interface and event types
    profiles.py                # Transport-specific configuration
    session.py                 # Single in-flight transmission tracking
    spinel/
      constants.py             # Spinel identifiers
      integers.py              # Packed integer codec
      hdlc.py                  # Byte framing and CRC
      transport.py             # Serial transport/property requests
      raw_frames.py            # Phoscon/OpenThread radio metadata
      driver.py                # RCP initialization and normalized events
  web/
    index.html                 # HTML/templates
    style.css                  # Dashboard styling
    api.js                     # HTTP client
    tag-card.js                # Individual tag controls and preview
    dashboard.js               # Polling and card reconciliation
tools/spinel_probe.py          # Capability and RF discovery tool
tests/                         # Regression tests
Dockerfile
compose.yaml
requirements.txt
requirements-dev.txt
```

The Spinel driver can be extended independently of the OEPL protocol, and the web/API
and protocol modules can be tested without physical hardware. The ASGI factory
`paperlink.api.application.create_app(config, start_radio=False)` disables the radio
worker for software-only testing.

## Testing and upgrades

From the repository root, install the development dependencies and run the suite:

```sh
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

The regression suite covers HDLC framing, profile selection, raw receive metadata,
transmit encoding, simulated radio startup and completion, check-in response ordering,
image queue replacement, reconnect state, HTTP and WebSocket responses, multipart
uploads, dashboard asset serving and loading an existing v0.3 database. The refactor
was also checked against v0.3 for identical monochrome/color framebuffer bytes,
previews and block payloads for both bundled hardware profiles. These are software
checks, not RF tests.

### Upgrading from v0.2 or v0.3

1. Stop the server and back up your existing database (or Docker data directory).
2. Extract the new release into a clean project directory and move/copy your database,
   data directory, and any local `.env` configuration into it. If upgrading in place,
   remove the obsolete top-level `radio.py` or `radio/`, `protocol.py` and `index.html`;
   the implementation is now under `paperlink/`. Keep any unrelated local files.
3. Install dependencies again or rebuild the Docker container.
4. Start with the same `uvicorn app:app` command, or `docker compose up --build -d`.

The database tables, environment variable names, radio profile names, diagnostic
command, and public REST/WebSocket endpoints are retained. The API version in
`/sysinfo` is bumped to 0.4.0; the legacy environment remains `conbee` to avoid changing
the existing Home Assistant identity. Existing ConBee installations use the same
startup properties, UART defaults and transmit wire format. Keep the existing AP
address and channel when switching radios so tags can continue checking in.

The compatibility fixes for Home Assistant Wi-Fi configuration and multipart uploads
remain included. ConBee and especially Sonoff support still need hardware regression
testing after the refactor.

## Limitations and security

This is an early proof of concept, not a production-ready replacement for the official access point.

- No authentication or built-in TLS. Keep the service on a trusted private network; never expose it directly to the internet.
- One radio and one server worker per instance. Concurrent tag requests may require retries.
- Limited hardware profiles and fixed-channel operation.
- Incomplete upstream API compatibility, including AP configuration, advanced tag commands and firmware updates.
- Image previews are available for newly uploaded images; existing physical screen contents cannot be read back by this application.
- Software regression tests exist, but no comprehensive hardware test suite or security audit.

## Contributing

Contributions, hardware compatibility reports, bug fixes and code reviews are welcome. In particular, help with protocol validation, additional tag profiles, Home Assistant compatibility, automated tests and radio abstraction would be valuable.

When reporting an issue, include the radio model and firmware, tag hardware ID and firmware, deployment method, relevant logs and reproduction steps. Remove credentials and other sensitive information before posting logs.

## Acknowledgements

- [OpenEPaperLink](https://github.com/OpenEPaperLink/OpenEPaperLink) for the tag firmware, protocol and access point ecosystem.
- [OpenThread](https://github.com/openthread/openthread) for the Spinel protocol and RCP implementation.
- [Silabs Firmware Builder](https://github.com/darkxst/silabs-firmware-builder) for the ZBDongle-E firmware builds.
- [Phoscon RCP](https://github.com/dresden-elektronik/phoscon-rcp) for the radio coprocessor firmware.
- [OpenEPaperLink Home Assistant integration](https://github.com/OpenEPaperLink/Home_Assistant_Integration) for the integration and drawing functionality.
- ChatGPT for assisting with implementation, debugging and documentation.

This is an independent experimental project and is not affiliated with or endorsed by the upstream projects or hardware manufacturers.

## License

A license has not yet been selected. Before publishing this project as open source, review the licenses of upstream code and dependencies and add an appropriate `LICENSE` file.
