# PaperLink / ConBee

> [!IMPORTANT]
> This project contains AI-generated code. It was developed iteratively with ChatGPT and tested on physical hardware, but has not undergone a comprehensive human code review or security audit. Treat it as experimental software, review the code before deploying it, and use it at your own risk.

An experimental, standalone [OpenEPaperLink](https://github.com/OpenEPaperLink/OpenEPaperLink) access point powered by a ConBee II USB radio and a Python backend. Repurpose an existing Zigbee coordinator to communicate with electronic shelf labels without requiring a dedicated ESP32-based access point.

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

The project was developed using a **ConBee II running Phoscon RCP firmware v0.3.1 beta**. Standard Zigbee coordinator firmware is not sufficient. Other Spinel-capable radios may be suitable, but have not been tested.

| Tag | Hardware ID | Resolution | Colors | Validation |
| --- | --- | --- | --- | --- |
| ST-GR26080 | `0x04` | 296 × 152 | Black, white, red | Discovery and monochrome/color transfers tested |
| ST-GR22080 | `0x03` | 212 × 104 | Black, white, red | Discovery and monochrome/color transfers tested |

Both tags were tested with OpenEPaperLink firmware `v0028. Other firmware versions and hardware types are not validated. Unknown tags can be discovered, but image uploads may require explicit dimensions and rotation. Hardware profiles are currently bundled rather than downloaded dynamically.

## Getting started

### Prerequisites

- A ConBee II flashed with compatible [Phoscon RCP firmware](https://github.com/dresden-elektronik/phoscon-rcp).
- Electronic shelf labels already running compatible OpenEPaperLink tag firmware.
- Python 3.10 or newer, or Docker with Docker Compose.
- Exclusive access to the radio's serial device. Stop deCONZ, Zigbee2MQTT, or any other process using the same stick.

Flashing the radio replaces its existing coordinator firmware. Back up any existing Zigbee network before repurposing the device. Follow the upstream firmware instructions for flashing; this project does not flash radios or tags.

### Run locally

From the repository root, on Linux or macOS:

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
OEPL_PORT=/dev/ttyACM0 uvicorn app:app --host 127.0.0.1 --port 8000
```

Replace `/dev/ttyACM0` with your serial device. Omit `OEPL_PORT` to attempt automatic detection. Open <http://localhost:8000>.

To allow Home Assistant or other trusted LAN clients to connect, use `--host 0.0.0.0` instead. Run exactly one Uvicorn worker; the radio must not be shared between processes.

### Run with Docker

Set the serial device path, preferably a stable `/dev/serial/by-id/` path where available:

```sh
export CONBEE_DEVICE=/dev/ttyACM0
docker compose up --build -d
```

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

Integration setup has been demonstrated after adding the `/get_wifi_config` compatibility endpoint. End-to-end Home Assistant image uploads are still being validated; the multipart upload handler requires the follow-up compatibility fix. Not all integration actions are supported. Do not use tag or AP firmware update actions.

## Configuration

| Environment variable | Default | Description |
| --- | --- | --- |
| `OEPL_PORT` | Auto-detect | Serial device used by the radio |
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

The compatibility layer also provides `/get_db`, `/sysinfo`, `/get_ap_config`, `/imgupload`, `/tagtypes/{filename}`, `/current/{mac}.raw` and `/ws`. The `/get_wifi_config` endpoint was added as a follow-up fix. These endpoints emulate a subset of the upstream API; full compatibility is not guaranteed.

## Architecture

```mermaid
flowchart LR
    HA[Home Assistant] --> API[FastAPI]
    UI[Web interface] --> API
    API <--> DB[(SQLite)]
    API <--> Worker[Radio worker]
    Worker <-->|Spinel / serial| Radio[ConBee II]
    Radio <-->|802.15.4 / OEPL| Tags[E-paper tags]
```

| File | Responsibility |
| --- | --- |
| `app.py` | HTTP API, persistence, radio worker and transfer scheduling |
| `radio.py` | Spinel serial communication and raw radio frames |
| `protocol.py` | OEPL packet handling, image encoding and block generation |
| `index.html` | Browser-based management interface |
| `Dockerfile`, `compose.yaml` | Container deployment |

## Limitations and security

This is an early proof of concept, not a production-ready replacement for the official access point.

- No authentication or built-in TLS. Keep the service on a trusted private network; never expose it directly to the internet.
- One radio and one server worker per instance. Concurrent tag requests may require retries.
- Limited hardware profiles and fixed-channel operation.
- Incomplete upstream API compatibility, including AP configuration, advanced tag commands and firmware updates.
- Image previews are available for newly uploaded images; existing physical screen contents cannot be read back by this application.
- No comprehensive automated test suite or security audit.

## Contributing

Contributions, hardware compatibility reports, bug fixes and code reviews are welcome. In particular, help with protocol validation, additional tag profiles, Home Assistant compatibility, automated tests and radio abstraction would be valuable.

When reporting an issue, include the radio model and firmware, tag hardware ID and firmware, deployment method, relevant logs and reproduction steps. Remove credentials and other sensitive information before posting logs.

## Acknowledgements

- [OpenEPaperLink](https://github.com/OpenEPaperLink/OpenEPaperLink) for the tag firmware, protocol and access point ecosystem.
- [Phoscon RCP](https://github.com/dresden-elektronik/phoscon-rcp) for the radio coprocessor firmware.
- [OpenEPaperLink Home Assistant integration](https://github.com/OpenEPaperLink/Home_Assistant_Integration) for the integration and drawing functionality.

This is an independent experimental project and is not affiliated with or endorsed by the upstream projects or hardware manufacturers.
