# BharatLaw AI — Offline Windows 11 Desktop Shell (Tauri 2)

This directory contains the Tauri 2 desktop scaffold (`src-tauri/`) wrapping the shared BharatLaw AI React frontend (`../frontend/dist`) and local FastAPI offline engine (`../backend`).

## Status on This Machine
- **Immediate Working Local Offline App**: Available right now with zero Docker/Rust required via `scripts/setup-windows-offline.ps1` and `scripts/start-offline.ps1` (SQLite + local object storage + persistent JSON vector index + optional local Ollama Qwen model).
- **Native `.exe` / `.msi` Installer Build**: Requires installing Rust/Cargo (`rustup`) and Microsoft Edge WebView2 SDK on Windows 11, then running:

```powershell
winget install Rustlang.Rustup
npm install -g @tauri-apps/cli
cd desktop
tauri build
```

For production offline packaging, freeze `backend/app/main.py` using PyInstaller as a Tauri `externalBin` sidecar and bind it strictly to `127.0.0.1:8000` with `APP_MODE=offline`.
