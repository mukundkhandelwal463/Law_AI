param(
    [string]$DataDir = "$PSScriptRoot\..\data\offline",
    [ValidateSet("v1", "v2", "v3")][string]$ModelVersion = "v3"
)

$modelMap = @{
    "v1" = "bharatlaw-legal"
    "v2" = "bharatlaw-legal-v2"
    "v3" = "bharatlaw-legal-v3"
}
$selectedModel = $modelMap[$ModelVersion]

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot "backend"
$frontendDir = Join-Path $repoRoot "frontend"
$venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
$resolvedDataDir = [System.IO.Path]::GetFullPath($DataDir)
$storageDir = Join-Path $resolvedDataDir "storage"
$dbPath = (Join-Path $resolvedDataDir "bharatlaw_offline.db").Replace("\", "/")

if (-not (Test-Path (Join-Path $resolvedDataDir "bharatlaw_offline.db"))) {
    & (Join-Path $PSScriptRoot "setup-windows-offline.ps1") -DataDir $resolvedDataDir
}

$backendEnv = @"
`$env:APP_MODE='offline'
`$env:APP_ENV='development'
`$env:OFFLINE_DATA_DIR='$resolvedDataDir'
`$env:DATABASE_URL='sqlite+pysqlite:///$dbPath'
`$env:OBJECT_STORAGE_BACKEND='local'
`$env:LOCAL_STORAGE_PATH='$storageDir'
`$env:ALLOWED_ORIGINS='http://localhost:5173,http://127.0.0.1:5173'
`$env:LLM_MODEL='$selectedModel'
`$env:INGESTION_RUN_SYNC='true'
Set-Location '$backendDir'
& '$venvPython' -m uvicorn app.main:app --host 127.0.0.1 --port 8000
"@

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendEnv
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$frontendDir'; npm run dev -- --host 127.0.0.1 --port 5173"

Write-Host "BharatLaw AI Offline Edition started locally ($ModelVersion -> $selectedModel):"
Write-Host "  App UI:       http://127.0.0.1:5173"
Write-Host "  Offline Hub:  http://127.0.0.1:5173/offline"
Write-Host "  API Docs:     http://127.0.0.1:8000/docs"
Write-Host "  Local Admin:  admin@bharatlaw.dev / OfflineAdminPass123!"
Write-Host "  Demo Lawyer:  demo@bharatlaw.dev / DemoOnlyPass123!"
