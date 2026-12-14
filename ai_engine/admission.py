"""Module 6: Citation-Grounded Admission RAG Assistant & Deterministic Eligibility Checker."""

from __future__ import annotations

import re
from typing import Any, Optional

import numpy as np
from pydantic import BaseModel, Field, ValidationError
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ai_engine.common import build_error_response, build_response, format_validation_error, load_json_file
from ai_engine.config import DATA_DIR, get_config
from ai_engine.llm_client import get_llm_client, load_prompt_template
from ai_engine.schemas import (
    AdmissionAnswerOutput,
    AdmissionCitation,
    AdmissionQuestionInput,
    EligibilityCheckInput,
    EligibilityCheckOutput,
)

NO_ANSWER_FALLBACK = (
    "I don't have that information in my verified knowledge base. Please contact the admissions office."
)

ADMISSION_DISCLAIMER = (
    "Admission guidance is strictly grounded in verified institutional documents. Final admission "
    "offers and fee waivers are subject to official verification by the Admissions Office."
)

_MULTILINGUAL_TERM_MAP = {
    # Hindi transliterated / Devanagari common terms -> English retrieval tokens
    "शुल्क": "fees tuition",
    "फीस": "fees tuition",
    "छात्रवृत्ति": "scholarship waiver",
    "पात्रता": "eligibility marks subjects",
    "प्रवेश": "admission procedure apply",
    "अंतिम": "deadline",
    "तिथि": "dates deadline",
    "दस्तावेज": "documents",
    # Spanish common terms -> English retrieval tokens
    "beca": "scholarship waiver",
    "becas": "scholarship waiver",
    "requisitos": "eligibility qualification subjects",
    "elegibilidad": "eligibility marks subjects",
    "tarifa": "fees tuition",
    "matrícula": "fees tuition",
    "matricula": "fees tuition",
    "plazo": "deadline dates",
    "fecha": "deadline dates",
    "documentos": "documents",
    "admisión": "admission procedure",
    "admision": "admission procedure",
}

_KB_CACHE: Optional[dict[str, Any]] = None
_CHUNKS_CACHE: Optional[list[dict[str, Any]]] = None


def _get_kb() -> dict[str, Any]:
    global _KB_CACHE
    if _KB_CACHE is None:
        _KB_CACHE = load_json_file(DATA_DIR / "admission_faq.json")
    return _KB_CACHE


def _chunk_documents(kb: dict[str, Any]) -> list[dict[str, Any]]:
    """Split verified KB documents into overlapping sentence-group chunks with metadata."""
    chunks: list[dict[str, Any]] = []
    for doc in kb.get("documents", []):
        if doc.get("verification_status") != "verified":
            continue
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", doc["content"]) if s.strip()]
        if len(sentences) <= 2:
            chunk_texts = [doc["content"]]
        else:
            chunk_texts = []
            for i in range(0, len(sentences), 2):
                group = " ".join(sentences[i : i + 3])
                if group:
                    chunk_texts.append(group)
        for idx, text in enumerate(chunk_texts, start=1):
            chunks.append(
                {
                    "chunk_id": f"{doc['document_id']}_C{idx}",
                    "document_id": doc["document_id"],
                    "title": doc["title"],
                    "source_ref": doc["source_ref"],
                    "section": doc["section"],
                    "version": doc["version"],
                    "verification_status": doc["verification_status"],
                    "program": doc.get("program", "All"),
                    "tags": doc.get("tags", []),
                    "text": text,
                }
            )
    return chunks


def _get_chunks() -> list[dict[str, Any]]:
    global _CHUNKS_CACHE
    if _CHUNKS_CACHE is None:
        _CHUNKS_CACHE = _chunk_documents(_get_kb())
    return _CHUNKS_CACHE


def _normalize_query(question: str) -> str:
    cleaned = question.strip().lower()
    extra_tokens: list[str] = []
    for foreign, eng in _MULTILINGUAL_TERM_MAP.items():
        if foreign in cleaned:
            extra_tokens.append(eng)
    if extra_tokens:
        cleaned = f"{cleaned} {' '.join(extra_tokens)}"
    return cleaned


