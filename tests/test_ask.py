from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import patch

from src.ask.answer import format_answer, get_miscellaneous_transactions
from src.ask.llm_parser import parse_with_optional_llm
from src.ask.parser import didnt_understand_message, parse_question
from src.ask.query import execute_query
from src.storage import get_connection, insert_transaction

REF_DATE = date(2026, 3, 20)


def test_supported_question_patterns_parse_correctly() -> None:
    q1 = parse_question("How much did I spend on food this month?", today=REF_DATE)
    assert q1 is not None
    assert q1.intent == "total"
    assert q1.category == "Food"
    assert q1.start_date == "2026-03-01"
    assert q1.end_date == "2026-03-31"

    q2 = parse_question("How much went to miscellaneous in March?", today=REF_DATE)
    assert q2 is not None
    assert q2.intent == "total"
    assert q2.category == "Miscellaneous"
    assert q2.start_date == "2026-03-01"
    assert q2.end_date == "2026-03-31"

    q3 = parse_question("What was my total spending last month?", today=REF_DATE)
    assert q3 is not None
    assert q3.intent == "total"
    assert q3.category is None
    assert q3.start_date == "2026-02-01"
    assert q3.end_date == "2026-02-28"

    q4 = parse_question("What is my biggest expense this month?", today=REF_DATE)
    assert q4 is not None
    assert q4.intent == "largest"
    assert q4.start_date == "2026-03-01"

    q5 = parse_question("Compare food with last month", today=REF_DATE)
    assert q5 is not None
    assert q5.intent == "compare"
    assert q5.category == "Food"
    assert q5.start_date == "2026-03-01"
    assert q5.comparison_start_date == "2026-02-01"
    assert q5.comparison_end_date == "2026-02-28"

    q6 = parse_question("Which categories are over budget this month?", today=REF_DATE)
    assert q6 is not None
    assert q6.intent == "over_budget"
    assert q6.start_date == "2026-03-01"


def test_unsupported_question_returns_none_and_help_message() -> None:
    assert parse_question("What is the weather tomorrow?", today=REF_DATE) is None
    assert parse_question("Tell me a joke", today=REF_DATE) is None
    msg = didnt_understand_message()
    assert "didn't understand" in msg.lower()


def test_totals_for_food_miscellaneous_and_date_range(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    with get_connection(db) as conn:
        insert_transaction(conn, "2026-03-02", "SWIGGY", 300.0, "Food")
        insert_transaction(conn, "2026-03-12", "ZOMATO", 200.0, "Food")
        insert_transaction(conn, "2026-03-05", "RANDOM KIOSK", 150.0, "Uncategorized")
        insert_transaction(conn, "2026-03-18", "MISC ITEM", 50.0, "Misc")
        insert_transaction(conn, "2026-02-14", "OLD FOOD", 400.0, "Food")

        q_food = parse_question("How much did I spend on food this month?", today=REF_DATE)
        assert q_food is not None
        res_food = execute_query(conn, q_food)
        assert res_food.total == 500.0
        sentence, df = format_answer(res_food)
        assert "₹500.00" in sentence
        assert len(df) == 2

        q_misc = parse_question("How much went to miscellaneous in March?", today=REF_DATE)
        assert q_misc is not None
        res_misc = execute_query(conn, q_misc)
        assert res_misc.total == 200.0
        assert len(res_misc.transactions) == 2

        q_feb = parse_question("What was my total spending last month?", today=REF_DATE)
        assert q_feb is not None
        res_feb = execute_query(conn, q_feb)
        assert res_feb.total == 400.0

        misc_list = get_miscellaneous_transactions(conn)
        assert len(misc_list) == 2


def test_llm_invalid_schema_falls_back_to_rule_based_parser() -> None:
    with patch("src.ask.llm_parser._call_ollama", return_value='{"intent": "guess_number", "bad_field": 123}'):
        query, parser_used = parse_with_optional_llm(
            "How much did I spend on food this month?",
            today=REF_DATE,
            use_llm=True,
        )
        assert parser_used == "rule"
        assert query is not None
        assert query.intent == "total"
        assert query.category == "Food"
        assert query.start_date == "2026-03-01"
