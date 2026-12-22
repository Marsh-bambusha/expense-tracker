"""Optional local Ollama parser for natural-language questions.

Privacy rules:
- Active only when ASK_USE_LLM=true and Ollama is reachable at OLLAMA_URL.
- Sends ONLY the question text and the list of valid category names — never transaction data.
- Output must pass Pydantic StructuredQuery validation; on any failure, falls back to rule-based parser.
- Logs only that a fallback happened, never the question text or model output.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date
from typing import Any

from pydantic import ValidationError

from src.ask.parser import parse_question as rule_parse_question
from src.ask.schema import StructuredQuery
from src.config import DEFAULT_CATEGORIES, OLLAMA_MODEL, OLLAMA_URL

logger = logging.getLogger(__name__)


def _is_llm_enabled() -> bool:
    return os.getenv("ASK_USE_LLM", "false").strip().lower() in {"1", "true", "yes"}


def _build_system_prompt(categories: list[str], today: date) -> str:
    cats = ", ".join(sorted(set(categories + ["Miscellaneous"])))
    return (
        "Convert the user's spending question into ONLY a JSON object with keys: "
        "intent (one of: total, compare, largest, list, over_budget), "
        "category (string from valid categories or null), "
        "start_date (YYYY-MM-DD or null), end_date (YYYY-MM-DD or null), "
        "comparison_start_date (YYYY-MM-DD or null), comparison_end_date (YYYY-MM-DD or null), "
        "period_label (string or null), comparison_label (string or null). "
        f"Valid categories: {cats}. Today is {today.isoformat()}. "
        "Do not calculate numbers. Do not include markdown fences or extra text."
    )


def _call_ollama(question: str, categories: list[str], today: date, url: str, model: str) -> str:
    import ollama

    client = ollama.Client(host=url)
    response: dict[str, Any] = client.chat(
        model=model,
        messages=[
            {"role": "system", "content": _build_system_prompt(categories, today)},
            {"role": "user", "content": question},
        ],
        format="json",
        options={"temperature": 0},
    )
    return str(response["message"]["content"])


def parse_with_optional_llm(
    question: str,
    *,
    categories: list[str] | None = None,
    today: date | None = None,
    use_llm: bool | None = None,
    ollama_url: str | None = None,
    model: str | None = None,
) -> tuple[StructuredQuery | None, str]:
    """Parse question using optional Ollama LLM with strict schema validation and fallback.

    Returns (StructuredQuery | None, parser_used) where parser_used is 'llm' or 'rule'.
    """
    ref = today or date.today()
    cats = list(categories or DEFAULT_CATEGORIES)
    enabled = _is_llm_enabled() if use_llm is None else use_llm

    if not enabled:
        return rule_parse_question(question, categories=cats, today=ref), "rule"

    url = ollama_url or os.getenv("OLLAMA_URL", OLLAMA_URL)
    mdl = model or os.getenv("OLLAMA_MODEL", OLLAMA_MODEL)

    try:
        raw_content = _call_ollama(question, cats, ref, url, mdl)
        payload = json.loads(raw_content)
        query = StructuredQuery.model_validate(payload)
        allowed = {c.lower() for c in cats} | {"miscellaneous"}
        if query.category is not None and query.category.lower() not in allowed:
            raise ValidationError.from_exception_data("StructuredQuery", [])
        return query, "llm"
    except Exception:
        logger.info("LLM parser unavailable or failed validation; falling back to rule-based parser.")
        return rule_parse_question(question, categories=cats, today=ref), "rule"