def _hybrid_retrieve(
    query: str,
    *,
    program_filter: Optional[str] = None,
    top_k: int = 3,
    min_threshold: float = 0.16,
) -> list[tuple[dict[str, Any], float]]:
    """Combine keyword/tag matching with TF-IDF vector cosine similarity."""
    chunks = _get_chunks()
    if program_filter:
        pf = program_filter.strip().lower()
        filtered = [c for c in chunks if c["program"].lower() in {"all", pf}]
        if filtered:
            chunks = filtered

    if not chunks:
        return []

    norm_q = _normalize_query(query)
    q_tokens = {tok for tok in re.findall(r"[a-z0-9.+]+", norm_q) if len(tok) >= 2}
    if not q_tokens:
        return []

    corpus = [norm_q] + [f"{c['title']} {' '.join(c['tags'])} {c['text']}".lower() for c in chunks]
    vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
    try:
        mat = vec.fit_transform(corpus)
        vec_sims = cosine_similarity(mat[0:1], mat[1:])[0]
    except ValueError:
        vec_sims = np.zeros(len(chunks))

    scored: list[tuple[dict[str, Any], float]] = []
    for idx, chunk in enumerate(chunks):
        chunk_tokens = set(re.findall(r"[a-z0-9.+]+", f"{chunk['title']} {' '.join(chunk['tags'])} {chunk['text']}".lower()))
        kw_overlap = len(q_tokens & chunk_tokens) / max(1, len(q_tokens))
        tag_hits = sum(1 for t in chunk["tags"] if t.lower() in norm_q)
        kw_score = min(1.0, kw_overlap + 0.15 * tag_hits)
        hybrid = 0.55 * float(vec_sims[idx]) + 0.45 * kw_score
        if hybrid >= min_threshold:
            scored.append((chunk, round(min(1.0, hybrid), 4)))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:top_k]


class _AdmissionLLMResponse(BaseModel):
    answer: str
    cited_document_ids: list[str] = Field(default_factory=list)
    grounded: bool = True


