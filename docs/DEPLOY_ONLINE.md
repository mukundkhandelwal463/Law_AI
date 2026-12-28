# Deploying BharatLaw AI Website & Online Mode

BharatLaw AI ships **both** a public **Website & Download Hub** (`/website`, `/offline`) and the full **Online Mode** web application (`/assistant`, `/research`, `/library`, `/cases`, `/admin`) inside a single same-origin container (`infra/docker/Dockerfile.online`) so `HttpOnly`, `Secure`, `SameSite=Lax` cookies and CSRF tokens work out of the box.

> **Important:** Do **not** commit `.env`, `*.db`, `*.zip`, `*.gguf`, API keys, or private client PDFs to GitHub. Configure all secrets only inside your host's environment variable dashboard.

---

## 1. Fastest Cloud Deploy — Render Blueprint (Recommended)

1. Push your latest `main` branch to GitHub (`mukundkhandelwal463/Law_AI`).
2. Sign in to [Render](https://dashboard.render.com/) -> **New +** -> **Blueprint**.
3. Select the repository — Render detects [`render.yaml`](../render.yaml), creating:
   - `bharatlaw-db` (PostgreSQL 16)
   - `bharatlaw-ai` (Docker web service built from `infra/docker/Dockerfile.online`)
4. When prompted (or right after the first URL is assigned), set:
   - `PUBLIC_APP_URL` = `https://<your-service>.onrender.com`
   - `ALLOWED_ORIGINS` = `https://<your-service>.onrender.com`
   - Optional: `LLM_BASE_URL` (self-hosted GPU Ollama/vLLM endpoint) and `LLM_MODEL` (e.g., `bharatlaw-legal-v3` or `qwen2.5:7b-instruct`). Leave `LLM_BASE_URL` unset if running verified-RAG-only mode until you attach a GPU host.
   - Optional: `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` for real email verification in Online Mode.
   - Optional Docker build args `VITE_MODEL_V1_URL`, `VITE_MODEL_V2_URL`, and `VITE_MODEL_V3_URL` to wire public `.gguf` download buttons for all three versions inside `ModelVersionsHub` on `/website` and `/offline` (`v2` defaults to the public Google Drive mirror in `frontend/src/lib/links.ts`).
   - Run `alembic upgrade head` (latest revision: `0013_training_feedback`) — creates the DPDP-safe opt-in, PII-redacted `training_feedback` table exported exclusively by admins (`GET /api/v1/admin/training-feedback/export`).
5. Wait for `/api/v1/health` to turn green, then open:
   - `https://<your-service>.onrender.com/website` (public landing page & downloads)
   - `https://<your-service>.onrender.com/offline` (Windows installer & model setup hub)
   - `https://<your-service>.onrender.com/assistant` (Online Mode workspace)

> **Free-tier note:** Render's free PostgreSQL tier expires after a short trial period and free web services sleep when idle; local disk storage (`OBJECT_STORAGE_BACKEND=local`) is ephemeral on free/standard containers. Upgrade to a managed Starter Postgres + persistent disk or S3-compatible bucket (R2 / MinIO / S3) before storing production law-firm files. For AWS Mumbai (`ap-south-1`) deployment, see [`infra/aws/terraform/README.md`](../infra/aws/terraform/README.md) (rotate any previously exposed credentials before applying).

---

## 2. Alternative — Railway (Single Container + Managed Postgres)

1. Create a new Railway project from this GitHub repository (auto-reads [`railway.json`](../railway.json)).
2. Add a **PostgreSQL** plugin to the project.
3. Set variables on the web service:
   - `APP_MODE=online`, `APP_ENV=production`, `COOKIE_SECURE=true`
   - `OBJECT_STORAGE_BACKEND=local` (or configure `s3` + credentials)
   - `SECRET_KEY` = random 48+ character string
   - `DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (auto-normalized to `postgresql+psycopg://` on boot)
   - `PUBLIC_APP_URL` and `ALLOWED_ORIGINS` = your Railway `https://...up.railway.app` URL
4. Railway runs `alembic upgrade head` and starts Uvicorn automatically.

---

## 3. Alternative — Separate Frontend on Vercel

If you host `frontend/` on Vercel while keeping the API on Render/Railway:

1. Copy `frontend/vercel.json.example` to `frontend/vercel.json` and replace `YOUR-BACKEND-HOST.example.com` with your real API hostname.
2. Keep `VITE_API_BASE_URL=/api/v1` so `/api/*` requests stay **same-origin** and `SameSite=Lax` cookies keep working without weakening security.

---

## 4. Full Self-Hosted Stack (Docker Compose)

For VPS / office servers with Postgres, Redis, Qdrant, MinIO, Celery worker, Nginx, Prometheus, and Grafana:

```bash
docker compose -f infra/docker/docker-compose.yml up --build -d
```

Open `http://localhost:8080/website` (or terminate HTTPS in front with Caddy/Nginx and set `APP_ENV=production`, `COOKIE_SECURE=true`, strong `SECRET_KEY`, and S3 credentials).

---

## 5. Publish Windows 11 Desktop Installers (`.exe` / `.msi`) on GitHub Releases

The `/website` and `/offline` download buttons point to:
`https://github.com/mukundkhandelwal463/Law_AI/releases/latest`

To build and automatically publish `v0.1.2` installers (`.exe` + `.msi`) via [`.github/workflows/build-windows-installer.yml`](../.github/workflows/build-windows-installer.yml):

```powershell
git tag v0.1.2
git push origin v0.1.2
```

GitHub Actions compiles the React frontend, freezes the FastAPI sidecar with PyInstaller, smoke-tests it, builds the NSIS `.exe` and `.msi` installers, and attaches both files directly to the public Release.
