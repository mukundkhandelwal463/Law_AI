# BharatLaw AI — Native Windows 11 Desktop App (Tauri 2)

Builds a real installable Windows 11 desktop application (**`BharatLaw AI_0.1.0_x64-setup.exe`** & **`.msi`**) — **no browser tab, no `localhost:5173`, no black console window**.

## Security & Architecture
- **True native desktop window** powered by Tauri 2 + Windows 11's built-in Edge WebView2 (strict loopback-only CSP).
- **Silent local sidecar (`bharatlaw-backend.exe`)** compiled with PyInstaller and launched automatically on `127.0.0.1:8000` (same-origin so `HttpOnly` session cookies and CSRF tokens work seamlessly). Stops cleanly when you close the window.
- **100% local data ownership:** All user accounts, chats, uploaded PDFs, local RAG library (SQLite + FTS5 + vectors), and generated sketch flowchart PDFs live inside `%LOCALAPPDATA%\BharatLawAI\data\`.
- **Unique per-laptop secret key:** Generated randomly on first launch and stored strictly in `%LOCALAPPDATA%\BharatLawAI\secret.key`.
- **All 3 legal workflows included:** Intake/PDF review + `2024-07-01` IPC/BNS cutoff, Hybrid RAG + verified precedents, and 3–5 pencil-sketch SVG flowcharts + ReportLab PDF export.
- **Local AI (Ollama):** Keeps installer small by not embedding the `940 MB` `.gguf` weights inside `.exe`. Install Ollama and import `bharatlaw-legal-v2` to enable full local AI generation alongside instant verified RAG mode.

## Build the `.exe` / `.msi` Installer (Zero Heavy Installs on Your Laptop)
1. Push your code to GitHub.
2. Open **GitHub → Actions → Build Windows Desktop Installer (Tauri 2) → Run workflow** *(or push a tag like `git tag v0.1.0 && git push origin v0.1.0` to auto-publish to GitHub Releases)*.
3. Download **`BharatLaw-AI-Windows-Installers`** (`.exe` NSIS setup + `.msi`).
4. Double-click to install like any normal Windows 11 app — creates a Start Menu & Desktop shortcut!