def answer_admission_question(admission_context: Any) -> dict[str, Any]:
    """Answer an admission question strictly from verified KB documents with citations."""
    try:
        req = (
            admission_context
            if isinstance(admission_context, AdmissionQuestionInput)
            else AdmissionQuestionInput.model_validate(admission_context)
        )
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="rule_based")

    retrieved = _hybrid_retrieve(
        req.question,
        program_filter=req.program_filter,
        top_k=req.top_k,
    )
    if not retrieved:
        out = AdmissionAnswerOutput(
            answer=NO_ANSWER_FALLBACK,
            citations=[],
            grounded=False,
            confidence=0.0,
            language=req.language,
            advisory_disclaimer=ADMISSION_DISCLAIMER,
        )
        return build_response(
            status="success",
            source="rule_based",
            data=out.model_dump(),
            confidence=0.0,
            warnings=["No verified institutional document matched the query above relevance threshold."],
        )

    citations = [
        AdmissionCitation(
            document_id=chunk["document_id"],
            title=chunk["title"],
            source_ref=chunk["source_ref"],
            section=chunk["section"],
            excerpt=chunk["text"],
            version=chunk["version"],
            verification_status=chunk["verification_status"],
            relevance_score=score,
        )
        for chunk, score in retrieved
    ]

    # Deduplicate citations by document_id while keeping top excerpt
    dedup_citations: list[AdmissionCitation] = []
    seen_docs: set[str] = set()
    for c in citations:
        if c.document_id not in seen_docs:
            seen_docs.add(c.document_id)
            dedup_citations.append(c)

    top_excerpts = " ".join(c.excerpt for c in dedup_citations[:2])
    det_answer = f"Based on verified institutional records ({', '.join(c.document_id for c in dedup_citations[:2])}): {top_excerpts}"
    if req.language.lower().startswith("hi"):
        det_answer = f"[Verified Policy Summary - Hindi Notice: कृपया आधिकारिक नीति अंग्रेजी स्रोत के अनुसार देखें] {det_answer}"
    elif req.language.lower().startswith("es"):
        det_answer = f"[Resumen verificado - Política institucional] {det_answer}"

    warnings: list[str] = []
    source = "rule_based"
    status = "success"
    final_answer = det_answer
    final_citations = dedup_citations
    grounded = True

    cfg = get_config()
    if not cfg.offline_mode:
        template = load_prompt_template("admission_prompt.txt")
        chunks_payload = [c.model_dump() for c in dedup_citations]
        user_prompt = (
            template.replace("{delimited_question}", req.question[:1000])
            + f"\n\ntarget_language={req.language}\nretrieved_chunks={chunks_payload}"
        )
        llm_res = get_llm_client().generate_structured(
            system_prompt="Answer strictly from retrieved_chunks with valid document_id citations in JSON.",
            user_prompt=user_prompt,
            schema_model=_AdmissionLLMResponse,
            fallback_fn=lambda: {
                "answer": det_answer,
                "cited_document_ids": [c.document_id for c in dedup_citations],
                "grounded": True,
            },
        )
        warnings.extend(llm_res.warnings)
        if llm_res.data and not llm_res.used_fallback:
            valid_doc_ids = {c.document_id for c in dedup_citations}
            cited_ids = [
                did for did in llm_res.data.get("cited_document_ids", []) if did in valid_doc_ids
            ]
            if llm_res.data.get("grounded") and cited_ids:
                source = "llm"
                final_answer = llm_res.data["answer"]
                final_citations = [c for c in dedup_citations if c.document_id in cited_ids]
            elif not llm_res.data.get("grounded"):
                source = "llm"
                final_answer = NO_ANSWER_FALLBACK
                final_citations = []
                grounded = False
            else:
                # Citation validation failed: fall back deterministically
                status = "fallback"
                warnings.append("LLM response lacked valid knowledge-base citations; deterministic grounded answer used.")
        else:
            status = "fallback"

    top_rel = max(score for _, score in retrieved)
    confidence = round(min(0.96, 0.55 + top_rel * 0.45), 4) if grounded else 0.0

    output = AdmissionAnswerOutput(
        answer=final_answer,
        citations=final_citations,
        grounded=grounded,
        confidence=confidence,
        language=req.language,
        advisory_disclaimer=ADMISSION_DISCLAIMER,
    )
    return build_response(
        status=status,  # type: ignore[arg-type]
        source=source,  # type: ignore[arg-type]
        data=output.model_dump(),
        confidence=confidence,
        warnings=warnings,
    )


