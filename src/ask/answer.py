"""Format deterministic QueryResult answers and Miscellaneous helpers."""
from __future__ import annotations

import sqlite3
from typing import Any

import pandas as pd

from src.ask.query import QueryResult
from src.config import format_currency


def format_answer(result: QueryResult) -> tuple[str, pd.DataFrame]:
    """Return a human-readable answer sentence plus a verification DataFrame."""
    q = result.query
    cat_part = f" on {q.category}" if q.category else ""
    period_part = f" in {q.period_label}" if q.period_label else ""

    df = pd.DataFrame(result.transactions)
    if not df.empty:
        df = df[["id", "date", "description", "amount", "category", "note"]]

    if q.intent == "over_budget":
        if not result.budget_alerts:
            return f"No categories are over budget{period_part}.", df
        names = ", ".join(
            f"{a['category']} ({format_currency(a['spent'])} / {format_currency(a['monthly_limit'])})"
            for a in result.budget_alerts
        )
        return f"Over budget{period_part}: {names}.", df

    if q.intent == "compare":
        comp_total = result.comparison_total or 0.0
        diff = result.difference or 0.0
        comp_label = q.comparison_label or "the previous period"
        direction = "more" if diff > 0 else ("less" if diff < 0 else "the same")
        if diff == 0:
            sentence = (
                f"You spent {format_currency(result.total)}{cat_part}{period_part}, "
                f"the same as {comp_label} ({format_currency(comp_total)})."
            )
        else:
            sentence = (
                f"You spent {format_currency(result.total)}{cat_part}{period_part} "
                f"vs {format_currency(comp_total)} in {comp_label} "
                f"({format_currency(abs(diff))} {direction})."
            )
        return sentence, df

    if q.intent == "largest":
        if not result.transactions:
            return f"No matching transactions found{cat_part}{period_part}.", df
        top = result.transactions[0]
        sentence = (
            f"Your biggest expense{cat_part}{period_part} was "
            f"{format_currency(float(top['amount']))} for {top['description']} on {top['date']}."
        )
        return sentence, df

    if q.intent == "list":
        count = len(result.transactions)
        sentence = (
            f"Found {count} matching transaction(s){cat_part}{period_part} "
            f"totaling {format_currency(result.total)}."
        )
        return sentence, df

    sentence = (
        f"You spent {format_currency(result.total)}{cat_part}{period_part} "
        f"across {len(result.transactions)} transaction(s)."
    )
    return sentence, df


def get_miscellaneous_transactions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all transactions tagged Uncategorized or Misc for quick recategorizing."""
    rows = conn.execute(
        """
        SELECT id, date, description, amount, category, note, source
        FROM transactions
        WHERE category IN ('Uncategorized', 'Misc')
        ORDER BY date DESC, id DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]
