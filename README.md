# PaperLink / ConBee
Experimental standalone OpenEPaperLink AP for ConBee II with Phoscon RCP 0.3.1. Based on the previously hardware-tested discovery and monochrome transfer scripts. This consolidated implementation has not been hardware-tested.

## Run locally
Stop the old scripts. Python 3.10+:
```
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
OEPL_PORT=/dev/ttyACM0 uvicorn app:app --host 127.0.0.1 --port 8000
```
Omit OEPL_PORT for USB autodetection. Open http://localhost:8000. Wait for a check-in, then choose an image and queue it. API docs at /docs. Default AP MAC and channel match the prototype. Use exactly one uvicorn worker.

## Docker / TrueNAS
Set CONBEE_DEVICE to the actual host device (prefer a stable /dev/serial/by-id path where available), then `docker compose up --build -d`. Data persists in ./data. Use a private LAN only: no authentication or TLS is included. Ensure device permissions and host USB passthrough. Do not expose port 8000 to the internet.

## Scope
Hardware type 04 (ST-GR26080) is preconfigured with 296x152 and clockwise rotation. Unknown types can be registered but need manual dimensions/rotation for uploads. Red encoding is experimental. SQLite persists tags and the latest queued image per tag. Transfers are serialized at radio level; simultaneous tag requests may need retries. Replacing an image mid-transfer is not recommended. No native Home Assistant OEPL compatibility, WebSocket, or MQTT yet; the REST API is our own. Completion means the tag reported completion, not optical verification. No firmware updates are supported.

## API
GET /api/status, GET /api/tags, POST /api/tags/{mac}/image (multipart file; optional color, width, height, rotation query parameters).

## 0.2 update

Keep your existing database; settings and previews tables are added automatically.
Both 0x03 and 0x04 are supported. Hardware definitions are bundled, not automatically fetched.
The UI supports aliases, check-in minutes, previews for new uploads, and block progress.
Legacy OEPL compatibility is experimental: /get_db, /sysinfo, /get_ap_config,
/imgupload, /ws, /tagtypes and /current are implemented as a first pass.
Try adding the HACS OpenEPaperLink integration manually using host:8000.
Not all AP settings, tag commands, firmware updates, upload options or newer py-oepl
client requirements are implemented. Do not use firmware update actions.
No authentication; keep on a trusted network. Run one uvicorn worker only.
