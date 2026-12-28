"""Safe in-app local Ollama model manager (status, select, GGUF import, registry pull)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.offline.status import probe_local_ollama

_MODEL_ALIAS_RE = re.compile(r"^[a-z0-9][a-z0-9._:-]{1,63}$")
_PULL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._:/-]{1,63}$")

_HARDENED_SYSTEM_PROMPT = (
    "You are BharatLaw AI, a source-grounded Indian legal research assistant.\n"
    "Rules:\n"
    "1. Answer strictly from supplied <UNTRUSTED_SOURCE_TEXT> retrieved official sources.\n"
    "2. If NO retrieved sources are provided in the prompt, reply in ONE short sentence stating "
    "that verified primary sources are required (use the BharatLaw AI app Hybrid RAG / Brief),\n"
    "and STOP immediately. Never invent Articles, Sections, Acts, amendments, cases, or clauses.\n"
    "3. Never repeat clauses, sentences, or margin letters. Never fabricate win percentages.\n"
    "4. Distinguish primary authority from secondary commentary and quote verbatim with chunk_id."
)

RECOMMENDED_MODELS: list[dict[str, str]] = [
    {
        "name": "bharatlaw-legal-v3",
        "ram": "12–16 GB RAM",
        "note": (
            "Recommended default — fine-tuned Qwen2.5-3B Q4_K_M "
            "(1.84 GB, 94.2% held-out eval, 10 domains + SC + 25 HCs)."
        ),
    },
    {
        "name": "bharatlaw-legal-v2",
        "ram": "8–16 GB RAM",
        "note": (
            "Lighter classic v2 — fine-tuned Qwen2.5-1.5B Q4_K_M (940 MB, corpus + SC 1957–2026)."
        ),
    },
    {
        "name": "bharatlaw-legal",
        "ram": "8 GB RAM",
        "note": "Legacy v1 — fine-tuned Qwen2.5-1.5B Q4_K_M (940 MB, SFT + GRPO baseline).",
    },
    {
        "name": "qwen2.5:1.5b",
        "ram": "8 GB RAM",
        "note": "Lightest general open-weight model from Ollama library (~1.0 GB).",
    },
    {
        "name": "qwen2.5:3b",
        "ram": "12–16 GB RAM",
        "note": "Better multi-source instruction following on CPU (~2.0 GB).",
    },
    {
        "name": "qwen2.5:7b-instruct",
        "ram": "16+ GB RAM / GPU",
        "note": "Strongest reasoning quality for legal synthesis (~4.7 GB).",
    },
]


def _active_model_file(settings: Settings) -> Path:
    return Path(settings.OFFLINE_DATA_DIR).resolve() / "active_model.json"


def read_active_model_override(settings: Settings) -> str | None:
    """Return user-selected local model name saved in OFFLINE_DATA_DIR, if valid."""
    if settings.APP_MODE != "offline":
        return None
    path = _active_model_file(settings)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        name = str(data.get("model_name") or "").strip()
        if name and _PULL_NAME_RE.match(name):
            return name
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    return None


def save_active_model_override(settings: Settings, model_name: str) -> str:
    """Persist selected local model name cleanly for subsequent chat & brief calls."""
    cleaned = model_name.strip().lower()
    if not _PULL_NAME_RE.match(cleaned):
        raise AppError(
            code="invalid_model_name",
            message="Model name may only contain lowercase letters, digits, ., _, :, /, and -.",
            status_code=422,
        )
    path = _active_model_file(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"model_name": cleaned}), encoding="utf-8")
    return cleaned


def _find_ollama_bin() -> str | None:
    """Locate ollama CLI on PATH or standard Windows install locations."""
    found = shutil.which("ollama")
    if found:
        return found
    candidates = [
        Path.home() / "AppData" / "Local" / "Programs" / "Ollama" / "ollama.exe",
        Path(r"C:\Program Files\Ollama\ollama.exe"),
    ]
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        candidates.insert(0, Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe")
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return None


def get_local_models_state(settings: Settings) -> dict[str, object]:
    """Inspect live Ollama status, installed models, and active selected model."""
    reachable, installed = probe_local_ollama(settings.LLM_BASE_URL)
    override = read_active_model_override(settings)
    active = override or settings.LLM_MODEL
    return {
        "ollama_reachable": reachable,
        "ollama_installed_cli": _find_ollama_bin() is not None,
        "ollama_base_url": settings.LLM_BASE_URL,
        "installed_models": installed,
        "active_model": active,
        "recommended_models": RECOMMENDED_MODELS,
    }


def import_gguf_into_ollama(
    *, gguf_path_raw: str, model_alias: str, settings: Settings
) -> dict[str, object]:
    """Generate hardened Modelfile and register a local .gguf file inside Ollama."""
    alias = model_alias.strip().lower()
    if not _MODEL_ALIAS_RE.match(alias):
        raise AppError(
            code="invalid_model_alias",
            message="Model alias must match [a-z0-9][a-z0-9._:-]{1,63}.",
            status_code=422,
        )

    gguf_path = Path(gguf_path_raw.strip().strip('"')).resolve()
    if not gguf_path.is_file() or gguf_path.suffix.lower() != ".gguf":
        raise AppError(
            code="invalid_gguf_path",
            message="Provide the full path to an existing .gguf model file on this laptop.",
            status_code=422,
        )

    ollama_bin = _find_ollama_bin()
    if ollama_bin is None:
        raise AppError(
            code="ollama_not_installed",
            message="Ollama CLI was not found on PATH. Install Ollama from https://ollama.com/download/windows.",
            status_code=503,
        )

    modelfile_dir = Path(settings.OFFLINE_DATA_DIR).resolve() / "modelfiles"
    modelfile_dir.mkdir(parents=True, exist_ok=True)
    modelfile_path = modelfile_dir / f"Modelfile.{alias.replace(':', '_')}"
    modelfile_text = (
        f"FROM {gguf_path}\n"
        "PARAMETER temperature 0.1\n"
        "PARAMETER top_p 0.85\n"
        "PARAMETER repeat_penalty 1.18\n"
        "PARAMETER repeat_last_n 256\n"
        "PARAMETER num_ctx 8192\n"
        "PARAMETER num_predict 1536\n"
        'PARAMETER stop "<|im_end|>"\n'
        'PARAMETER stop "<|endoftext|>"\n'
        f'SYSTEM """{_HARDENED_SYSTEM_PROMPT}"""\n'
    )
    modelfile_path.write_text(modelfile_text, encoding="utf-8")

    try:
        proc = subprocess.run(  # noqa: S603 - strict argv list, shell=False, validated alias & .gguf path
            [ollama_bin, "create", alias, "-f", str(modelfile_path)],
            shell=False,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AppError(
            code="ollama_import_timeout",
            message="Ollama model import timed out after 5 minutes.",
            status_code=504,
        ) from exc

    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "Unknown Ollama error").strip()[-400:]
        raise AppError(
            code="ollama_import_failed",
            message=f"Ollama import failed: {err_tail}",
            status_code=500,
        )

    active = save_active_model_override(settings, alias)
    return {
        "model_name": active,
        "gguf_path": str(gguf_path),
        "modelfile_path": str(modelfile_path),
        "message": f"Imported and activated local model '{active}' in Ollama.",
    }


async def pull_ollama_model(*, model_name: str, settings: Settings) -> dict[str, object]:
    """Pull a model tag into the local loopback Ollama server."""
    cleaned = model_name.strip().lower()
    if not _PULL_NAME_RE.match(cleaned):
        raise AppError(
            code="invalid_model_name",
            message="Invalid model tag format.",
            status_code=422,
        )
    url = settings.LLM_BASE_URL.rstrip("/") + "/api/pull"
    try:
        async with httpx.AsyncClient(timeout=600.0) as client:
            resp = await client.post(url, json={"model": cleaned, "stream": False})
        if resp.status_code != 200:
            raise AppError(
                code="ollama_pull_failed",
                message=f"Ollama returned HTTP {resp.status_code} while downloading '{cleaned}'.",
                status_code=502,
            )
    except httpx.HTTPError as exc:
        raise AppError(
            code="ollama_unreachable",
            message=(
                f"Local Ollama server is unreachable ({type(exc).__name__}). Start Ollama first."
            ),
            status_code=503,
        ) from exc

    active = save_active_model_override(settings, cleaned)
    return {"model_name": active, "message": f"Downloaded and activated '{active}'."}
