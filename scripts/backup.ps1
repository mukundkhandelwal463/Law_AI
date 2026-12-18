param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("backup", "restore-verify")]
    [string]$Action,
    [string]$BackupDir = ".\backups\latest"
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
$backendDir = Join-Path $repoRoot "backend"

Push-Location $backendDir
try {
    if ($Action -eq "backup") {
        & $venvPython -m app.cli backup-create --output-dir $BackupDir
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    elseif ($Action -eq "restore-verify") {
        & $venvPython -m app.cli backup-restore --bundle-dir $BackupDir --verify-only
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}
finally {
    Pop-Location
}