def check_admission_eligibility(eligibility_context: Any) -> dict[str, Any]:
    """Deterministic rule-based admission eligibility checker (never LLM-decided)."""
    try:
        req = (
            eligibility_context
            if isinstance(eligibility_context, EligibilityCheckInput)
            else EligibilityCheckInput.model_validate(eligibility_context)
        )
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="rule_based")

    kb = _get_kb()
    rules_map: dict[str, Any] = kb.get("eligibility_rules", {})
    rule = next(
        (v for k, v in rules_map.items() if k.lower() == req.program.strip().lower()),
        None,
    )
    if rule is None:
        out = EligibilityCheckOutput(
            program=req.program,
            eligibility_status="needs_manual_review",
            missing_fields=[],
            rule_checks=[],
            rule_explanation=(
                f"Program '{req.program}' does not have automated rules in the verified eligibility catalog; "
                "escalated for admissions office manual review."
            ),
            source_document_id=None,
            advisory_disclaimer=ADMISSION_DISCLAIMER,
        )
        return build_response(
            status="success",
            source="rule_based",
            data=out.model_dump(),
            confidence=0.60,
            warnings=["Unknown program name; manual review recommended."],
        )

    missing_fields: list[str] = []
    if not req.qualification:
        missing_fields.append("qualification")
    if req.marks_percentage is None:
        missing_fields.append("marks_percentage")
    if not req.subjects:
        missing_fields.append("subjects")
    if rule.get("requires_entrance_score") and req.entrance_score is None:
        missing_fields.append("entrance_score")

    if missing_fields:
        out = EligibilityCheckOutput(
            program=req.program,
            eligibility_status="missing_information",
            missing_fields=missing_fields,
            rule_checks=[],
            rule_explanation=(
                f"Cannot complete eligibility check for {req.program}; missing required field(s): "
                f"{', '.join(missing_fields)}."
            ),
            source_document_id=rule.get("source_document_id"),
            advisory_disclaimer=ADMISSION_DISCLAIMER,
        )
        return build_response(
            status="success",
            source="rule_based",
            data=out.model_dump(),
            confidence=0.95,
            warnings=[],
        )

    checks: list[dict[str, Any]] = []
    failed_reasons: list[str] = []
    manual_reasons: list[str] = []

    # 1. Qualification check
    qual_low = (req.qualification or "").strip().lower()
    accepted_quals = [q.lower() for q in rule.get("accepted_qualifications", [])]
    qual_ok = any(aq in qual_low or qual_low in aq for aq in accepted_quals)
    checks.append({"rule": "qualification", "passed": qual_ok, "value": req.qualification})
    if not qual_ok:
        manual_reasons.append(f"Qualification '{req.qualification}' requires equivalency review.")

    # 2. Marks percentage check
    min_marks = (
        float(rule["relaxed_min_marks_percentage"])
        if req.category_relaxation_applicable
        else float(rule["min_marks_percentage"])
    )
    marks_val = float(req.marks_percentage or 0.0)
    marks_ok = marks_val >= min_marks
    checks.append({"rule": "min_marks_percentage", "passed": marks_ok, "required": min_marks, "actual": marks_val})
    if not marks_ok:
        failed_reasons.append(f"Marks {marks_val}% are below minimum requirement ({min_marks}%).")

    # 3. Subjects check
    subj_low = {s.strip().lower() for s in req.subjects}
    if rule.get("required_subjects"):
        req_subjs = [s.lower() for s in rule["required_subjects"]]
        missing_subjs = [s for s in req_subjs if s not in subj_low]
        subj_ok = len(missing_subjs) == 0
        checks.append({"rule": "required_subjects", "passed": subj_ok, "missing": missing_subjs})
        if not subj_ok:
            failed_reasons.append(f"Missing mandatory subject(s): {', '.join(missing_subjs)}.")
    elif rule.get("required_subjects_any_of"):
        any_subjs = [s.lower() for s in rule["required_subjects_any_of"]]
        subj_ok = any(s in subj_low for s in any_subjs)
        checks.append({"rule": "required_subjects_any_of", "passed": subj_ok, "accepted": any_subjs})
        if not subj_ok:
            failed_reasons.append(f"Must include at least one of: {', '.join(any_subjs)}.")

    # 4. Entrance score check
    if rule.get("requires_entrance_score"):
        min_ent = float(rule.get("min_entrance_score", 0.0))
        ent_val = float(req.entrance_score or 0.0)
        ent_ok = ent_val >= min_ent
        checks.append({"rule": "entrance_score", "passed": ent_ok, "required": min_ent, "actual": ent_val})
        if not ent_ok:
            failed_reasons.append(f"Entrance score {ent_val} is below minimum qualifying cutoff ({min_ent}).")

    if failed_reasons:
        status_val = "not_eligible"
        explanation = " ".join(failed_reasons)
    elif manual_reasons:
        status_val = "needs_manual_review"
        explanation = " ".join(manual_reasons)
    else:
        status_val = "eligible"
        explanation = f"Applicant meets all verified minimum criteria for {req.program}."

    out = EligibilityCheckOutput(
        program=req.program,
        eligibility_status=status_val,  # type: ignore[arg-type]
        missing_fields=[],
        rule_checks=checks,
        rule_explanation=explanation,
        source_document_id=rule.get("source_document_id"),
        advisory_disclaimer=ADMISSION_DISCLAIMER,
    )
    return build_response(
        status="success",
        source="rule_based",
        data=out.model_dump(),
        confidence=0.98 if status_val != "needs_manual_review" else 0.70,
        warnings=[],
    )
