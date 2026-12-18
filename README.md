# BharatLaw AI

**Online-first Indian Legal Research, Precedent Discovery & Case Intelligence Platform** (architected for future offline Windows compatibility).

> **Legal Notice:** BharatLaw AI is a legal information and research-support platform. It is not a substitute for a qualified advocate and does not provide legal advice or outcome guarantees. In Online mode, prompts and uploaded case documents are processed on project-controlled servers (never external commercial LLM APIs).

---

## Repository Structure

```text
.
├── .agents/rules/bharatlaw.md    # Permanent engineering, truthfulness & security rules
├── .github/workflows/ci.yml      # Lint, typecheck, unit/integration tests & Docker build
├── backend/                      # FastAPI + SQLAlchemy 2 + Alembic + Celery + Pytest
│   ├── app/
│   │   ├── api/v1/               # Versioned REST routes (/api/v1/health, /ready, /system/status)
│   │   ├── core/                 # Config, redacted structured JSON logging, error schema, adapters
│   │   ├── db/                   # SQLAlchemy base mixins (UUID, timestamps) & session helpers
│   │   └── workers/              # Celery worker setup
│   ├── migrations/               # Alembic migrations (with downgrade support)
│   └── tests/                    # Automated Pytest suite
├── frontend/                     # React + TypeScript (strict) + Vite + Tailwind + Vitest
├── infra/docker/                 # Docker Compose stack (Postgres, Redis, Qdrant, MinIO, Nginx, App)
├── docs/                         # SPEC.md, PROGRESS.md, DATA_SOURCES_RIGHTS.md, LIMITATIONS.md
├── .env.example                  # Environment configuration template
└── docker-compose.yml            # Root compose entrypoint including infra/docker/docker-compose.yml
```

## Quick Start

### 1. Environment Setup
```powershell
Copy-Item .env.example .env
```

### 2. Full Stack via Docker Compose (Recommended)
Ensure Docker Desktop is running, then run one command from the repository root:
```powershell
docker compose up --build -d
```
Services started:
- **App (Nginx -> Frontend + API):** `http://localhost:8080`
- **Backend OpenAPI docs (direct dev port):** `http://127.0.0.1:8000/docs`
- **MinIO Console:** `http://127.0.0.1:9001`
- **Qdrant Dashboard:** `http://127.0.0.1:6333/dashboard`

Check health & readiness:
```powershell
curl http://localhost:8080/api/v1/health
curl http://localhost:8080/api/v1/ready
```

### 3. Local Development Without Docker (Backend + Frontend)

#### Backend (Python 3.12+ recommended; tested locally on Python 3.14)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt -r backend\requirements-dev.txt
cd backend
$env:DATABASE_URL="sqlite+pysqlite:///./bharatlaw_dev.db"
alembic upgrade head
python -m app.cli seed-admin --email admin@example.org --full-name "Platform Admin" --password "ChangeThisAdminPass123" --role admin
uvicorn app.main:app --reload --port 8000
```

#### Frontend (Node.js 20+ / 24 LTS)
```powershell
cd frontend
npm ci
npm run dev
```

## Running Tests & Quality Checks

### Backend
```powershell
cd backend
ruff check .
ruff format --check .
mypy app
pytest
```

### Frontend
```powershell
cd frontend
npm run lint
npm run typecheck
npm run test
npm run build
```

## Documentation
- [Product & Technical Specification](docs/SPEC.md)
- [Build Progress Tracker](docs/PROGRESS.md)
- [Data Sources & Licences Register](docs/DATA_SOURCES_RIGHTS.md)
- [Known Limitations & Safeguards](docs/LIMITATIONS.md)
