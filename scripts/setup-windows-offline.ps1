param(
    [string]$DataDir = "$PSScriptRoot\..\data\offline",
    [ValidateSet("v1", "v2", "v3")][string]$ModelVersion = "v3",
    [switch]$SkipDemoSeed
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
LLM_MODEL=$selectedModel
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

    Write-Host "Seeding local offline administrator (admin@bharatlaw.dev)..."
    & $venvPython -m app.cli seed-admin `
        --email "admin@bharatlaw.dev" `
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
Write-Host "Next step: run .\scripts\start-offline.ps1 -ModelVersion $ModelVersion"
Write-Host "Model profile ($ModelVersion): $selectedModel (see ml\modelfiles\Modelfile.$ModelVersion)"
