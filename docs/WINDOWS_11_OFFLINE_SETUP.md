# BharatLaw AI — Windows 11 Offline Local Setup Guide

BharatLaw AI shares the exact same legal schema, hybrid RAG engine, case-intelligence modules, and ReportLab PDF templates between Online and Offline Windows 11 editions.

## 1. Zero-Docker Quick Start on Windows 11

Requirements: **Python 3.12+** and **Node.js 20+** (no Docker, PostgreSQL, Redis, Qdrant, or MinIO needed in offline mode).

```powershell
# 1. Initialize SQLite database, local storage, local admin & fictional evaluation corpus
.\scripts\setup-windows-offline.ps1

# 2. Launch the local offline backend (127.0.0.1:8000) and UI (127.0.0.1:5173)
.\scripts\start-offline.ps1
```

Open **http://127.0.0.1:5173/offline** in your browser to inspect local runtime health, Ollama status, and signed knowledge package imports.

Default local evaluation accounts created by `setup-windows-offline.ps1` (change passwords before real use):
- **Local Admin**: `offline.admin@bharatlaw.local` / `OfflineAdminPass123!`
- **Fictional Demo Advocate**: `demo.advocate@bharatlaw.local` / `DemoOnlyPass123!`

## 2. Optional Local Open-Weight LLM (Ollama)

To run Qwen Instruct fully offline on your Windows 11 PC:

```powershell
ollama serve
ollama pull qwen2.5:7b-instruct
```

BharatLaw AI automatically checks `http://127.0.0.1:11434/api/tags` and surfaces detected local models inside `/offline`. When Ollama is stopped, hybrid retrieval, Constitution/Act/judgment browsing, private cases, strategy, deterministic penalty exposure, and PDF reports remain 100% usable locally with grounded synthesis fallback.

## 3. Importing Ed25519-Signed Knowledge Packages Offline

Download a signed `.zip` package plus its `bundle_sha256` and `public_key_b64` from the Online Admin Console (`/admin/updates`), then import offline without internet:

- **Via UI**: open `/offline` while signed in as `offline.admin@bharatlaw.local` and upload the `.zip`.
- **Via CLI**:
  ```powershell
  Set-Location backend
  ..\.venv\Scripts\python.exe -m app.cli import-signed-package `
    --zip-path "C:\path\to\bharatlaw-kb.zip" `
    --expected-sha256 "<64-char-hex>" `
    --public-key-b64 "<ed25519-pubkey-b64>"
  ```

Tampered archives or mismatched keys are cryptographically rejected before any database writes occur.

## 4. Building Native Windows 11 `.exe` / `.msi` (Tauri 2)

A ready-to-compile Tauri 2 desktop shell lives under `desktop/src-tauri/`. Install Rust (`winget install Rustlang.Rustup`) and WebView2, then run `tauri build` inside `desktop/`.
