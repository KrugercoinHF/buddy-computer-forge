$ErrorActionPreference = "Stop"

# Start a Buddy Computer Forge node worker.
# On first use, create an owner-issued enrollment code in Forge (POST /api/nodes/enrollments)
# and pass it via BUDDY_ENROLLMENT_CODE.

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

if (-not (Test-Path .\.venv\Scripts\Activate.ps1)) {
  python -m venv .venv
}
. .\.venv\Scripts\Activate.ps1
python -m pip install -e .

if (-not (Test-Path .\.buddy-node.json)) {
  if (-not $env:BUDDY_ENROLLMENT_CODE) {
    Write-Host "No .buddy-node.json found. Create an enrollment code in Forge (POST /api/nodes/enrollments), then run:"
    Write-Host '  $env:BUDDY_ENROLLMENT_CODE = "ONE_TIME_CODE"; .\scripts\start-worker.ps1'
    exit 1
  }
  python -m worker.agent --enroll --enrollment-code $env:BUDDY_ENROLLMENT_CODE --workspace .\workspace
}

python -m worker.agent --workspace .\workspace
