# BuddyView V1 — browser walkthrough

This walkthrough exercises the dashboard inside the Buddy Computer Forge FastAPI application. It uses synthetic browser-side telemetry only.

## 1. Start Forge locally

From the repository root, use Python 3.11 or newer:

```bash
python -m pip install -e '.[test]'
export BUDDY_OWNER_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn buddy.ui_app:app --host 127.0.0.1 --port 8741
```

Keep the server terminal open. The owner token is for the existing Forge application; do not paste it into the browser, screenshots, logs, or issue reports.

## 2. Open the dashboard

Visit:

`http://127.0.0.1:8741/buddyview`

Expected:
- BuddyView / Spatial Signal Console header.
- An amber **SIMULATED DATA** indicator.
- A visible simulation-only privacy notice.
- Four room zones, three virtual nodes, a signal waveform and an event stream.
- API indicator should report **FORGE API ONLINE** when served by this Forge instance.

## 3. Exercise the controls

1. Select **Pause simulation**. The waveform, room metrics and event count should stop changing.
2. Select **Resume simulation**. Values should begin changing again.
3. Select **Reset demo**. The event stream should reset and begin a fresh simulated session.
4. Resize the browser to mobile width. Header, metrics, room cards and lower panels should reflow without horizontal page scrolling.
5. Open browser developer tools → Network. Confirm the only dashboard API request is `GET /api/buddyview/health`; no owner credential or privileged Forge API request should originate from the dashboard.

## 4. Verify the health contract

In a second browser tab, visit:

`http://127.0.0.1:8741/api/buddyview/health`

Expected JSON:

```json
{
  "status": "ok",
  "forge_api": true,
  "mode": "simulation",
  "hardware_connected": false,
  "human_detection_enabled": false,
  "vital_signs_enabled": false,
  "writes_enabled": false
}
```

## 5. Expected browser result

- Dashboard renders from the Forge app, not a standalone HTML file.
- Health endpoint confirms the app integration and explicitly reports simulation mode.
- Pause/resume and reset controls work.
- Room, node, signal and event values are visibly synthetic.
- No actual Wi-Fi sensing, occupancy detection, biometric inference, identity tracking or hardware connection occurs.

## 6. Troubleshooting

- **404 at /buddyview:** confirm the server was started with `uvicorn buddy.ui_app:app`, not `buddy.main:app`.
- **API unavailable badge:** confirm the same Forge server is serving the page and that `/api/buddyview/health` returns HTTP 200.
- **Missing HTML asset in an installed build:** reinstall the package after the package-data configuration change: `python -m pip install -e '.[test]'`.
- **Port in use:** choose another local port and use it consistently in both browser URLs.

## Safety boundary

This walkthrough is a local developer verification procedure, not a public deployment. The dashboard is simulation-only. Do not interpret its activity states as evidence that any person is present. Real Wi-Fi CSI/RSSI ingestion and sensing validation are separate future milestones requiring compatible hardware, calibration, consent and independent review.
