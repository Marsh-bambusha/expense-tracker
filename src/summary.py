"""Monthly category summaries, month-over-month comparison, and CSV export."""
from __future__ import annotations

import sqlite3
from datetime import date

import pandas as pd


def _previous_year_month(year_month: str) -> str:
    year, month = map(int, year_month.split("-"))
    if month == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{month - 1:02d}"


def current_year_month() -> str:
    """Return the current month as YYYY-MM."""
    return date.today().strftime("%Y-%m")


def available_months(conn: sqlite3.Connection) -> list[str]:
    """Return sorted list of YYYY-MM strings present in transactions or income."""
    rows = conn.execute(
        """
        SELECT DISTINCT substr(date, 1, 7) AS ym FROM transactions
        UNION
        SELECT DISTINCT substr(date, 1, 7) AS ym FROM income
        ORDER BY ym DESC
        """
    ).fetchall()
    return [str(r["ym"]) for r in rows if r["ym"]]


def monthly_category_totals(conn: sqlite3.Connection, year_month: str) -> pd.DataFrame:
    """Return DataFrame with columns ['category', 'total'] for a given YYYY-MM."""
    rows = conn.execute(
        """
        SELECT category, ROUND(SUM(amount), 2) AS total
        FROM transactions
        WHERE substr(date, 1, 7) = ?
        GROUP BY category
        ORDER BY total DESC, category ASC
        """,
        (year_month,),
    ).fetchall()
    if not rows:
        return pd.DataFrame(columns=["category", "total"])
    return pd.DataFrame([{"category": str(r["category"]), "total": round(float(r["total"]), 2)} for r in rows])


def export_summary_csv(df: pd.DataFrame) -> str:
    """Serialize a summary DataFrame to CSV text."""
    return df.to_csv(index=False)


def month_over_month_comparison(conn: sqlite3.Connection, year_month: str) -> pd.DataFrame:
    """Compare spending per category for year_month vs the previous month.

    Columns: category, this_month, last_month, difference
    """
    prev_ym = _previous_year_month(year_month)
    cur_df = monthly_category_totals(conn, year_month).rename(columns={"total": "this_month"})
    prev_df = monthly_category_totals(conn, prev_ym).rename(columns={"total": "last_month"})

    if cur_df.empty and prev_df.empty:
        return pd.DataFrame(columns=["category", "this_month", "last_month", "difference"])

    merged = pd.merge(cur_df, prev_df, on="category", how="outer").fillna(0.0)
    merged["this_month"] = merged["this_month"].round(2)
    merged["last_month"] = merged["last_month"].round(2)
    merged["difference"] = (merged["this_month"] - merged["last_month"]).round(2)
    return merged.sort_values(["this_month", "category"], ascending=[False, True]).reset_index(drop=True)
