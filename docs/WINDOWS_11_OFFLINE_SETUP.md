# BharatLaw AI — Windows 11 Offline Local Setup Guide (`v1` / `v2` / `v3`)

BharatLaw AI shares the exact same legal schema, hybrid RAG engine, case-intelligence modules, verifier guards, and ReportLab PDF templates between Online and Offline Windows 11 editions.

## 1. Zero-Docker Quick Start on Windows 11 (Defaults to `v3`)

Requirements: **Python 3.12+** and **Node.js 20+** (no Docker, PostgreSQL, Redis, Qdrant, or MinIO needed in offline mode).

```powershell
# 1. Initialize SQLite database (alembic head: 0013_training_feedback), local storage & accounts
.\scripts\setup-windows-offline.ps1 -ModelVersion v3

# 2. Launch the local offline backend (127.0.0.1:8000) and UI (127.0.0.1:5173)
.\scripts\start-offline.ps1 -ModelVersion v3
```

Pass `-ModelVersion v2` or `-ModelVersion v1` to switch between all three fine-tuned model generations side-by-side.

Open **http://127.0.0.1:5173/offline** (or `/website`) to inspect local runtime health, Ollama status, signed package imports, and the **All-3-Versions Download, Diff & Setup Hub (`ModelVersionsHub`)**.

Default local evaluation accounts created by `setup-windows-offline.ps1` (change passwords before real use):
- **Local Admin**: `admin@bharatlaw.dev` / `OfflineAdminPass123!`
- **Fictional Demo Advocate**: `demo@bharatlaw.dev` / `DemoOnlyPass123!`

---

## 2. Installing All 3 BharatLaw AI Model Versions in Ollama

Install Ollama for Windows from https://ollama.com/download/windows (BharatLaw AI automatically checks `%LOCALAPPDATA%\Programs\Ollama\ollama.exe` and `C:\Program Files\Ollama\ollama.exe`).

| Version | Ollama Tag | Base Model | Size (`Q4_K_M`) | RAM Target | Modelfile |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`v3` (Recommended Default)** | `bharatlaw-legal-v3` | `Qwen2.5-3B-Instruct` | `1.84 GiB` | `12–16 GB` | [`ml/modelfiles/Modelfile.v3`](../ml/modelfiles/Modelfile.v3) |
| **`v2` (Lighter Classic)** | `bharatlaw-legal-v2` | `Qwen2.5-1.5B-Instruct` | `940.4 MB` | `8–16 GB` | [`ml/modelfiles/Modelfile.v2`](../ml/modelfiles/Modelfile.v2) |
| **`v1` (Legacy Baseline)** | `bharatlaw-legal` | `Qwen2.5-1.5B-Instruct` | `~940 MB` | `8 GB` | [`ml/modelfiles/Modelfile.v1`](../ml/modelfiles/Modelfile.v1) |

- **Public `v2` Google Drive Mirror (`940.4 MB`):** https://drive.google.com/file/d/1kGzI9WpOLfa5HPNBdRYFU-4FPorJ5osC/view?usp=sharing
- **`v3` & `v1`:** Import your local `.gguf` inside **`/offline`** → **Import Your Downloaded `.gguf` File**, or override download URLs with `VITE_MODEL_V1_URL` / `VITE_MODEL_V3_URL` once hosted publicly.

Register any downloaded `.gguf` manually in **PowerShell** (do **not** use `cmd.exe`):

```powershell
# Example for v3 (run in the folder containing bharatlaw-v3-3b-q4_k_m.gguf)
Copy-Item .\ml\modelfiles\Modelfile.v3 .\Modelfile
ollama create bharatlaw-legal-v3 -f .\Modelfile
ollama list
```

*(Swap `Modelfile.v2` / `bharatlaw-legal-v2` for `v2`, or `Modelfile.v1` / `bharatlaw-legal` for `v1`. All three stay installed side-by-side in Ollama; every `v2`/`v3` Modelfile sets `num_ctx 8192`, `num_predict 1536`, `repeat_penalty 1.18`, and `temperature 0.1`.)*

---

## 3. Ingesting the Official `v3` Bare Acts & RBI Directions Locally

Populate your local SQLite FTS5 + vector DB (`data/offline/bharatlaw_offline.db` — upgrades to `699` docs / `8,103` chunks including full IPC, CrPC, IEA, BSA, DV Act, HMA, HAMA, Family Courts, MV Act, IR Code, ID Act, Code on Wages, IT Act, and RBI 2017/2026 directions):

```powershell
.venv\Scripts\python.exe scripts\ingest_v3_statutes.py
```

---

## 4. Importing Ed25519-Signed Knowledge Packages Offline

Download a signed `.zip` package plus its `bundle_sha256` and `public_key_b64` from the Online Admin Console (`/admin/updates`), then import offline without internet:

- **Via UI**: open `/offline` while signed in as `admin@bharatlaw.dev` and upload the `.zip`.
- **Via CLI**:
  ```powershell
  Set-Location backend
  ..\.venv\Scripts\python.exe -m app.cli import-signed-package `
    --zip-path "C:\path\to\bharatlaw-kb.zip" `
    --expected-sha256 "<64-char-hex>" `
    --public-key-b64 "<ed25519-pubkey-b64>"
  ```

Tampered archives or mismatched keys are cryptographically rejected before any database writes occur.

---

## 5. Native Windows 11 `.exe` / `.msi` Installers (Tauri 2 `0.1.2`)

GitHub Actions builds and attaches the NSIS `.exe` and `.msi` installers automatically on every `v*` tag push via [`.github/workflows/build-windows-installer.yml`](../.github/workflows/build-windows-installer.yml).

To compile locally: install Rust (`winget install Rustlang.Rustup`) and WebView2, then run `tauri build` inside `desktop/`.
