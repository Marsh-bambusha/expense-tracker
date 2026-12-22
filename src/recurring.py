"""Recurring expense definitions and idempotent monthly generation."""
from __future__ import annotations

import calendar
import sqlite3
from typing import Any


def add_recurring_item(
    conn: sqlite3.Connection,
    name: str,
    amount: float,
    category: str,
    day_of_month: int,
) -> int:
    """Create a recurring expense definition."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Name must not be empty.")
    clean_amount = round(float(amount), 2)
    if clean_amount <= 0:
        raise ValueError("Amount must be positive.")
    clean_cat = category.strip()
    if not clean_cat:
        raise ValueError("Category must not be empty.")
    day = int(day_of_month)
    if day < 1 or day > 31:
        raise ValueError("Day of month must be between 1 and 31.")

    cur = conn.execute(
        """
        INSERT INTO recurring_items (name, amount, category, day_of_month)
        VALUES (?, ?, ?, ?)
        """,
        (clean_name, clean_amount, clean_cat, day),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_recurring_items(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all recurring expense items ordered by day_of_month then name."""
    rows = conn.execute(
        "SELECT id, name, amount, category, day_of_month "
        "FROM recurring_items ORDER BY day_of_month ASC, name ASC"
    ).fetchall()
    return [dict(r) for r in rows]


def delete_recurring_item(conn: sqlite3.Connection, item_id: int) -> bool:
    """Delete a recurring expense item by id."""
    cur = conn.execute("DELETE FROM recurring_items WHERE id = ?", (item_id,))
    conn.commit()
    return cur.rowcount > 0


def generate_recurring_for_month(conn: sqlite3.Connection, year_month: str) -> int:
    """Generate transactions for all recurring items for YYYY-MM.

    Never creates the same recurring item twice in the same month, even if run repeatedly.
    Returns the number of newly created transactions.
    """
    parts = year_month.split("-")
    if len(parts) != 2:
        raise ValueError("year_month must be in YYYY-MM format.")
    year, month = int(parts[0]), int(parts[1])
    if month < 1 or month > 12:
        raise ValueError("Month must be between 01 and 12.")
    last_day = calendar.monthrange(year, month)[1]

    items = list_recurring_items(conn)
    created = 0
    for item in items:
        rec_id = int(item["id"])
        existing = conn.execute(
            "SELECT 1 FROM recurring_runs WHERE recurring_id = ? AND year_month = ?",
            (rec_id, year_month),
        ).fetchone()
        if existing:
            continue

        day = min(int(item["day_of_month"]), last_day)
        tx_date = f"{year:04d}-{month:02d}-{day:02d}"
        desc = f"{item['name']} (Recurring)"
        amount = round(float(item["amount"]), 2)
        category = str(item["category"])

        conn.execute(
            """
            INSERT OR IGNORE INTO transactions (date, description, amount, category, note, source)
            VALUES (?, ?, ?, ?, ?, 'recurring')
            """,
            (tx_date, desc, amount, category, f"Generated for {year_month}"),
        )
        conn.execute(
            """
            INSERT INTO recurring_runs (recurring_id, year_month, generated_date)
            VALUES (?, ?, ?)
            """,
            (rec_id, year_month, tx_date),
        )
        created += 1

    conn.commit()
    return created
