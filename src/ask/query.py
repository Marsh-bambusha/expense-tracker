"""Deterministic SQL/pandas query execution for validated StructuredQuery objects."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from src.ask.schema import StructuredQuery
from src.budgets import get_budget_report


@dataclass
class QueryResult:
    query: StructuredQuery
    total: float = 0.0
    comparison_total: float | None = None
    difference: float | None = None
    transactions: list[dict[str, Any]] = field(default_factory=list)
    budget_alerts: list[dict[str, Any]] = field(default_factory=list)


def _fetch_transactions(
    conn: sqlite3.Connection,
    *,
    category: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if category:
        if category.lower() in {"miscellaneous", "misc", "uncategorized"}:
            clauses.append("category IN ('Uncategorized', 'Misc')")
        else:
            clauses.append("LOWER(category) = LOWER(?)")
            params.append(category)

    if start_date:
        clauses.append("date >= ?")
        params.append(start_date)

    if end_date:
        clauses.append("date <= ?")
        params.append(end_date)

    sql = "SELECT id, date, description, amount, category, note, source FROM transactions"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY date DESC, id DESC"

    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def execute_query(conn: sqlite3.Connection, query: StructuredQuery) -> QueryResult:
    """Execute a validated StructuredQuery using SQLite arithmetic only."""
    if query.intent == "over_budget":
        ym = query.start_date[:7] if query.start_date else ""
        report = get_budget_report(conn, ym) if ym else []
        alerts = [r for r in report if r["status"] == "exceeded"]
        txs = _fetch_transactions(conn, start_date=query.start_date, end_date=query.end_date)
        over_cats = {a["category"] for a in alerts}
        txs = [t for t in txs if t["category"] in over_cats]
        total = round(sum(float(a["spent"]) for a in alerts), 2)
        return QueryResult(query=query, total=total, transactions=txs, budget_alerts=alerts)

    txs = _fetch_transactions(
        conn,
        category=query.category,
        start_date=query.start_date,
        end_date=query.end_date,
    )

    if query.intent == "largest":
        if not txs:
            return QueryResult(query=query, total=0.0, transactions=[])
        top_tx = max(txs, key=lambda t: float(t["amount"]))
        return QueryResult(query=query, total=round(float(top_tx["amount"]), 2), transactions=[top_tx])

    total = round(sum(float(t["amount"]) for t in txs), 2)

    if query.intent == "compare":
        comp_txs = _fetch_transactions(
            conn,
            category=query.category,
            start_date=query.comparison_start_date,
            end_date=query.comparison_end_date,
        )
        comp_total = round(sum(float(t["amount"]) for t in comp_txs), 2)
        diff = round(total - comp_total, 2)
        return QueryResult(
            query=query,
            total=total,
            comparison_total=comp_total,
            difference=diff,
            transactions=txs,
        )

    return QueryResult(query=query, total=total, transactions=txs)
