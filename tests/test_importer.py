from __future__ import annotations

from pathlib import Path

from src.importer import BANK_FORMATS, import_csv
from src.storage import get_connection, list_transactions


def test_importer_rejects_malformed_row_and_keeps_valid_rows(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    rules = tmp_path / "rules.json"
    rules.write_text('{"UBER": "Transport"}\n', encoding="utf-8")

    csv_file = tmp_path / "bank.csv"
    csv_file.write_text(
        "date,description,amount\n"
        "2026-03-01,UBER RIDE,250.50\n"
        "not-a-date,BAD ROW,100.00\n"
        "2026-03-02,SWIGGY ORDER,-50.00\n"
        "2026-03-03,,120.00\n"
        "2026-03-04,LOCAL BAKERY,80.00\n",
        encoding="utf-8",
    )

    with get_connection(db) as conn:
        report = import_csv(csv_file, conn, rules_path=rules)
        assert report.total_rows == 5
        assert report.imported_count == 2
        assert report.duplicate_count == 0
        assert report.rejected_count == 3
        assert len(report.errors) == 3

        txs = list_transactions(conn)
        assert len(txs) == 2
        by_desc = {t["description"]: t for t in txs}
        assert by_desc["UBER RIDE"]["category"] == "Transport"
        assert by_desc["LOCAL BAKERY"]["category"] == "Uncategorized"


def test_importer_skips_duplicates_on_reimport(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    rules = tmp_path / "rules.json"
    rules.write_text("{}\n", encoding="utf-8")

    csv_file = tmp_path / "bank.csv"
    csv_file.write_text(
        "date,description,amount\n"
        "2026-03-01,COFFEE SHOP,150.00\n"
        "2026-03-02,BOOK STORE,499.00\n",
        encoding="utf-8",
    )

    with get_connection(db) as conn:
        first = import_csv(csv_file, conn, rules_path=rules)
        second = import_csv(csv_file, conn, rules_path=rules)

        assert first.imported_count == 2
        assert first.duplicate_count == 0
        assert second.imported_count == 0
        assert second.duplicate_count == 2
        assert len(list_transactions(conn)) == 2


def test_importer_supports_second_bank_format_with_negative_debits(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    rules = tmp_path / "rules.json"
    rules.write_text('{"METRO": "Transport"}\n', encoding="utf-8")

    csv_file = tmp_path / "bank_b.csv"
    csv_file.write_text(
        "Transaction Date,Merchant,Debit\n"
        "03/15/2026,METRO RECHARGE,-300.00\n"
        "03/16/2026,CORNER SHOP,-120.50\n",
        encoding="utf-8",
    )

    with get_connection(db) as conn:
        report = import_csv(
            csv_file,
            conn,
            column_mapping=BANK_FORMATS["Bank Export (Transaction Date, Merchant, Debit)"],
            rules_path=rules,
            allow_negative_debit=True,
        )
        assert report.imported_count == 2
        assert report.rejected_count == 0
        txs = {t["description"]: t for t in list_transactions(conn)}
        assert txs["METRO RECHARGE"]["date"] == "2026-03-15"
        assert txs["METRO RECHARGE"]["amount"] == 300.0
        assert txs["METRO RECHARGE"]["category"] == "Transport"
