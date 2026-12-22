"""Income tracking and monthly net calculation (income minus expenses)."""
from __future__ import annotations

import sqlite3
from typing import Any

from src.importer import parse_amount_value, parse_date_string


def add_income(
    conn: sqlite3.Connection,
    date: str,
    source: str,
    amount: float | str,
    note: str = "",
) -> int:
    """Validate and insert an income entry."""
    iso_date = parse_date_string(date)
    clean_source = source.strip()
    if not clean_source:
        raise ValueError("Income source must not be empty.")
    clean_amount = parse_amount_value(amount, allow_negative_debit=False)

    cur = conn.execute(
        "INSERT INTO income (date, source, amount, note) VALUES (?, ?, ?, ?)",
        (iso_date, clean_source, clean_amount, note.strip()),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_income(conn: sqlite3.Connection, year_month: str | None = None) -> list[dict[str, Any]]:
    """Return income entries, optionally filtered to a YYYY-MM month."""
    if year_month:
        rows = conn.execute(
            "SELECT id, date, source, amount, note FROM income "
            "WHERE substr(date, 1, 7) = ? ORDER BY date DESC, id DESC",
            (year_month,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, date, source, amount, note FROM income ORDER BY date DESC, id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def delete_income(conn: sqlite3.Connection, income_id: int) -> bool:
    """Delete an income entry by id."""
    cur = conn.execute("DELETE FROM income WHERE id = ?", (income_id,))
    conn.commit()
    return cur.rowcount > 0


def monthly_cashflow(conn: sqlite3.Connection, year_month: str) -> dict[str, float]:
    """Return total income, total expenses, and net (income - expenses) for YYYY-MM."""
    inc_row = conn.execute(
        "SELECT COALESCE(ROUND(SUM(amount), 2), 0.0) AS total FROM income WHERE substr(date, 1, 7) = ?",
        (year_month,),
    ).fetchone()
    exp_row = conn.execute(
        "SELECT COALESCE(ROUND(SUM(amount), 2), 0.0) AS total FROM transactions WHERE substr(date, 1, 7) = ?",
        (year_month,),
    ).fetchone()
    income_total = round(float(inc_row["total"]), 2)
    expense_total = round(float(exp_row["total"]), 2)
    return {
        "income": income_total,
        "expenses": expense_total,
        "net": round(income_total - expense_total, 2),
    }
