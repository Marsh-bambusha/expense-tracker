"""CSV importer supporting two common bank formats and custom column mapping."""
from __future__ import annotations

import io
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import IO, Any

import pandas as pd

from src.categorize import categorize_description, load_rules, train_classifier
from src.storage import get_training_examples, insert_transaction

BANK_FORMATS: dict[str, dict[str, str]] = {
    "Standard CSV (date, description, amount)": {
        "date": "date",
        "description": "description",
        "amount": "amount",
    },
    "Bank Export (Transaction Date, Merchant, Debit)": {
        "date": "Transaction Date",
        "description": "Merchant",
        "amount": "Debit",
    },
}

DATE_FORMATS = (
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
)


@dataclass
class ImportReport:
    total_rows: int = 0
    imported_count: int = 0
    duplicate_count: int = 0
    rejected_count: int = 0
    errors: list[str] = field(default_factory=list)


def parse_date_string(raw: Any) -> str:
    """Parse a date string into ISO YYYY-MM-DD format or raise ValueError."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        raise ValueError("Missing date.")
    text = str(raw).strip()
    if not text:
        raise ValueError("Empty date.")
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Invalid date format: '{text}'.")


def parse_amount_value(raw: Any, *, allow_negative_debit: bool = False) -> float:
    """Parse a transaction amount to a positive float rounded to 2 decimals."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        raise ValueError("Missing amount.")
    text = str(raw).strip().replace(",", "").replace("₹", "").replace("$", "")
    if not text:
        raise ValueError("Empty amount.")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Invalid amount: '{text}'.") from exc
    if value == 0:
        raise ValueError("Amount must be non-zero.")
    if value < 0:
        if allow_negative_debit:
            value = abs(value)
        else:
            raise ValueError("Amount must be positive.")
    return round(value, 2)


def _read_csv_dataframe(source: str | Path | bytes | IO[bytes] | IO[str]) -> pd.DataFrame:
    if isinstance(source, bytes):
        buf: Any = io.BytesIO(source)
    elif isinstance(source, (str, Path)):
        buf = Path(source)
    else:
        buf = source
    return pd.read_csv(buf, dtype=str, keep_default_na=False)


def inspect_csv_columns(source: str | Path | bytes | IO[bytes] | IO[str]) -> list[str]:
    """Read just the CSV column headers."""
    df = _read_csv_dataframe(source)
    return [str(c).strip() for c in df.columns]


def import_csv(
    source: str | Path | bytes | IO[bytes] | IO[str],
    conn: sqlite3.Connection,
    *,
    column_mapping: dict[str, str] | None = None,
    rules_path: Path | str | None = None,
    allow_negative_debit: bool = False,
) -> ImportReport:
    """Import bank statement CSV rows into SQLite.

    Malformed rows are rejected with a clear error message while valid rows are kept.
    Duplicates (same date, description, and amount) are skipped.
    """
    df = _read_csv_dataframe(source)
    df.columns = [str(c).strip() for c in df.columns]

    mapping = column_mapping or {"date": "date", "description": "description", "amount": "amount"}
    required_keys = ("date", "description", "amount")
    for key in required_keys:
        col_name = mapping.get(key)
        if not col_name or col_name not in df.columns:
            raise ValueError(f"Missing required mapped column '{col_name}' for field '{key}'.")

    rules = load_rules(rules_path)
    classifier = train_classifier(get_training_examples(conn))

    report = ImportReport(total_rows=len(df))
    for idx, row in df.iterrows():
        row_num = int(idx) + 2  # 1-based including header row
        try:
            date_iso = parse_date_string(row[mapping["date"]])
            description = str(row[mapping["description"]]).strip()
            if not description:
                raise ValueError("Empty description.")
            amount = parse_amount_value(row[mapping["amount"]], allow_negative_debit=allow_negative_debit)
        except ValueError as exc:
            report.rejected_count += 1
            report.errors.append(f"Row {row_num}: {exc}")
            continue

        category = categorize_description(
            description,
            rules=rules,
            classifier=classifier,
        )
        tx_id = insert_transaction(
            conn,
            date=date_iso,
            description=description,
            amount=amount,
            category=category,
            source="import",
        )
        if tx_id is None:
            report.duplicate_count += 1
        else:
            report.imported_count += 1

    return report
