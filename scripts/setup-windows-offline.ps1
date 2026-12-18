$ErrorActionPreference = "Stop"

param(
    [string]$DataDir = "$PSScriptRoot\..\data\offline",
    [switch]$SkipDemoSeed
)

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot "backend"
$venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
$resolvedDataDir = [System.IO.Path]::GetFullPath($DataDir)
$storageDir = Join-Path $resolvedDataDir "storage"
$dbPath = (Join-Path $resolvedDataDir "bharatlaw_offline.db").Replace("\", "/")

New-Item -ItemType Directory -Force -Path $resolvedDataDir | Out-Null
New-Item -ItemType Directory -Force -Path $storageDir | Out-Null

if (-not (Test-Path $venvPython)) {
    Write-Host "Creating Python virtual environment..."
    python -m venv (Join-Path $repoRoot ".venv")
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r (Join-Path $backendDir "requirements.txt")
}

$envFile = Join-Path $repoRoot ".env.offline"
$envContent = @"
APP_NAME=BharatLaw AI
APP_ENV=development
APP_MODE=offline
OFFLINE_DATA_DIR=$resolvedDataDir
SECRET_KEY=offline-local-windows-only-key-change-if-shared-min-32-chars
DATABASE_URL=sqlite+pysqlite:///$dbPath
OBJECT_STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=$storageDir
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
PUBLIC_APP_URL=http://127.0.0.1:5173
LLM_PROVIDER=ollama
LLM_BASE_URL=http://127.0.0.1:11434
LLM_MODEL=qwen2.5:7b-instruct
INGESTION_RUN_SYNC=true
"@
Set-Content -Path $envFile -Value $envContent -Encoding UTF8

$env:APP_MODE = "offline"
$env:APP_ENV = "development"
$env:OFFLINE_DATA_DIR = $resolvedDataDir
$env:DATABASE_URL = "sqlite+pysqlite:///$dbPath"
$env:OBJECT_STORAGE_BACKEND = "local"
$env:LOCAL_STORAGE_PATH = $storageDir
$env:INGESTION_RUN_SYNC = "true"

Push-Location $backendDir
try {
    Write-Host "Running Alembic migrations on SQLite ($dbPath)..."
    & $venvPython -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "Seeding local offline administrator (offline.admin@bharatlaw.local)..."
    & $venvPython -m app.cli seed-admin `
        --email "offline.admin@bharatlaw.local" `
        --full-name "Local Offline Administrator" `
        --password "OfflineAdminPass123!" `
        --role "admin"

    if (-not $SkipDemoSeed) {
        Write-Host "Seeding clearly fictional offline evaluation corpus & workspace..."
        & $venvPython -m app.cli seed-demo
    }
}
finally {
    Pop-Location
}

Write-Host ""
Write-Host "BharatLaw AI Offline Windows 11 setup complete!"
Write-Host "Data Dir:  $resolvedDataDir"
Write-Host "DB Path:   $dbPath"
Write-Host "Next step: run .\scripts\start-offline.ps1"
Write-Host "Optional local LLM: install/start Ollama and run 'ollama pull qwen2.5:7b-instruct'"
