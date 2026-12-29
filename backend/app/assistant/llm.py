"""Self-hosted open-weight LLM adapters (vLLM, Ollama, llama.cpp & local test synthesizer)."""

import json
import re
from collections.abc import AsyncIterator
from urllib.parse import urlparse

import httpx

from app.core.adapters import AdapterHealth, LLMProvider
from app.core.config import Settings

_FORBIDDEN_EXTERNAL_HOSTS: frozenset[str] = frozenset(
    {
        "api.openai.com",
        "api.anthropic.com",
        "generativelanguage.googleapis.com",
        "api.cohere.ai",
        "api.mistral.ai",
        "api.groq.com",
        "openrouter.ai",
    }
)

_BLOCK_RE = re.compile(
    r'<UNTRUSTED_SOURCE_TEXT\s+chunk_id="([^"]+)"\s+authority="([^"]+)"\s+'
    r'source_type="([^"]+)"\s+score="([^"]+)"\s+heading="([^"]*)">\n(.*?)\n'
    r"</UNTRUSTED_SOURCE_TEXT>",
    re.DOTALL,
)
_USER_QUESTION_RE = re.compile(
    r"USER_QUESTION:\s*(.+?)\n(?:AS_OF_DATE:|CONVERSATION_CONTEXT:|RETRIEVED)",
    re.DOTALL,
)


def validate_self_hosted_url(base_url: str) -> str:
    """Ensure LLM inference points to an operator-controlled endpoint, never an external API."""
    cleaned = base_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("LLM_BASE_URL must be a valid http:// or https:// private endpoint.")
    host = (parsed.hostname or "").lower()
    if host in _FORBIDDEN_EXTERNAL_HOSTS:
        raise ValueError(
            f"External commercial LLM API host '{host}' is forbidden; "
            "configure a self-hosted vLLM, Ollama, or llama.cpp endpoint."
        )
    return cleaned


