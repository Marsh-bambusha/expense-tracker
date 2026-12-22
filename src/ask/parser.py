"""Rule-based natural-language question parser (default for Part C).

Privacy rule: never log question text.
"""
from __future__ import annotations

import calendar
import re
from datetime import date

from src.ask.schema import StructuredQuery
from src.config import DEFAULT_CATEGORIES

MONTH_NAMES: dict[str, int] = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

EXAMPLE_QUESTIONS = [
    "How much did I spend on food this month?",
    "How much went to miscellaneous in March?",
    "What was my total spending last month?",
    "What is my biggest expense this month?",
    "Compare my food spending with last month",
    "Which categories are over budget this month?",
]


def didnt_understand_message() -> str:
    examples = "\n".join(f"- {q}" for q in EXAMPLE_QUESTIONS)
    return (
        "I didn't understand that question. Try asking something like:\n"
        f"{examples}"
    )


def _month_bounds(year: int, month: int) -> tuple[str, str]:
    last_day = calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}"


def _prev_month(year: int, month: int) -> tuple[int, int]:
    if month == 1:
        return year - 1, 12
    return year, month - 1


def _extract_date_range(text_lower: str, today: date) -> tuple[str | None, str | None, str | None, int | None, int | None]:
    """Return (start_date, end_date, period_label, year, month)."""
    if "last month" in text_lower and "compare" not in text_lower and "vs " not in text_lower and "versus " not in text_lower:
        y, m = _prev_month(today.year, today.month)
        s, e = _month_bounds(y, m)
        return s, e, f"{calendar.month_name[m]} {y}", y, m

    if "this month" in text_lower:
        y, m = today.year, today.month
        s, e = _month_bounds(y, m)
        return s, e, f"{calendar.month_name[m]} {y}", y, m

    month_pattern = r"\bin\s+(" + "|".join(sorted(MONTH_NAMES.keys(), key=len, reverse=True)) + r")(?:\s+(\d{4}))?\b"
    match = re.search(month_pattern, text_lower)
    if match:
        m_name = match.group(1)
        year = int(match.group(2)) if match.group(2) else today.year
        month = MONTH_NAMES[m_name]
        s, e = _month_bounds(year, month)
        return s, e, f"{calendar.month_name[month]} {year}", year, month

    return None, None, None, None, None


def _extract_category(text_lower: str, categories: list[str] | None = None) -> str | None:
    if re.search(r"\b(miscellaneous|misc|uncategorized)\b", text_lower):
        return "Miscellaneous"

    known = list(categories or DEFAULT_CATEGORIES)
    # Sort longest first so multi-word categories match first
    for cat in sorted(known, key=len, reverse=True):
        if cat.lower() in {"misc", "uncategorized"}:
            continue
        if re.search(rf"\b{re.escape(cat.lower())}\b", text_lower):
            return cat

    return None


def parse_question(
    question: str,
    *,
    categories: list[str] | None = None,
    today: date | None = None,
) -> StructuredQuery | None:
    """Parse a natural-language question into a validated StructuredQuery, or None."""
    if not question or not question.strip():
        return None

    ref = today or date.today()
    text_lower = question.strip().lower()

    # Check if the question matches any supported spending pattern
    is_over_budget = bool(re.search(r"\b(over budget|exceed(?:ed)? budget|above budget)\b", text_lower))
    is_compare = bool(re.search(r"\b(compare|vs\.?|versus|difference)\b", text_lower))
    is_largest = bool(re.search(r"\b(biggest|largest|highest|top|max(?:imum)?)\b", text_lower))
    is_list = bool(re.search(r"\b(list|show|transactions|entries)\b", text_lower))
    is_total = bool(
        re.search(
            r"\b(how much|total|spend|spent|went to|sum|expenses?)\b",
            text_lower,
        )
    )

    if not any([is_over_budget, is_compare, is_largest, is_list, is_total]):
        return None

    category = _extract_category(text_lower, categories=categories)
    start_date, end_date, period_label, year, month = _extract_date_range(text_lower, ref)

    # Determine intent and default date ranges where sensible
    if is_over_budget:
        if not start_date:
            year, month = ref.year, ref.month
            start_date, end_date = _month_bounds(year, month)
            period_label = f"{calendar.month_name[month]} {year}"
        return StructuredQuery(
            intent="over_budget",
            category=category,
            start_date=start_date,
            end_date=end_date,
            period_label=period_label,
        )

    if is_compare:
        if not start_date:
            year, month = ref.year, ref.month
            start_date, end_date = _month_bounds(year, month)
            period_label = f"{calendar.month_name[month]} {year}"
        assert year is not None and month is not None
        py, pm = _prev_month(year, month)
        comp_start, comp_end = _month_bounds(py, pm)
        comp_label = f"{calendar.month_name[pm]} {py}"
        return StructuredQuery(
            intent="compare",
            category=category,
            start_date=start_date,
            end_date=end_date,
            comparison_start_date=comp_start,
            comparison_end_date=comp_end,
            period_label=period_label,
            comparison_label=comp_label,
        )

    if is_largest:
        return StructuredQuery(
            intent="largest",
            category=category,
            start_date=start_date,
            end_date=end_date,
            period_label=period_label,
        )

    if is_list and not is_total:
        return StructuredQuery(
            intent="list",
            category=category,
            start_date=start_date,
            end_date=end_date,
            period_label=period_label,
        )

    # Must be a total query — require at least a category, a date range, or an explicit spending keyword like "total"
    if not (category or start_date or "total" in text_lower or "spent" in text_lower or "spend" in text_lower):
        return None

    return StructuredQuery(
        intent="total",
        category=category,
        start_date=start_date,
        end_date=end_date,
        period_label=period_label,
    )
