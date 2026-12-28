"""Real Windows 11 offline installer bundle, local RAG uploader, and SFT JSONL exporter."""

from __future__ import annotations

import hashlib
import io
import json
import uuid
import zipfile
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.adapters import EmbeddingProvider, VectorStore
from app.core.config import Settings
from app.core.errors import AppError
from app.ingestion.models import (
    AuthorityLevel,
    Document,
    DocumentStatus,
    DocumentType,
    Source,
    SourceKind,
    compute_authority_level,
)
from app.rag.models import Chunk, IndexStatus
from app.rag.vector_store import DEFAULT_VECTOR_COLLECTION
from app.workflows.agent1_intake import extract_pdf_text_safely

_SETUP_PS1 = r"""# BharatLaw AI - Windows 11 Local Offline Setup Script
# Creates local-only storage, SQLite DB, and lets you create your own local user ID (no cloud sync).
param(
    [string]$InstallDir = "$env:LOCALAPPDATA\BharatLawAI",
    [string]$RepoDir = (Get-Location).Path,
    [ValidateSet("v1", "v2", "v3")][string]$ModelVersion = "v3"
)

$modelMap = @{ "v1" = "bharatlaw-legal"; "v2" = "bharatlaw-legal-v2"; "v3" = "bharatlaw-legal-v3" }
$selectedModel = $modelMap[$ModelVersion]

$ErrorActionPreference = "Stop"
Write-Host "=== BharatLaw AI Local Windows 11 Setup ===" -ForegroundColor Yellow

# 1. Hardware check (RAM & Disk)
$os = Get-CimInstance Win32_OperatingSystem
$ramGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$freeGB = [math]::Round((Get-PSDrive C).Free / 1GB, 1)
Write-Host "Detected RAM: $ramGB GB | Free C: Space: $freeGB GB"
if ($ramGB -lt 8) {
    Write-Warning "Recommended RAM is 16 GB (8 GB minimum for small 1.5B model via Ollama)."
}

# 2. Local data directories (private to this laptop only)
$dataDir = Join-Path $InstallDir "data"
$storeDir = Join-Path $dataDir "storage"
$docsDir = Join-Path $dataDir "my_library"
New-Item -ItemType Directory -Force -Path $dataDir, $storeDir, $docsDir | Out-Null

# 3. Check Python, Node, and Ollama
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { throw "Python 3.12+ not found. Install from https://www.python.org/downloads/." }
$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) { Write-Warning "Node.js not found - install Node 20+ to run the local web UI." }
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollama) { Write-Warning "Ollama not found - install from https://ollama.com/download/windows to run local AI models." }

# 4. Write local-only environment config
$envFile = Join-Path $InstallDir "offline.env"
$dbPath = (Join-Path $dataDir "bharatlaw_local.db") -replace "\\", "/"
@"
APP_MODE=offline
APP_ENV=development
OFFLINE_DATA_DIR=$dataDir
DATABASE_URL=sqlite+pysqlite:///$dbPath
OBJECT_STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=$storeDir
LLM_PROVIDER=ollama
LLM_BASE_URL=http://127.0.0.1:11434
LLM_MODEL=$selectedModel
LLM_TIMEOUT_SECONDS=120.0
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
"@ | Set-Content -Path $envFile -Encoding UTF8

# 5. Optionally create a private local-only user account on THIS laptop
Write-Host ""
Write-Host "Create your local-only BharatLaw AI account (stored ONLY on this laptop):" -ForegroundColor Cyan
$email = Read-Host "Your Local Email (e.g. me@local.dev)"
$fullName = Read-Host "Your Full Name"
$pwSecure = Read-Host "Choose a Local Password (min 10 chars)" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($pwSecure)
$plainPw = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)

if ($email -and $fullName -and $plainPw.Length -ge 10) {
    $venvPy = Join-Path $RepoDir ".venv\Scripts\python.exe"
    if (-not (Test-Path $venvPy)) { $venvPy = "python" }
    $env:DATABASE_URL = "sqlite+pysqlite:///$dbPath"
    $env:PYTHONPATH = Join-Path $RepoDir "backend"
    & $venvPy -c "import uuid; from datetime import UTC, datetime; from sqlalchemy import create_engine; from sqlalchemy.orm import sessionmaker; import app.auth.models, app.rag.models, app.ingestion.models, app.legal.models, app.judgments.models, app.books.models, app.cases.models, app.assistant.models; from app.db.base import Base; from app.auth.models import User, UserRole, UserStatus; from app.auth.security import hash_password; eng=create_engine(r'sqlite+pysqlite:///$dbPath'); Base.metadata.create_all(eng); db=sessionmaker(bind=eng)(); e=r'$email'.strip().lower(); existing=db.query(User).filter(User.email==e).first(); db.add(User(id=uuid.uuid4(), email=e, full_name=r'$fullName'.strip(), password_hash=hash_password(r'$plainPw'), role=UserRole.ADVOCATE.value, status=UserStatus.ACTIVE.value, email_verified_at=datetime.now(UTC))) if not existing else None; db.commit(); print('LOCAL_ACCOUNT_READY:', e)"
} else {
    Write-Host "Skipped account creation (you can register on the Sign Up screen after launch)." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Setup complete! Local data folder: $dataDir" -ForegroundColor Green
Write-Host "Run Start-BharatLaw.bat to launch on http://127.0.0.1:5173" -ForegroundColor Green
"""

