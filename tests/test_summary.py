from __future__ import annotations

from pathlib import Path

from src.storage import get_connection, insert_transaction
from src.summary import export_summary_csv, monthly_category_totals


def test_monthly_summary_totals_match_hand_calculated_sample(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    with get_connection(db) as conn:
        insert_transaction(conn, "2026-03-01", "SWIGGY", 250.50, "Food")
        insert_transaction(conn, "2026-03-05", "ZOMATO", 149.50, "Food")
        insert_transaction(conn, "2026-03-08", "UBER", 300.00, "Transport")
        insert_transaction(conn, "2026-02-20", "SWIGGY OLD", 999.00, "Food")

        df = monthly_category_totals(conn, "2026-03")
        totals = dict(zip(df["category"], df["total"]))
        assert totals == {"Food": 400.0, "Transport": 300.0}

        csv_text = export_summary_csv(df)
        assert "category,total" in csv_text
        assert "Food,400.0" in csv_text
