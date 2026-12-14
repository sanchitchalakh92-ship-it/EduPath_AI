"""Provider-agnostic LLM client with structured JSON validation, retries, caching, and offline fallback."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ai_engine.common import TTLCache, redact_pii
from ai_engine.config import EngineConfig, PROMPTS_DIR, get_config

T = TypeVar("T", bound=BaseModel)

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)


@dataclass
class LLMCallResult:
    """Result returned by LLMClient.generate_structured."""

    success: bool
    data: Optional[dict[str, Any]]
    used_fallback: bool
    source: str  # "llm" or "rule_based"
    warnings: list[str]
    error_message: Optional[str] = None
    cached: bool = False


def load_prompt_template(filename: str) -> str:
    """Load a prompt template from ai_engine/prompts/."""
    path = PROMPTS_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    return path.read_text(encoding="utf-8")


def extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Extract and parse a JSON object from raw LLM output."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty response from LLM provider.")

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    match = _JSON_BLOCK_RE.search(text)
    if match:
        parsed = json.loads(match.group(1))
        if isinstance(parsed, dict):
            return parsed

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("LLM response did not contain a valid JSON object.")


class LLMClient:
    """Centralized adapter for Ollama, Groq, Gemini, and OpenAI-compatible endpoints."""

    def __init__(self, config: Optional[EngineConfig] = None) -> None:
        self._explicit_config = config
        cfg = config or get_config()
        self._cache = TTLCache(
            max_size=cfg.llm_cache_max_size,
            ttl_seconds=cfg.llm_cache_ttl_seconds,
        )

    @property
    def config(self) -> EngineConfig:
        return self._explicit_config or get_config()

    def clear_cache(self) -> None:
        self._cache.clear()

    def _cache_key(self, system_prompt: str, user_prompt: str, provider: str, model: str) -> str:
        raw = f"{provider}|{model}|{system_prompt}|{user_prompt}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _call_provider(
        self,
        system_prompt: str,
        user_prompt: str,
        cfg: EngineConfig,
    ) -> str:
        """Dispatch HTTP request to the configured LLM provider."""
        provider = cfg.llm_provider
        timeout = httpx.Timeout(cfg.llm_timeout)

        # Scrub PII before any external HTTP transmission
        safe_system = redact_pii(system_prompt)
        safe_user = redact_pii(user_prompt)

        if provider == "ollama":
            base = cfg.llm_base_url or "http://localhost:11434"
            url = f"{base}/api/chat"
            payload = {
                "model": cfg.llm_model,
                "messages": [
                    {"role": "system", "content": safe_system},
                    {"role": "user", "content": safe_user},
                ],
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.2},
            }
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, json=payload)
                self._check_http_status(resp)
                body = resp.json()
                return str(body.get("message", {}).get("content", ""))

        if provider == "groq":
            if not cfg.llm_api_key:
                raise RuntimeError("LLM_API_KEY is required for Groq provider.")
            base = (
                cfg.llm_base_url
                if cfg.llm_base_url and "localhost" not in cfg.llm_base_url
                else "https://api.groq.com/openai/v1"
            )
            url = f"{base}/chat/completions"
            headers = {
                "Authorization": f"Bearer {cfg.llm_api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": cfg.llm_model,
                "messages": [
                    {"role": "system", "content": safe_system},
                    {"role": "user", "content": safe_user},
                ],
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            }
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, headers=headers, json=payload)
                self._check_http_status(resp)
                body = resp.json()
                return str(body["choices"][0]["message"]["content"])

        if provider == "gemini":
            if not cfg.llm_api_key:
                raise RuntimeError("LLM_API_KEY is required for Gemini provider.")
            base = (
                cfg.llm_base_url
                if cfg.llm_base_url and "localhost" not in cfg.llm_base_url
                else "https://generativelanguage.googleapis.com/v1beta"
            )
            url = f"{base}/models/{cfg.llm_model}:generateContent"
            params = {"key": cfg.llm_api_key}
            payload = {
                "systemInstruction": {"parts": [{"text": safe_system}]},
                "contents": [{"role": "user", "parts": [{"text": safe_user}]}],
                "generationConfig": {
                    "temperature": 0.2,
                    "responseMimeType": "application/json",
                },
            }
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, params=params, json=payload)
                self._check_http_status(resp)
                body = resp.json()
                candidates = body.get("candidates", [])
                if not candidates:
                    raise ValueError("Gemini returned no candidates.")
                parts = candidates[0].get("content", {}).get("parts", [])
                return "".join(str(p.get("text", "")) for p in parts)

        if provider in {"openai", "openai_compatible"}:
            base = cfg.llm_base_url or "https://api.openai.com/v1"
            url = f"{base}/chat/completions"
            headers = {"Content-Type": "application/json"}
            if cfg.llm_api_key:
                headers["Authorization"] = f"Bearer {cfg.llm_api_key}"
            payload = {
                "model": cfg.llm_model,
                "messages": [
                    {"role": "system", "content": safe_system},
                    {"role": "user", "content": safe_user},
                ],
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            }
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, headers=headers, json=payload)
                self._check_http_status(resp)
                body = resp.json()
                return str(body["choices"][0]["message"]["content"])

        raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")

    @staticmethod
    def _check_http_status(resp: httpx.Response) -> None:
        if resp.status_code == 429:
            raise RuntimeError("Rate limit exceeded by LLM provider (HTTP 429).")
        resp.raise_for_status()

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_model: Optional[Type[T]] = None,
        fallback_fn: Callable[[], dict[str, Any]],
        use_cache: bool = True,
    ) -> LLMCallResult:
        """Call configured LLM with schema validation, retry-once, and deterministic fallback."""
        cfg = self.config
        if cfg.offline_mode:
            return LLMCallResult(
                success=True,
                data=fallback_fn(),
                used_fallback=True,
                source="rule_based",
                warnings=["AI_OFFLINE_MODE is enabled. Deterministic fallback was used."],
            )

        key = self._cache_key(system_prompt, user_prompt, cfg.llm_provider, cfg.llm_model)
        if use_cache:
            cached = self._cache.get(key)
            if cached is not None:
                return LLMCallResult(
                    success=True,
                    data=cached,
                    used_fallback=False,
                    source="llm",
                    warnings=[],
                    cached=True,
                )

        max_attempts = 1 + max(1, cfg.llm_max_retries)
        last_error: Optional[str] = None
        current_user_prompt = user_prompt

        for attempt in range(max_attempts):
            try:
                raw = self._call_provider(system_prompt, current_user_prompt, cfg)
                parsed = extract_json_payload(raw)
                if schema_model is not None:
                    validated = schema_model.model_validate(parsed)
                    parsed = validated.model_dump()
                if use_cache:
                    self._cache.set(key, parsed)
                return LLMCallResult(
                    success=True,
                    data=parsed,
                    used_fallback=False,
                    source="llm",
                    warnings=[],
                )
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_error = f"LLM provider unavailable/timeout: {exc}"
                break
            except RuntimeError as exc:
                last_error = str(exc)
                if "Rate limit" in last_error or "LLM_API_KEY" in last_error:
                    break
            except (ValueError, json.JSONDecodeError, ValidationError, KeyError, IndexError) as exc:
                last_error = f"Invalid structured output on attempt {attempt + 1}: {exc}"
                current_user_prompt = (
                    f"{user_prompt}\n\n"
                    "CORRECTION: Your previous output failed strict JSON schema validation "
                    f"({exc}). Return ONLY a valid JSON object matching the exact schema."
                )
            except Exception as exc:  # pragma: no cover - defensive guard
                last_error = f"Unexpected LLM error: {exc}"
                break

        warnings = [
            f"LLM provider unavailable or returned invalid output ({last_error}). Deterministic fallback was used."
        ]
        return LLMCallResult(
            success=True,
            data=fallback_fn(),
            used_fallback=True,
            source="rule_based",
            warnings=warnings,
            error_message=last_error,
        )


_DEFAULT_CLIENT: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """Return a shared LLMClient instance."""
    global _DEFAULT_CLIENT
    if _DEFAULT_CLIENT is None:
        _DEFAULT_CLIENT = LLMClient()
    return _DEFAULT_CLIENT
