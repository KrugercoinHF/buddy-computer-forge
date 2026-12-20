# BuddyView Dashboard V1

BuddyView is a dashboard-only, simulation-first module inside Buddy Computer Forge.

## Local run

```bash
python -m pip install -e '.[test]'
export BUDDY_OWNER_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn buddy.ui_app:app --host 127.0.0.1 --port 8741
```

Open `http://127.0.0.1:8741/buddyview`.

## V1 scope

- Responsive spatial signal dashboard.
- Synthetic signal waveform, room activity zones, virtual sensor fleet and local event stream.
- Start/pause and reset controls for the local simulation.
- Minimal public health endpoint at `/api/buddyview/health`.
- Security headers and no privileged API calls from the dashboard.

## Explicit limitations

This version does not ingest Wi-Fi RSSI or CSI, connect to routers or ESP32 nodes, detect real people, estimate vital signs, identify individuals, or perform any write/approval/execution action. All telemetry is generated in the browser and labelled as simulated. The health endpoint reports the application mode; it is not evidence of sensing hardware.

## Tests

```bash
python -m pytest -q tests/test_buddyview_dashboard.py
```

Real sensing integration is a separate milestone requiring a reviewed data contract, compatible hardware, calibration, privacy review and independently verified tests.
