from __future__ import annotations

from pathlib import Path

import pytest

from src.budgets import budget_status, get_budget_report, set_budget
from src.importer import parse_amount_value, parse_date_string
from src.income import add_income, monthly_cashflow
from src.recurring import add_recurring_item, generate_recurring_for_month
from src.search import search_transactions
from src.storage import get_connection, insert_transaction, list_transactions
from src.summary import month_over_month_comparison


def test_invalid_amounts_and_dates_are_rejected() -> None:
    with pytest.raises(ValueError):
        parse_amount_value(0)
    with pytest.raises(ValueError):
        parse_amount_value(-15.5)
    with pytest.raises(ValueError):
        parse_amount_value("abc")
    with pytest.raises(ValueError):
        parse_date_string("2026-13-45")
    with pytest.raises(ValueError):
        parse_date_string("not-a-date")
    assert parse_amount_value("1,250.50") == 1250.5
    assert parse_date_string("2026-03-14") == "2026-03-14"


def test_budget_warnings_trigger_at_80_and_100_percent(tmp_path: Path) -> None:
    assert budget_status(79.99, 100.0) == "ok"
    assert budget_status(80.0, 100.0) == "warning"
    assert budget_status(99.99, 100.0) == "warning"
    assert budget_status(100.0, 100.0) == "exceeded"
    assert budget_status(125.0, 100.0) == "exceeded"

    db = tmp_path / "test.db"
    with get_connection(db) as conn:
        set_budget(conn, "Food", 1000.0)
        set_budget(conn, "Transport", 500.0)
        set_budget(conn, "Entertainment", 500.0)
        insert_transaction(conn, "2026-03-01", "A", 750.0, "Food")
        insert_transaction(conn, "2026-03-02", "B", 400.0, "Transport")
        insert_transaction(conn, "2026-03-03", "C", 550.0, "Entertainment")

        report = {r["category"]: r for r in get_budget_report(conn, "2026-03")}
        assert report["Food"]["status"] == "ok"
        assert report["Food"]["remaining"] == 250.0
        assert report["Transport"]["status"] == "warning"
        assert report["Transport"]["remaining"] == 100.0
        assert report["Entertainment"]["status"] == "exceeded"
        assert report["Entertainment"]["remaining"] == -50.0


def test_recurring_items_created_once_per_month_even_if_run_twice(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    with get_connection(db) as conn:
        add_recurring_item(conn, "Rent", 15000.0, "Rent", 31)
        add_recurring_item(conn, "Internet", 999.0, "Utilities", 5)

        first_run = generate_recurring_for_month(conn, "2026-02")
        second_run = generate_recurring_for_month(conn, "2026-02")

        assert first_run == 2
        assert second_run == 0
        txs = list_transactions(conn)
        assert len(txs) == 2
        # Feb 2026 has 28 days, so day 31 clamps to 2026-02-28
        by_cat = {t["category"]: t for t in txs}
        assert by_cat["Rent"]["date"] == "2026-02-28"
        assert by_cat["Utilities"]["date"] == "2026-02-05"


def test_search_returns_only_matching_rows_for_each_filter(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    with get_connection(db) as conn:
        insert_transaction(conn, "2026-03-01", "Swiggy Lunch", 250.0, "Food")
        insert_transaction(conn, "2026-03-10", "Uber Airport", 600.0, "Transport")
        insert_transaction(conn, "2026-04-05", "BigBasket Weekly", 1200.0, "Groceries")

        assert len(search_transactions(conn, text="swiggy")) == 1
        assert len(search_transactions(conn, start_date="2026-03-05", end_date="2026-03-31")) == 1
        assert len(search_transactions(conn, category="Groceries")) == 1
        assert len(search_transactions(conn, min_amount=500.0, max_amount=700.0)) == 1
        assert len(search_transactions(conn, text="nonexistent")) == 0


def test_month_over_month_differences_match_hand_calculated_sample(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    with get_connection(db) as conn:
        insert_transaction(conn, "2026-02-10", "Food Feb", 300.0, "Food")
        insert_transaction(conn, "2026-02-12", "Bus Feb", 200.0, "Transport")
        insert_transaction(conn, "2026-03-10", "Food Mar", 450.0, "Food")
        insert_transaction(conn, "2026-03-11", "Bus Mar", 150.0, "Transport")
        insert_transaction(conn, "2026-03-15", "Movie Mar", 250.0, "Entertainment")

        df = month_over_month_comparison(conn, "2026-03")
        rows = {r["category"]: r for r in df.to_dict(orient="records")}
        assert rows["Food"]["this_month"] == 450.0
        assert rows["Food"]["last_month"] == 300.0
        assert rows["Food"]["difference"] == 150.0
        assert rows["Transport"]["difference"] == -50.0
        assert rows["Entertainment"]["last_month"] == 0.0
        assert rows["Entertainment"]["difference"] == 250.0


def test_income_minus_expenses_cashflow(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    with get_connection(db) as conn:
        add_income(conn, "2026-03-01", "Salary", 50000.0)
        insert_transaction(conn, "2026-03-02", "Rent", 15000.0, "Rent")
        insert_transaction(conn, "2026-03-05", "Food", 2500.0, "Food")
        cf = monthly_cashflow(conn, "2026-03")
        assert cf == {"income": 50000.0, "expenses": 17500.0, "net": 32500.0}