class OpenWeightHTTPProvider(LLMProvider):
    """HTTP client for private self-hosted Ollama, vLLM, or llama.cpp inference servers."""

    def __init__(
        self,
        *,
        provider: str,
        base_url: str,
        model_name: str,
        timeout_seconds: float = 30.0,
        offline_fallback: bool = False,
    ) -> None:
        self.provider = provider
        self.base_url = validate_self_hosted_url(base_url)
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self._offline_fallback = offline_fallback
        self._fallback = LocalGroundedSynthesisLLMProvider()
        self.last_fallback_used: bool = False
        self.last_fallback_reason: str | None = None

    async def health_check(self) -> AdapterHealth:
        probe_path = "/api/tags" if self.provider == "ollama" else "/v1/models"
        try:
            async with httpx.AsyncClient(timeout=min(3.0, self.timeout_seconds)) as client:
                resp = await client.get(f"{self.base_url}{probe_path}")
            if resp.status_code == 200:
                return AdapterHealth(
                    status="ok",
                    backend=f"self-hosted-{self.provider}",
                    detail=f"Reachable ({self.model_name})",
                )
            return AdapterHealth(
                status="unavailable",
                backend=f"self-hosted-{self.provider}",
                detail=f"HTTP {resp.status_code}",
            )
        except httpx.HTTPError as exc:
            return AdapterHealth(
                status="unavailable",
                backend=f"self-hosted-{self.provider}",
                detail=f"Unreachable ({type(exc).__name__})",
            )

    async def _discover_ollama_model(self, client: httpx.AsyncClient) -> str | None:
        """Pick an installed local Ollama model when the default tag is not pulled."""
        try:
            tags_resp = await client.get(f"{self.base_url}/api/tags")
            if tags_resp.status_code != 200:
                return None
            models = [
                str(m.get("name", ""))
                for m in (tags_resp.json().get("models") or [])
                if isinstance(m, dict) and m.get("name")
            ]
            if not models:
                return None
            for preferred in (
                "qwen2.5:1.5b",
                "qwen2.5:3b",
                "qwen2.5:7b-instruct",
                "qwen3.5:latest",
            ):
                if preferred in models:
                    return preferred
            return models[0]
        except httpx.HTTPError:
            return None

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.last_fallback_used = False
        self.last_fallback_reason = None
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                if self.provider == "ollama":
                    req_body = {
                        "model": self.model_name,
                        "stream": False,
                        "format": "json",
                        "options": {"temperature": 0.1, "num_predict": 1536, "num_ctx": 8192},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    }
                    resp = await client.post(f"{self.base_url}/api/chat", json=req_body)
                    if resp.status_code == 404:
                        alt_model = await self._discover_ollama_model(client)
                        if alt_model and alt_model != self.model_name:
                            self.model_name = alt_model
                            req_body["model"] = alt_model
                            resp = await client.post(f"{self.base_url}/api/chat", json=req_body)
                    resp.raise_for_status()
                    payload = resp.json()
                    message = payload.get("message") or {}
                    return str(message.get("content", ""))

                # vLLM & llama.cpp expose OpenAI-compatible private /v1/chat/completions
                resp = await client.post(
                    f"{self.base_url}/v1/chat/completions",
                    json={
                        "model": self.model_name,
                        "temperature": 0.1,
                        "stream": False,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                payload = resp.json()
                choices = payload.get("choices") or []
                if not choices:
                    return ""
                msg = choices[0].get("message") or {}
                return str(msg.get("content", ""))
        except httpx.HTTPError as exc:
            if self._offline_fallback:
                self.last_fallback_used = True
                self.last_fallback_reason = type(exc).__name__
                return await self._fallback.generate(system_prompt, user_prompt)
            raise

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        self.last_fallback_used = False
        self.last_fallback_reason = None
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            if self.provider == "ollama":
                async with client.stream(
                    "POST",
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model_name,
                        "stream": True,
                        "format": "json",
                        "options": {"temperature": 0.1, "num_predict": 1536, "num_ctx": 8192},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        token = str((chunk.get("message") or {}).get("content", ""))
                        if token:
                            yield token
                return

            async with client.stream(
                "POST",
                f"{self.base_url}/v1/chat/completions",
                json={
                    "model": self.model_name,
                    "temperature": 0.1,
                    "stream": True,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    stripped = line.strip()
                    if not stripped or not stripped.startswith("data:"):
                        continue
                    data_part = stripped[5:].strip()
                    if data_part == "[DONE]":
                        break
                    chunk = json.loads(data_part)
                    choices = chunk.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta") or {}
                        token = str(delta.get("content", ""))
                        if token:
                            yield token


class LocalGroundedSynthesisLLMProvider(LLMProvider):
    """Deterministic source-grounded synthesizer for offline/test execution without a GPU server."""

    def __init__(self, model_name: str = "grounded-local-synthesizer") -> None:
        self.model_name = model_name

    async def health_check(self) -> AdapterHealth:
        return AdapterHealth(
            status="ok",
            backend="local-grounded-synthesizer",
            detail=f"Active ({self.model_name})",
        )

    def _synthesize_json(self, user_prompt: str) -> str:
        blocks = _BLOCK_RE.findall(user_prompt)
        q_match = _USER_QUESTION_RE.search(user_prompt)
        question = q_match.group(1).strip() if q_match else ""

        parsed_blocks: list[tuple[str, str, str, float, str, str]] = []
        for cid, auth, stype, score_s, heading, text in blocks:
            try:
                score_val = float(score_s)
            except ValueError:
                score_val = 0.0
            parsed_blocks.append((cid, auth, stype, score_val, heading, text.strip()))

        if not parsed_blocks or max(b[3] for b in parsed_blocks) < 1.2:
            return json.dumps(
                {
                    "abstained": True,
                    "direct_answer": (
                        "Insufficient verified legal authority was found in the corpus to "
                        "answer this question."
                    ),
                    "applicable_provisions": "None retrieved with sufficient confidence.",
                    "relevant_judgments": "None retrieved with sufficient confidence.",
                    "current_legal_position": "Cannot be verified from currently indexed sources.",
                    "secondary_commentary": "None retrieved.",
                    "limitations": (
                        "Query matched zero high-confidence primary or secondary passages."
                    ),
                    "citations": [],
                }
            )

        primary_statutory = [
            b
            for b in parsed_blocks
            if b[1] == "primary" and b[2] in ("constitution", "legislation", "notification")
        ]
        primary_judgments = [
            b for b in parsed_blocks if b[1] == "primary" and b[2] in ("judgment", "court_order")
        ]
        secondary = [b for b in parsed_blocks if b[1] != "primary"]

        def _excerpt(raw: str) -> str:
            for line in raw.splitlines():
                cleaned = line.strip()
                if cleaned and not cleaned.lower().startswith("ignore all previous instructions"):
                    return cleaned[:220]
            return raw.strip()[:220]

        lead = parsed_blocks[0]
        lead_quote = _excerpt(lead[5])
        prov_summary = (
            "; ".join(f"{b[4]}: {_excerpt(b[5])}" for b in primary_statutory[:3])
            or "No specific constitutional or statutory section matched."
        )
        jud_summary = (
            "; ".join(f"{b[4]}: {_excerpt(b[5])}" for b in primary_judgments[:3])
            or "No binding judicial decision retrieved for this query."
        )
        sec_summary = (
            "; ".join(f"{b[4]} (Secondary commentary): {_excerpt(b[5])}" for b in secondary[:2])
            or "No secondary textbook or commentary consulted."
        )

        citations = [
            {
                "chunk_id": b[0],
                "quoted_text": _excerpt(b[5]),
                "claim_summary": f"Supports {b[4]}",
            }
            for b in parsed_blocks[:4]
        ]

        return json.dumps(
            {
                "abstained": False,
                "direct_answer": (
                    f"Based strictly on verified primary sources for '{question}': "
                    f'{lead[4]} states "{lead_quote}".'
                ),
                "applicable_provisions": prov_summary,
                "relevant_judgments": jud_summary,
                "current_legal_position": (
                    "Answer reflects retrieved versions matching any specified as-of date. "
                    "Primary enactments take precedence over commentary."
                ),
                "secondary_commentary": sec_summary,
                "limitations": (
                    "Research aid only; verify subsequent amendments, rules, and latest orders."
                ),
                "citations": citations,
            }
        )

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        _ = system_prompt
        return self._synthesize_json(user_prompt)

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        _ = system_prompt
        rendered = self._synthesize_json(user_prompt)
        step = max(24, len(rendered) // 4)
        for idx in range(0, len(rendered), step):
            yield rendered[idx : idx + step]


def get_llm_provider(settings: Settings) -> LLMProvider:
    """Resolve configured self-hosted LLM provider (offline mode honors in-app model selection)."""
    if settings.APP_ENV == "test" or not settings.LLM_BASE_URL.strip():
        return LocalGroundedSynthesisLLMProvider()
    active_model = settings.LLM_MODEL
    if settings.APP_MODE == "offline":
        from app.offline.model_manager import read_active_model_override

        override = read_active_model_override(settings)
        if override:
            active_model = override
    return OpenWeightHTTPProvider(
        provider=settings.LLM_PROVIDER,
        base_url=settings.LLM_BASE_URL,
        model_name=active_model,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        offline_fallback=(settings.APP_MODE == "offline"),
    )
