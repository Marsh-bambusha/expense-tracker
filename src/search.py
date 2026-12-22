"""Transaction search and filtering helpers."""
from __future__ import annotations

import sqlite3
from typing import Any


def search_transactions(
    conn: sqlite3.Connection,
    *,
    text: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    category: str | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
) -> list[dict[str, Any]]:
    """Filter transactions by text, date range, category, and amount range."""
    clauses: list[str] = []
    params: list[Any] = []

    if text and text.strip():
        pattern = f"%{text.strip()}%"
        clauses.append("(LOWER(description) LIKE LOWER(?) OR LOWER(note) LIKE LOWER(?))")
        params.extend([pattern, pattern])

    if start_date:
        clauses.append("date >= ?")
        params.append(start_date)

    if end_date:
        clauses.append("date <= ?")
        params.append(end_date)

    if category and category.strip() and category.strip() != "All":
        clauses.append("category = ?")
        params.append(category.strip())

    if min_amount is not None:
        clauses.append("amount >= ?")
        params.append(round(float(min_amount), 2))

    if max_amount is not None:
        clauses.append("amount <= ?")
        params.append(round(float(max_amount), 2))

    sql = "SELECT id, date, description, amount, category, note, source FROM transactions"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY date DESC, id DESC"

    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]
