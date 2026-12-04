"""BuddyView dashboard routes. This increment is simulation-only and read-only."""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()
DASHBOARD_PATH = Path(__file__).with_name("buddyview_dashboard.html")
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"
    ),
}


@router.get("/buddyview", response_class=HTMLResponse)
def buddyview_dashboard() -> HTMLResponse:
    """Serve the standalone BuddyView dashboard without exposing owner data."""
    return HTMLResponse(
        content=DASHBOARD_PATH.read_text(encoding="utf-8"),
        headers=SECURITY_HEADERS,
    )


@router.get("/api/buddyview/health")
def buddyview_health() -> dict[str, object]:
    """Public, non-sensitive status for the static dashboard integration check."""
    return {
        "status": "ok",
        "forge_api": True,
        "mode": "simulation",
        "hardware_connected": False,
        "human_detection_enabled": False,
        "vital_signs_enabled": False,
        "writes_enabled": False,
    }
