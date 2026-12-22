from __future__ import annotations

from pathlib import Path

from src.categorize import categorize_description, load_rules, save_correction
from src.storage import get_connection, get_transaction, insert_transaction


def test_rule_matches_known_merchant_and_unknown_stays_uncategorized(tmp_path: Path) -> None:
    rules = tmp_path / "rules.json"
    rules.write_text('{"UBER": "Transport", "SWIGGY": "Food"}\n', encoding="utf-8")

    loaded = load_rules(rules)
    assert categorize_description("Uber Airport Trip", rules=loaded) == "Transport"
    assert categorize_description("SWIGGY DINNER", rules=loaded) == "Food"
    assert categorize_description("Mysterious Local Shop", rules=loaded) == "Uncategorized"


def test_saving_correction_updates_tx_and_creates_rule(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    rules = tmp_path / "rules.json"
    rules.write_text("{}\n", encoding="utf-8")

    with get_connection(db) as conn:
        tx_id = insert_transaction(conn, "2026-03-10", "BLUE TOKAI COFFEE", 320.0, "Uncategorized")
        assert tx_id is not None

        save_correction(
            conn,
            tx_id,
            "BLUE TOKAI COFFEE",
            "Food",
            rule_keyword="BLUE TOKAI",
            create_rule=True,
            rules_path=rules,
        )

        updated = get_transaction(conn, tx_id)
        assert updated is not None
        assert updated["category"] == "Food"

        new_rules = load_rules(rules)
        assert new_rules["BLUE TOKAI"] == "Food"
        assert categorize_description("Blue Tokai Espresso", rules=new_rules) == "Food"