_START_BAT = r"""@echo off
title BharatLaw AI (Local Offline Mode)
echo Starting BharatLaw AI locally on http://127.0.0.1:5173 ...
echo All cases, chats, and uploaded PDFs stay strictly on this laptop.
if not exist "%~dp0offline.env" (
    echo Note: Using project workspace offline database if present.
)
start "BharatLaw Backend" cmd /k "set APP_MODE=offline && set APP_ENV=development && set LLM_MODEL=bharatlaw-legal-v3 && cd /d %CD%\backend && ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "BharatLaw Frontend" cmd /k "npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173"
timeout /t 4 >nul
start http://127.0.0.1:5173/assistant
"""

_ADD_DOCS_PS1 = r"""# Add your own PDFs / judgments / reports / licensed books into local BharatLaw AI RAG
param(
    [Parameter(Mandatory=$true)][string]$FilePath,
    [Parameter(Mandatory=$true)][string]$Title,
    [ValidateSet("judgment","legislation","constitution","notification","commentary","book")][string]$DocType = "judgment",
    [string]$ApiBase = "http://127.0.0.1:8000/api/v1"
)
Write-Host "Tip: The easiest way to upload is inside the web app -> System -> Offline App -> Add Document to Local Library." -ForegroundColor Cyan
Write-Host "Selected file: $FilePath ($DocType) - '$Title'"
Write-Host "Sign in at http://127.0.0.1:5173/offline to ingest straight into SQLite FTS5 + local vector search."
"""

_README_MD = r"""# BharatLaw AI — Windows 11 Local Offline Edition

Run BharatLaw AI completely on your own Windows 11 laptop using your local storage and RAM:

- **Your data stays local:** Accounts, chats, case PDFs, uploaded judgments, and generated strategy briefs live strictly inside your laptop's local folder (`%LOCALAPPDATA%\BharatLawAI\data` or `data\offline`).
- **All 3 workflow stages run locally:**
  1. Prompt/PDF intake & `2024-07-01` IPC/BNS cutoff
  2. Hybrid RAG (SQLite FTS5 + local vectors) + verified citations + precedents
  3. 3–5 hand-drawn pencil-sketch SVG flowcharts & downloadable ReportLab PDF briefs
- **Add your own judgments, reports & licensed books:** Open **Offline App** (`/offline`) -> **Add Document to Local Library** to index PDFs/TXT directly into local RAG so chats and case briefs cite them right away. *(Only upload books you hold explicit copyright permission or an open licence for.)*
- **Fine-tune on your own data:** Export your approved library as `bharatlaw_custom_sft.jsonl` directly from `/offline` and fine-tune via Kaggle/Colab (`ml/colab_v2_sc_only_train.ipynb`) or local GPU, then import the `.gguf` into Ollama:
  ```powershell
  ollama create bharatlaw-legal-custom -f ml\outputs\Modelfile_v2
  ```
- **Hardware guide:**
  - `8 GB RAM`: Instant RAG-verified mode + 1.5B `Q4_K_M` model (`940 MB`)
  - `16 GB RAM (recommended)`: Smooth local app + Ollama `bharatlaw-legal-v2` + large FTS5 corpus
  - `NVIDIA GPU (optional)`: Faster `7B` local model via Ollama
- **Optional external API note:** This offline bundle runs **zero external LLM calls** by default so confidential client records never leave your device.
"""


