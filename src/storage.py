"""SQLite storage layer for the local expense tracker.

Privacy rule: never log transaction contents, descriptions, amounts, or notes.
"""
from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any

from src.config import DEFAULT_DB_PATH

logger = logging.getLogger(__name__)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    description TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    category TEXT NOT NULL DEFAULT 'Uncategorized',
    note TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'import',
    UNIQUE(date, description, amount)
);

CREATE TABLE IF NOT EXISTS training_examples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL,
    category TEXT NOT NULL,
    UNIQUE(description, category)
);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL UNIQUE,
    monthly_limit REAL NOT NULL CHECK (monthly_limit > 0)
);

CREATE TABLE IF NOT EXISTS recurring_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    amount REAL NOT NULL CHECK (amount > 0),
    category TEXT NOT NULL,
    day_of_month INTEGER NOT NULL CHECK (day_of_month >= 1 AND day_of_month <= 31)
);

CREATE TABLE IF NOT EXISTS recurring_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recurring_id INTEGER NOT NULL,
    year_month TEXT NOT NULL,
    generated_date TEXT NOT NULL,
    UNIQUE(recurring_id, year_month),
    FOREIGN KEY (recurring_id) REFERENCES recurring_items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS income (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    source TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    note TEXT NOT NULL DEFAULT ''
);
"""


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection and ensure schema exists."""
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    return conn


def init_db(db_path: Path | str | None = None) -> Path:
    """Initialize database schema at the given path."""
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    with get_connection(path):
        pass
    return path


def insert_transaction(
    conn: sqlite3.Connection,
    date: str,
    description: str,
    amount: float,
    category: str = "Uncategorized",
    note: str = "",
    source: str = "import",
) -> int | None:
    """Insert a transaction, returning row id or None if it is a duplicate."""
    clean_desc = description.strip()
    clean_amount = round(float(amount), 2)
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO transactions (date, description, amount, category, note, source)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (date, clean_desc, clean_amount, category.strip() or "Uncategorized", note.strip(), source),
    )
    conn.commit()
    if cur.rowcount == 0:
        return None
    return int(cur.lastrowid)


def list_transactions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all transactions ordered by date descending, id descending."""
    rows = conn.execute(
        "SELECT id, date, description, amount, category, note, source "
        "FROM transactions ORDER BY date DESC, id DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def get_transaction(conn: sqlite3.Connection, tx_id: int) -> dict[str, Any] | None:
    """Fetch a single transaction by id."""
    row = conn.execute(
        "SELECT id, date, description, amount, category, note, source "
        "FROM transactions WHERE id = ?",
        (tx_id,),
    ).fetchone()
    return dict(row) if row else None


def update_transaction(
    conn: sqlite3.Connection,
    tx_id: int,
    *,
    date: str | None = None,
    description: str | None = None,
    amount: float | None = None,
    category: str | None = None,
    note: str | None = None,
) -> bool:
    """Update fields on an existing transaction. Returns True if a row was updated."""
    fields: list[str] = []
    values: list[Any] = []
    if date is not None:
        fields.append("date = ?")
        values.append(date)
    if description is not None:
        fields.append("description = ?")
        values.append(description.strip())
    if amount is not None:
        fields.append("amount = ?")
        values.append(round(float(amount), 2))
    if category is not None:
        fields.append("category = ?")
        values.append(category.strip() or "Uncategorized")
    if note is not None:
        fields.append("note = ?")
        values.append(note.strip())
    if not fields:
        return False
    values.append(tx_id)
    cur = conn.execute(f"UPDATE transactions SET {', '.join(fields)} WHERE id = ?", values)
    conn.commit()
    return cur.rowcount > 0


def delete_transaction(conn: sqlite3.Connection, tx_id: int) -> bool:
    """Delete a transaction by id. Returns True if deleted."""
    cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
    conn.commit()
    return cur.rowcount > 0


def add_training_example(conn: sqlite3.Connection, description: str, category: str) -> None:
    """Store a user-corrected description/category training example."""
    clean_desc = description.strip()
    clean_cat = category.strip()
    if not clean_desc or not clean_cat or clean_cat == "Uncategorized":
        return
    conn.execute(
        "INSERT OR IGNORE INTO training_examples (description, category) VALUES (?, ?)",
        (clean_desc, clean_cat),
    )
    conn.commit()


def get_training_examples(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """Return all (description, category) training examples."""
    rows = conn.execute("SELECT description, category FROM training_examples").fetchall()
    return [(str(r["description"]), str(r["category"])) for r in rows]


def get_known_categories(conn: sqlite3.Connection, defaults: list[str] | None = None) -> list[str]:
    """Return sorted unique categories from defaults and stored data."""
    cats = set(defaults or [])
    for row in conn.execute("SELECT DISTINCT category FROM transactions").fetchall():
        cats.add(str(row["category"]))
    for row in conn.execute("SELECT DISTINCT category FROM budgets").fetchall():
        cats.add(str(row["category"]))
    return sorted(cats)
