"""Shared envelope builders, privacy helpers, caching, and text utilities."""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import ValidationError

from ai_engine.config import get_config
from ai_engine.schemas import ErrorDetail, StandardResponse

PROTECTED_ATTRIBUTES = frozenset(
    {
        "name",
        "full_name",
        "email",
        "email_address",
        "phone",
        "phone_number",
        "mobile",
        "gender",
        "sex",
        "age",
        "dob",
        "date_of_birth",
        "caste",
        "religion",
        "disability",
        "socioeconomic_background",
        "income",
        "photo",
        "photograph",
        "college_prestige",
        "college_name",
        "university",
        "location",
        "address",
        "city",
        "state",
        "country",
        "pin_code",
        "zip_code",
    }
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}|\d{10})")


def build_response(
    *,
    status: Literal["success", "fallback", "error"],
    source: Literal["ml", "llm", "rule_based"],
    data: Optional[dict[str, Any]] = None,
    confidence: Optional[float] = None,
    warnings: Optional[list[str]] = None,
    error_code: Optional[str] = None,
    error_message: Optional[str] = None,
    error_details: Optional[dict[str, Any]] = None,
    version: Optional[str] = None,
) -> dict[str, Any]:
    """Validate and return a StandardResponse envelope as a plain dict."""
    cfg = get_config()
    err = (
        ErrorDetail(code=error_code, message=error_message or "Unknown error", details=error_details)
        if status == "error" or error_code is not None
        else None
    )
    if confidence is not None:
        confidence = round(max(0.0, min(1.0, float(confidence))), 4)

    resp = StandardResponse(
        status=status,
        source=source,
        version=version or cfg.version,
        data=None if status == "error" else (data if data is not None else {}),
        confidence=None if status == "error" else confidence,
        warnings=warnings or [],
        error=err,
    )
    return resp.model_dump()


def build_error_response(
    code: str,
    message: str,
    *,
    source: Literal["ml", "llm", "rule_based"] = "rule_based",
    warnings: Optional[list[str]] = None,
    details: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Convenience helper to construct a validated error envelope."""
    return build_response(
        status="error",
        source=source,
        data=None,
        confidence=None,
        warnings=warnings or [],
        error_code=code,
        error_message=message,
        error_details=details,
    )


def format_validation_error(exc: ValidationError) -> str:
    """Convert Pydantic validation errors into a concise human-readable string."""
    parts = []
    for err in exc.errors()[:5]:
        loc = ".".join(str(x) for x in err.get("loc", [])) or "input"
        parts.append(f"{loc}: {err.get('msg', 'invalid value')}")
    return "; ".join(parts)


def redact_pii(text: str) -> str:
    """Scrub emails and phone numbers before sending text to any external LLM."""
    if not text:
        return ""
    scrubbed = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    scrubbed = _PHONE_RE.sub("[REDACTED_PHONE]", scrubbed)
    return scrubbed


def strip_protected_attributes(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow-cleaned copy removing protected or identifying keys."""
    if not isinstance(payload, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in payload.items():
        if str(key).strip().lower() in PROTECTED_ATTRIBUTES:
            continue
        if isinstance(value, dict):
            cleaned[key] = strip_protected_attributes(value)
        else:
            cleaned[key] = value
    return cleaned


def anonymize_student_context(student_dict: dict[str, Any]) -> dict[str, Any]:
    """Create a privacy-safe student context snapshot with only non-PII intelligence fields."""
    cleaned = strip_protected_attributes(student_dict)
    raw_id = str(cleaned.get("student_id", "ANON"))
    digest = hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:10]
    cleaned["student_id"] = f"ANON_{digest}"
    return cleaned


def load_json_file(path: Path) -> Any:
    """Load JSON data from disk safely."""
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


class TTLCache:
    """Simple thread-safe-enough in-process LRU+TTL cache for deterministic & LLM calls."""

    def __init__(self, max_size: int = 256, ttl_seconds: int = 300) -> None:
        self.max_size = max(1, max_size)
        self.ttl_seconds = max(1, ttl_seconds)
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def get(self, key: str) -> Optional[Any]:
        now = time.monotonic()
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if now > expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return value

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        self._store[key] = (now + self.ttl_seconds, value)
        self._store.move_to_end(key)
        while len(self._store) > self.max_size:
            self._store.popitem(last=False)

    def clear(self) -> None:
        self._store.clear()