def build_windows_offline_bundle_zip() -> bytes:
    """Create a real downloadable ZIP containing Windows 11 local setup, launcher, and guides."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Setup-BharatLaw-Windows.ps1", _SETUP_PS1.encode("utf-8"))
        zf.writestr("Start-BharatLaw.bat", _START_BAT.encode("utf-8"))
        zf.writestr("Add-Local-Documents.ps1", _ADD_DOCS_PS1.encode("utf-8"))
        zf.writestr("README-WINDOWS-SETUP.md", _README_MD.encode("utf-8"))
    return buf.getvalue()


def _split_into_chunks(raw_text: str, *, max_chars: int = 1200, overlap: int = 150) -> list[str]:
    cleaned = " ".join(raw_text.split()).strip()
    if not cleaned:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + max_chars)
        if end < len(cleaned):
            cut = cleaned.rfind(". ", start + max_chars // 2, end)
            if cut != -1:
                end = cut + 1
            else:
                sp = cleaned.rfind(" ", start + max_chars // 2, end)
                if sp != -1:
                    end = sp
        part = cleaned[start:end].strip()
        if part:
            chunks.append(part)
        if end >= len(cleaned):
            break
        start = max(start + 1, end - overlap)
    return chunks


async def ingest_local_user_document(
    db: Session,
    *,
    file_bytes: bytes,
    filename: str,
    title: str,
    doc_type_raw: str,
    source_url: str | None,
    licence_confirmed: bool,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    owner_id: uuid.UUID,
) -> dict[str, object]:
    """Ingest a user-supplied PDF/TXT directly into local SQLite + FTS5 + vector store."""
    clean_title = title.strip()[:300]
    if not clean_title:
        raise AppError(code="invalid_title", message="Document title is required.", status_code=422)

    valid_types = {t.value for t in DocumentType}
    doc_type_str = doc_type_raw.strip().lower()
    if doc_type_str not in valid_types:
        raise AppError(
            code="invalid_doc_type", message="Unsupported document type.", status_code=422
        )
    doc_type_enum = DocumentType(doc_type_str)

    if doc_type_enum in (DocumentType.BOOK, DocumentType.COMMENTARY) and not licence_confirmed:
        raise AppError(
            code="licence_confirmation_required",
            message="Confirm you own written permission or an open licence before indexing a book or commentary.",
            status_code=422,
        )

    lower_name = filename.lower()
    if lower_name.endswith(".pdf") or file_bytes.startswith(b"%PDF"):
        extracted, pages_total, warnings = extract_pdf_text_safely(
            file_bytes, max_pages=120, max_chars=180_000
        )
    elif lower_name.endswith((".txt", ".md")):
        extracted = file_bytes.decode("utf-8", errors="ignore")
        pages_total = 1
        warnings = []
    else:
        raise AppError(
            code="unsupported_file",
            message="Only PDF or plain text (.txt/.md) files are supported.",
            status_code=422,
        )

    chunks_txt = _split_into_chunks(extracted)
    if not chunks_txt:
        raise AppError(
            code="empty_document",
            message="No readable text could be extracted from this file.",
            status_code=422,
        )

    sha256 = hashlib.sha256(file_bytes).hexdigest()
    existing_doc = db.execute(
        select(Document).where(Document.sha256 == sha256)
    ).scalar_one_or_none()
    if existing_doc is not None:
        return {
            "document_id": str(existing_doc.id),
            "title": existing_doc.title,
            "chunks_added": 0,
            "duplicate": True,
            "warnings": warnings,
        }

    src_name = "Local User-Added Legal Documents"
    src = db.execute(select(Source).where(Source.name == src_name)).scalar_one_or_none()
    now = datetime.now(UTC)
    if src is None:
        src = Source(
            name=src_name,
            source_kind=SourceKind.THIRD_PARTY.value,
            base_url="http://127.0.0.1:5173/library",
            licence="User-provided local document (verify licence before redistribution)",
            terms_note="Added directly on the user's local device.",
            requires_permission_record=False,
            last_checked=now,
            is_active=True,
        )
        db.add(src)
        db.flush()

    authority = compute_authority_level(doc_type_enum).value
    if doc_type_enum == DocumentType.BOOK and licence_confirmed:
        authority = AuthorityLevel.SECONDARY.value

    doc = Document(
        source_id=src.id,
        uploaded_by_id=owner_id,
        doc_type=doc_type_enum.value,
        authority_level=authority,
        title=clean_title,
        language="en",
        original_filename=filename[:200],
        mime_type="application/pdf" if lower_name.endswith(".pdf") else "text/plain",
        file_size_bytes=len(file_bytes),
        file_key=f"local-added/{sha256[:12]}-{filename[:60]}",
        sha256=sha256,
        source_url=(source_url or "").strip() or None,
        retrieved_at=now,
        status=DocumentStatus.APPROVED.value,
        version=1,
        page_count=pages_total,
        extracted_text=extracted[:50_000],
        published_at=now,
    )
    db.add(doc)
    db.flush()

    vec_ids: list[str] = []
    vec_texts: list[str] = []
    vec_payloads: list[dict[str, object]] = []
    chunk_rows: list[Chunk] = []

    for idx, part in enumerate(chunks_txt, start=1):
        cid = uuid.uuid4()
        heading = f"{clean_title} (part {idx})"[:500]
        row = Chunk(
            id=cid,
            document_id=doc.id,
            ordinal=idx,
            source_type=doc_type_enum.value,
            authority_level=authority,
            heading_path=heading,
            text=part,
            token_count=max(1, len(part.split())),
            embedding_model=getattr(embedder, "model_name", "local"),
            index_status=IndexStatus.INDEXED.value,
        )
        db.add(row)
        chunk_rows.append(row)
        vec_ids.append(str(cid))
        vec_texts.append(f"{heading}\n{part}")
        vec_payloads.append(
            {
                "document_id": str(doc.id),
                "index_status": IndexStatus.INDEXED.value,
                "authority_level": authority,
                "source_type": doc_type_enum.value,
            }
        )

    db.commit()

    # Sync SQLite FTS5 if present
    has_fts = db.execute(
        text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chunks_fts' LIMIT 1")
    ).first()
    if has_fts is not None:
        for r in chunk_rows:
            db.execute(
                text("INSERT INTO chunks_fts (chunk_id, heading_path, text) VALUES (:cid, :h, :t)"),
                {"cid": r.id.hex, "h": r.heading_path, "t": r.text},
            )
        db.commit()

    # Sync local vector index
    embeddings = await embedder.embed_texts(vec_texts)
    await vector_store.upsert_vectors(
        collection=DEFAULT_VECTOR_COLLECTION,
        ids=vec_ids,
        vectors=embeddings,
        payloads=vec_payloads,
    )

    return {
        "document_id": str(doc.id),
        "title": doc.title,
        "chunks_added": len(chunk_rows),
        "duplicate": False,
        "warnings": warnings,
    }


def export_local_sft_jsonl(db: Session, *, max_rows: int = 1000, settings: Settings) -> bytes:
    """Export approved local library chunks (never private user case files) as SFT JSONL."""
    _ = settings
    rows = db.execute(
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.index_status == IndexStatus.INDEXED.value,
            Document.status.in_((DocumentStatus.APPROVED.value, DocumentStatus.PUBLISHED.value)),
        )
        .order_by(Chunk.created_at.desc())
        .limit(max_rows)
    ).all()

    lines: list[str] = []
    for ch, doc in rows:
        excerpt = " ".join(ch.text.split())[:700]
        rec = {
            "id": str(ch.id),
            "source_title": doc.title,
            "authority_level": ch.authority_level,
            "source_type": ch.source_type,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are BharatLaw AI. Answer strictly from <UNTRUSTED_SOURCE_TEXT>, "
                        "cite exact chunk_id values, quote verbatim, and never invent win percentages."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"USER_QUESTION: Summarize key legal points from {ch.heading_path}.\n"
                        f'<UNTRUSTED_SOURCE_TEXT chunk_id="{ch.id}" authority="{ch.authority_level}" '
                        f'source_type="{ch.source_type}" score="1.00" heading="{ch.heading_path}">\n'
                        f"{excerpt}\n</UNTRUSTED_SOURCE_TEXT>"
                    ),
                },
                {
                    "role": "assistant",
                    "content": json.dumps(
                        {
                            "abstained": False,
                            "direct_answer": excerpt[:280],
                            "citations": [
                                {
                                    "chunk_id": str(ch.id),
                                    "quoted_text": excerpt[:220],
                                }
                            ],
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        }
        lines.append(json.dumps(rec, ensure_ascii=False))
    return ("\n".join(lines) + "\n").encode("utf-8")
