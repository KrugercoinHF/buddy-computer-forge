$ErrorActionPreference = "Stop"

# Start the full Buddy Computer Forge UI server (buddy.ui_app:app) on 127.0.0.1:8741.
# buddy.ui_app mounts the Forge API plus the BuddyView, Trading Bot and Publishing Studio dashboards.

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

if (-not (Test-Path .\.venv\Scripts\Activate.ps1)) {
  python -m venv .venv
}
. .\.venv\Scripts\Activate.ps1
pip install -e '.[test]'

if (-not $env:BUDDY_OWNER_TOKEN) {
  $env:BUDDY_OWNER_TOKEN = (python -c "import secrets; print(secrets.token_urlsafe(32))")
}

Write-Host "Buddy Computer Forge starting on http://127.0.0.1:8741"
Write-Host "Dashboards: / (Forge) | /buddyview | /trading | /publishing | /docs"
Write-Host "Owner token: $env:BUDDY_OWNER_TOKEN"
uvicorn buddy.ui_app:app --host 127.0.0.1 --port 8741
