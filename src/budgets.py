"""Monthly budgets per category with 80% and 100% warning thresholds."""
from __future__ import annotations

import sqlite3
from typing import Any


def set_budget(conn: sqlite3.Connection, category: str, monthly_limit: float) -> None:
    """Create or update a monthly budget limit for a category."""
    clean_cat = category.strip()
    if not clean_cat:
        raise ValueError("Category must not be empty.")
    limit = round(float(monthly_limit), 2)
    if limit <= 0:
        raise ValueError("Budget limit must be positive.")
    conn.execute(
        """
        INSERT INTO budgets (category, monthly_limit)
        VALUES (?, ?)
        ON CONFLICT(category) DO UPDATE SET monthly_limit = excluded.monthly_limit
        """,
        (clean_cat, limit),
    )
    conn.commit()


def delete_budget(conn: sqlite3.Connection, category: str) -> bool:
    """Remove a budget by category name."""
    cur = conn.execute("DELETE FROM budgets WHERE category = ?", (category.strip(),))
    conn.commit()
    return cur.rowcount > 0


def list_budgets(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all configured budgets ordered by category."""
    rows = conn.execute(
        "SELECT id, category, monthly_limit FROM budgets ORDER BY category ASC"
    ).fetchall()
    return [dict(r) for r in rows]


def budget_status(spent: float, monthly_limit: float) -> str:
    """Return status label based on utilization ratio.

    - 'exceeded' at >= 100%
    - 'warning'  at >= 80% and < 100%
    - 'ok'       below 80%
    """
    if monthly_limit <= 0:
        raise ValueError("Budget limit must be positive.")
    ratio = spent / monthly_limit
    if ratio >= 1.0:
        return "exceeded"
    if ratio >= 0.8:
        return "warning"
    return "ok"


def get_budget_report(conn: sqlite3.Connection, year_month: str) -> list[dict[str, Any]]:
    """Return budget status per configured category for the given YYYY-MM."""
    budgets = list_budgets(conn)
    if not budgets:
        return []

    spent_rows = conn.execute(
        """
        SELECT category, ROUND(SUM(amount), 2) AS spent
        FROM transactions
        WHERE substr(date, 1, 7) = ?
        GROUP BY category
        """,
        (year_month,),
    ).fetchall()
    spent_map = {str(r["category"]): round(float(r["spent"]), 2) for r in spent_rows}

    report: list[dict[str, Any]] = []
    for b in budgets:
        cat = str(b["category"])
        limit = round(float(b["monthly_limit"]), 2)
        spent = spent_map.get(cat, 0.0)
        remaining = round(limit - spent, 2)
        pct = round((spent / limit) * 100.0, 1)
        report.append(
            {
                "category": cat,
                "monthly_limit": limit,
                "spent": spent,
                "remaining": remaining,
                "percent_used": pct,
                "status": budget_status(spent, limit),
            }
        )
    return report
