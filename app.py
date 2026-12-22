"""Local Expense Tracker — Streamlit web interface.

Run with:
    source .venv/bin/activate && streamlit run app.py
"""
from __future__ import annotations

import logging
from datetime import date

import pandas as pd
import streamlit as st

from scripts.make_sample import generate_sample_csv
from src.ask.answer import format_answer, get_miscellaneous_transactions
from src.ask.llm_parser import parse_with_optional_llm
from src.ask.parser import EXAMPLE_QUESTIONS, didnt_understand_message
from src.ask.query import execute_query
from src.budgets import delete_budget, get_budget_report, set_budget
from src.categorize import load_rules, save_correction
from src.config import (
    ASK_USE_LLM,
    CURRENCY_SYMBOL,
    DEFAULT_CATEGORIES,
    DEFAULT_DB_PATH,
    DEFAULT_RULES_PATH,
    OLLAMA_MODEL,
    OLLAMA_URL,
    format_currency,
)
from src.importer import (
    BANK_FORMATS,
    import_csv,
    inspect_csv_columns,
    parse_amount_value,
    parse_date_string,
)
from src.income import add_income, delete_income, list_income, monthly_cashflow
from src.recurring import (
    add_recurring_item,
    delete_recurring_item,
    generate_recurring_for_month,
    list_recurring_items,
)
from src.search import search_transactions
from src.storage import (
    delete_transaction,
    get_connection,
    get_known_categories,
    insert_transaction,
    list_transactions,
    update_transaction,
)
from src.summary import (
    available_months,
    current_year_month,
    export_summary_csv,
    month_over_month_comparison,
    monthly_category_totals,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

st.set_page_config(page_title="Expense Tracker", page_icon="💰", layout="wide")

NAV_PAGES = ["Import", "Review", "Add and Edit", "Search", "Budgets", "Summary", "Income", "Ask"]

CUSTOM_CSS = """
<style>
/* Tighter page & container spacing */
.block-container {
    padding-top: 3.25rem !important;
    padding-bottom: 1.6rem !important;
    padding-left: 1.5rem !important;
    padding-right: 1.5rem !important;
    max-width: 1320px;
}
[data-testid="stVerticalBlock"] {
    gap: 0.65rem;
}
[data-testid="stSidebar"] .block-container {
    padding-top: 1rem !important;
    padding-left: 0.9rem !important;
    padding-right: 0.9rem !important;
}
header[data-testid="stHeader"] {
    height: 2.6rem;
}
hr {
    margin: 0.7rem 0 !important;
    border-color: rgba(148, 163, 184, 0.22) !important;
}

/* Compact hero banner */
.hero-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    padding: 0.85rem 1.15rem;
    border-radius: 12px;
    background: linear-gradient(125deg, rgba(16, 185, 129, 0.14), rgba(59, 130, 246, 0.10));
    border: 1px solid rgba(148, 163, 184, 0.25);
    margin-bottom: 0.25rem;
}
.hero-title {
    font-size: 1.35rem;
    font-weight: 700;
    line-height: 1.2;
    margin: 0;
}
.hero-sub {
    font-size: 0.84rem;
    opacity: 0.78;
    margin: 0.15rem 0 0 0;
}
.pill-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
}
.pill {
    font-size: 0.75rem;
    font-weight: 600;
    padding: 0.22rem 0.6rem;
    border-radius: 999px;
    background: rgba(148, 163, 184, 0.16);
    border: 1px solid rgba(148, 163, 184, 0.28);
    white-space: nowrap;
}

/* Compact KPI metric cards */
div[data-testid="stMetric"] {
    background: rgba(148, 163, 184, 0.08);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 10px;
    padding: 0.65rem 0.85rem;
}
div[data-testid="stMetric"] label {
    font-size: 0.76rem !important;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    opacity: 0.75;
}
div[data-testid="stMetric"] [data-testid="stMetricValue"] {
    font-size: 1.35rem !important;
    font-weight: 700;
}

/* Section cards */
.panel-label {
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    opacity: 0.72;
    margin-bottom: 0.15rem;
}

/* Budget status badges */
.badge-ok {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 700;
    padding: 0.12rem 0.5rem;
    border-radius: 999px;
    background: rgba(16, 185, 129, 0.18);
    color: #059669;
    border: 1px solid rgba(16, 185, 129, 0.35);
}
.badge-warn {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 700;
    padding: 0.12rem 0.5rem;
    border-radius: 999px;
    background: rgba(245, 158, 11, 0.18);
    color: #d97706;
    border: 1px solid rgba(245, 158, 11, 0.4);
}
.badge-over {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 700;
    padding: 0.12rem 0.5rem;
    border-radius: 999px;
    background: rgba(239, 68, 68, 0.18);
    color: #dc2626;
    border: 1px solid rgba(239, 68, 68, 0.4);
}

/* Tighter sidebar snapshot card */
.sidebar-stats {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0.4rem;
    margin: 0.4rem 0 0.75rem 0;
}
.sidebar-stat {
    background: rgba(148, 163, 184, 0.10);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 8px;
    padding: 0.45rem 0.55rem;
}
.sidebar-stat-val {
    font-size: 0.95rem;
    font-weight: 700;
    line-height: 1.15;
}
.sidebar-stat-lbl {
    font-size: 0.68rem;
    opacity: 0.7;
    text-transform: uppercase;
    letter-spacing: 0.03em;
}

/* Tighter buttons & inputs */
.stButton > button, .stDownloadButton > button {
    border-radius: 8px;
    padding: 0.35rem 0.85rem;
    font-weight: 600;
}

/* Mobile tweaks */
@media (max-width: 640px) {
    .block-container {
        padding-top: 3.75rem !important;
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
    }
    .hero-bar {
        padding: 0.7rem 0.85rem;
    }
    .hero-title {
        font-size: 1.15rem;
    }
    div[data-testid="stMetric"] {
        padding: 0.5rem 0.65rem;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        font-size: 1.15rem !important;
    }
}
</style>
"""


def get_db():
    return get_connection(DEFAULT_DB_PATH)


def get_categories(conn) -> list[str]:
    return get_known_categories(conn, DEFAULT_CATEGORIES)


def render_hero(title: str, subtitle: str, pills: list[str] | None = None) -> None:
    pill_html = ""
    if pills:
        pill_html = '<div class="pill-row">' + "".join(f'<span class="pill">{p}</span>' for p in pills) + "</div>"
    st.markdown(
        f"""
        <div class="hero-bar">
            <div>
                <p class="hero-title">{title}</p>
                <p class="hero-sub">{subtitle}</p>
            </div>
            {pill_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_quick_stats(conn) -> dict[str, int | float]:
    ym = current_year_month()
    tx_count = int(conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])
    uncat_count = int(
        conn.execute("SELECT COUNT(*) FROM transactions WHERE category = 'Uncategorized'").fetchone()[0]
    )
    month_spend = float(
        conn.execute(
            "SELECT COALESCE(SUM(amount), 0.0) FROM transactions WHERE substr(date, 1, 7) = ?",
            (ym,),
        ).fetchone()[0]
    )
    budget_count = int(conn.execute("SELECT COUNT(*) FROM budgets").fetchone()[0])
    return {
        "tx_count": tx_count,
        "uncat_count": uncat_count,
        "month_spend": round(month_spend, 2),
        "budget_count": budget_count,
    }


def render_sidebar(conn) -> str:
    stats = get_quick_stats(conn)
    st.sidebar.markdown("### 💰 Expense Tracker")
    st.sidebar.markdown(
        f"""
        <div class="sidebar-stats">
            <div class="sidebar-stat">
                <div class="sidebar-stat-val">{stats['tx_count']}</div>
                <div class="sidebar-stat-lbl">Transactions</div>
            </div>
            <div class="sidebar-stat">
                <div class="sidebar-stat-val">{stats['uncat_count']}</div>
                <div class="sidebar-stat-lbl">Uncategorized</div>
            </div>
            <div class="sidebar-stat" style="grid-column: span 2;">
                <div class="sidebar-stat-val">{format_currency(float(stats['month_spend']))}</div>
                <div class="sidebar-stat-lbl">Spent in {current_year_month()}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    page = st.sidebar.radio("Navigate", NAV_PAGES, label_visibility="collapsed")
    st.sidebar.divider()
    mode_label = f"Ollama ({OLLAMA_MODEL})" if ASK_USE_LLM else "Rule-based"
    st.sidebar.caption(f"Currency: `{CURRENCY_SYMBOL}` · Ask: `{mode_label}`\n\nLocal SQLite · No external calls")
    return page


def page_import(conn) -> None:
    stats = get_quick_stats(conn)
    rules_count = len(load_rules(DEFAULT_RULES_PATH))
    render_hero(
        "Import Bank Statement CSV",
        "Upload a statement, map columns, auto-categorize via rules & ML, and skip duplicates.",
        [f"{stats['tx_count']} rows in DB", f"{rules_count} rules", f"{stats['uncat_count']} to review"],
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Transactions", stats["tx_count"])
    k2.metric(f"Spent ({current_year_month()})", format_currency(float(stats["month_spend"])))
    k3.metric("Needs Review", stats["uncat_count"])
    k4.metric("Active Budgets", stats["budget_count"])

    left, right = st.columns([1.25, 1], gap="medium")

    with left:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Upload & Column Mapping</div>', unsafe_allow_html=True)
            uploaded = st.file_uploader("Upload a CSV file", type=["csv"])
            c_fmt, c_neg = st.columns([1.4, 1])
            preset_name = c_fmt.selectbox(
                "Bank format preset",
                list(BANK_FORMATS.keys()) + ["Custom Mapping"],
            )
            allow_negative = c_neg.checkbox(
                "Negative = expense",
                value=preset_name.startswith("Bank Export"),
                help="Treat negative debit amounts as positive expenses.",
            )

            if uploaded is not None:
                raw_bytes = uploaded.getvalue()
                try:
                    cols = inspect_csv_columns(raw_bytes)
                except Exception as exc:
                    st.error(f"Could not read CSV headers: {exc}")
                    cols = []

                if cols:
                    if preset_name in BANK_FORMATS:
                        preset = BANK_FORMATS[preset_name]
                        mapping = {
                            "date": preset["date"] if preset["date"] in cols else cols[0],
                            "description": preset["description"] if preset["description"] in cols else cols[min(1, len(cols) - 1)],
                            "amount": preset["amount"] if preset["amount"] in cols else cols[min(2, len(cols) - 1)],
                        }
                        st.caption(
                            f"Columns: `date→{mapping['date']}` · `description→{mapping['description']}` · `amount→{mapping['amount']}`"
                        )
                    else:
                        mc1, mc2, mc3 = st.columns(3)
                        mapping = {
                            "date": mc1.selectbox("Date column", cols, index=0),
                            "description": mc2.selectbox("Description column", cols, index=min(1, len(cols) - 1)),
                            "amount": mc3.selectbox("Amount column", cols, index=min(2, len(cols) - 1)),
                        }

                    if st.button("Import CSV", type="primary", width="stretch"):
                        try:
                            report = import_csv(
                                raw_bytes,
                                conn,
                                column_mapping=mapping,
                                rules_path=DEFAULT_RULES_PATH,
                                allow_negative_debit=allow_negative,
                            )
                            rc1, rc2, rc3, rc4 = st.columns(4)
                            rc1.metric("Rows", report.total_rows)
                            rc2.metric("Imported", report.imported_count)
                            rc3.metric("Duplicates", report.duplicate_count)
                            rc4.metric("Rejected", report.rejected_count)
                            if report.errors:
                                with st.expander(f"Rejected row errors ({len(report.errors)})", expanded=True):
                                    for err in report.errors:
                                        st.write(f"- {err}")
                            else:
                                st.success("All valid rows imported cleanly.")
                        except ValueError as exc:
                            st.error(str(exc))
            else:
                st.caption("Supports Standard CSV (`date, description, amount`) and Bank Export (`Transaction Date, Merchant, Debit`), plus custom mapping.")

    with right:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Quick Demo & Supported Formats</div>', unsafe_allow_html=True)
            st.write("Want to explore every chart, budget, and Ask query right away?")
            if st.button("Load ~200 Synthetic Sample Transactions", width="stretch"):
                sample_path = DEFAULT_DB_PATH.parent / "sample_transactions.csv"
                generate_sample_csv(sample_path, count=200)
                report = import_csv(sample_path, conn, rules_path=DEFAULT_RULES_PATH)
                st.success(f"Loaded {report.imported_count} new sample rows ({report.duplicate_count} already present).")
                st.rerun()

            st.divider()
            st.markdown(
                """
                **Format A (Standard):** `date, description, amount`  
                **Format B (Bank Export):** `Transaction Date, Merchant, Debit`  
                **Deduplication:** exact `(date, description, amount)` skipped on re-import.
                """
            )

    recent = list_transactions(conn)[:10]
    with st.container(border=True):
        st.markdown('<div class="panel-label">Recent Transactions</div>', unsafe_allow_html=True)
        if recent:
            df_recent = pd.DataFrame(recent)[["date", "description", "amount", "category", "source"]]
            st.dataframe(df_recent, width="stretch", hide_index=True)
        else:
            st.info("No transactions yet. Upload a CSV above or click **Load ~200 Synthetic Sample Transactions**.")


def page_review(conn) -> None:
    all_txs = list_transactions(conn)
    uncat_txs = [t for t in all_txs if t["category"] == "Uncategorized"]
    rules = load_rules(DEFAULT_RULES_PATH)

    render_hero(
        "Review & Categorize",
        "Correct categories to create keyword rules and train the local classifier.",
        [f"{len(uncat_txs)} uncategorized", f"{len(rules)} rules"],
    )

    k1, k2, k3 = st.columns(3)
    k1.metric("Needs Review", len(uncat_txs))
    k2.metric("Total Transactions", len(all_txs))
    k3.metric("Active Rules", len(rules))

    left, right = st.columns([1.45, 1], gap="medium")
    with left:
        show_all = st.checkbox("Show all transactions (unchecked = Uncategorized only)", value=False)
        txs = all_txs if show_all else uncat_txs
        cats = get_categories(conn)
        if not txs:
            st.success("All transactions are categorized. Nothing waiting for review.")
        else:
            for tx in txs[:100]:
                with st.container(border=True):
                    c1, c2, c3, c4 = st.columns([2.6, 1.5, 1.6, 0.9])
                    c1.markdown(
                        f"**{tx['description']}**  \n"
                        f"`{tx['date']}` · **{format_currency(tx['amount'])}** · `{tx['category']}`"
                    )
                    default_idx = cats.index(tx["category"]) if tx["category"] in cats else 0
                    new_cat = c2.selectbox("Category", cats, index=default_idx, key=f"rev_cat_{tx['id']}", label_visibility="collapsed")
                    keyword = c3.text_input(
                        "Rule keyword",
                        value=tx["description"].split("#")[0].strip(),
                        key=f"rev_kw_{tx['id']}",
                        label_visibility="collapsed",
                        placeholder="Rule keyword",
                    )
                    if c4.button("Save", key=f"rev_save_{tx['id']}", type="primary", width="stretch"):
                        save_correction(
                            conn,
                            int(tx["id"]),
                            tx["description"],
                            new_cat,
                            rule_keyword=keyword,
                            create_rule=bool(keyword.strip()),
                            rules_path=DEFAULT_RULES_PATH,
                        )
                        st.rerun()

    with right:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Active Keyword Rules (data/rules.json)</div>', unsafe_allow_html=True)
            if rules:
                st.dataframe(
                    pd.DataFrame([{"keyword": k, "category": v} for k, v in rules.items()]),
                    width="stretch",
                    hide_index=True,
                    height=420,
                )
            else:
                st.write("No rules configured yet.")


def page_add_edit(conn) -> None:
    txs = list_transactions(conn)
    cats = get_categories(conn)
    render_hero(
        "Add, Edit & Delete Transactions",
        "Record manual cash/UPI expenses or edit and safely remove existing entries.",
        [f"{len(txs)} stored"],
    )

    left, right = st.columns(2, gap="medium")

    with left:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Add Manual Transaction</div>', unsafe_allow_html=True)
            with st.form("manual_tx_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                tx_date_str = c1.text_input("Date (YYYY-MM-DD)", value=date.today().isoformat())
                tx_amount_str = c2.text_input(f"Amount ({CURRENCY_SYMBOL})", value="")
                c3, c4 = st.columns(2)
                tx_category = c3.selectbox("Category", cats)
                tx_desc = c4.text_input("Description", value="", placeholder="e.g., Chai & snacks")
                tx_note = st.text_input("Note (optional)", value="")
                submitted = st.form_submit_button("Add Transaction", type="primary", width="stretch")

            if submitted:
                try:
                    iso_date = parse_date_string(tx_date_str)
                    amount = parse_amount_value(tx_amount_str, allow_negative_debit=False)
                    desc = tx_desc.strip() or f"Manual {tx_category}"
                    row_id = insert_transaction(conn, iso_date, desc, amount, tx_category, tx_note, source="manual")
                    if row_id is None:
                        st.warning("Duplicate transaction already exists (same date, description, and amount).")
                    else:
                        st.success(f"Added #{row_id}: {desc} ({format_currency(amount)}).")
                        st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    with right:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Edit or Delete Existing</div>', unsafe_allow_html=True)
            if not txs:
                st.info("No transactions yet.")
            else:
                options = {
                    f"#{t['id']} | {t['date']} | {t['description']} | {format_currency(t['amount'])}": t
                    for t in txs
                }
                selected_label = st.selectbox("Select transaction", list(options.keys()))
                tx = options[selected_label]

                with st.form(f"edit_tx_{tx['id']}"):
                    c1, c2 = st.columns(2)
                    e_date = c1.text_input("Date (YYYY-MM-DD)", value=tx["date"])
                    e_amount = c2.text_input(f"Amount ({CURRENCY_SYMBOL})", value=f"{tx['amount']:.2f}")
                    c3, c4 = st.columns(2)
                    cat_idx = cats.index(tx["category"]) if tx["category"] in cats else 0
                    e_cat = c3.selectbox("Category", cats, index=cat_idx)
                    e_desc = c4.text_input("Description", value=tx["description"])
                    e_note = st.text_input("Note", value=tx["note"])
                    save_clicked = st.form_submit_button("Save Changes", type="primary", width="stretch")

                if save_clicked:
                    try:
                        iso_date = parse_date_string(e_date)
                        amount = parse_amount_value(e_amount, allow_negative_debit=False)
                        if not e_desc.strip():
                            raise ValueError("Description must not be empty.")
                        update_transaction(
                            conn,
                            int(tx["id"]),
                            date=iso_date,
                            description=e_desc,
                            amount=amount,
                            category=e_cat,
                            note=e_note,
                        )
                        st.success("Transaction updated.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

                d1, d2 = st.columns([2, 1])
                confirm = d1.checkbox(f"Confirm delete #{tx['id']}", key=f"del_chk_{tx['id']}")
                if d2.button("Delete", disabled=not confirm, key=f"del_btn_{tx['id']}", width="stretch"):
                    delete_transaction(conn, int(tx["id"]))
                    st.success(f"Deleted #{tx['id']}.")
                    st.rerun()

    if txs:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Latest Entries</div>', unsafe_allow_html=True)
            st.dataframe(
                pd.DataFrame(txs[:25])[["id", "date", "description", "amount", "category", "note", "source"]],
                width="stretch",
                hide_index=True,
            )


def page_search(conn) -> None:
    render_hero(
        "Search & Filter",
        "Slice your spending history by keyword, category, date range, and amount.",
    )
    cats = ["All"] + get_categories(conn)
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([2, 1.2, 1, 1])
        text = c1.text_input("Keyword (description or note)", placeholder="e.g., Swiggy, Uber, rent")
        category = c2.selectbox("Category", cats)
        min_amt_raw = c3.text_input(f"Min ({CURRENCY_SYMBOL})", value="")
        max_amt_raw = c4.text_input(f"Max ({CURRENCY_SYMBOL})", value="")

        use_dates = st.checkbox("Filter by date range", value=False)
        start_date = end_date = None
        if use_dates:
            d1, d2 = st.columns(2)
            start_val = d1.date_input("Start date", value=date.today().replace(day=1))
            end_val = d2.date_input("End date", value=date.today())
            start_date = start_val.isoformat()
            end_date = end_val.isoformat()

    min_amt = max_amt = None
    try:
        if min_amt_raw.strip():
            min_amt = float(min_amt_raw)
        if max_amt_raw.strip():
            max_amt = float(max_amt_raw)
    except ValueError:
        st.error("Amount filters must be valid numbers.")
        return

    results = search_transactions(
        conn,
        text=text or None,
        start_date=start_date,
        end_date=end_date,
        category=category,
        min_amount=min_amt,
        max_amount=max_amt,
    )
    total = sum(float(r["amount"]) for r in results)
    avg = (total / len(results)) if results else 0.0
    largest = max((float(r["amount"]) for r in results), default=0.0)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Matches", len(results))
    k2.metric("Total", format_currency(total))
    k3.metric("Average", format_currency(avg))
    k4.metric("Largest", format_currency(largest))

    if results:
        st.dataframe(pd.DataFrame(results), width="stretch", hide_index=True)
    else:
        st.info("No transactions match the selected filters.")


def page_budgets(conn) -> None:
    cats = get_categories(conn)
    months = available_months(conn)
    default_ym = current_year_month()
    if default_ym not in months:
        months = [default_ym] + months

    render_hero(
        "Budgets & Recurring Expenses",
        "Set monthly limits with 80% / 100% alerts and generate recurring bills once per month.",
    )
    selected_ym = st.selectbox("Active month", months, index=0)

    report = get_budget_report(conn, selected_ym)
    warn_count = sum(1 for r in report if r["status"] == "warning")
    over_count = sum(1 for r in report if r["status"] == "exceeded")
    total_limit = sum(float(r["monthly_limit"]) for r in report)
    total_spent = sum(float(r["spent"]) for r in report)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Budgeted Total", format_currency(total_limit))
    k2.metric("Spent vs Budget", format_currency(total_spent))
    k3.metric("At ≥80% Warning", warn_count)
    k4.metric("Over ≥100%", over_count)

    left, right = st.columns([1.3, 1], gap="medium")
    with left:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Category Budgets</div>', unsafe_allow_html=True)
            with st.form("budget_form"):
                c1, c2, c3 = st.columns([1.6, 1.4, 1])
                b_cat = c1.selectbox("Category", cats)
                b_limit = c2.number_input(f"Limit ({CURRENCY_SYMBOL})", min_value=1.0, value=5000.0, step=100.0)
                c3.markdown("<div style='height:1.65rem'></div>", unsafe_allow_html=True)
                b_save = c3.form_submit_button("Save", type="primary", width="stretch")
            if b_save:
                set_budget(conn, b_cat, b_limit)
                st.rerun()

            if not report:
                st.info("No budgets configured yet.")
            else:
                for row in report:
                    pct = min(row["percent_used"] / 100.0, 1.0)
                    badge_cls = (
                        "badge-over"
                        if row["status"] == "exceeded"
                        else ("badge-warn" if row["status"] == "warning" else "badge-ok")
                    )
                    badge_txt = (
                        "OVER 100%"
                        if row["status"] == "exceeded"
                        else ("WARNING ≥80%" if row["status"] == "warning" else "ON TRACK")
                    )
                    bc1, bc2 = st.columns([5, 1])
                    bc1.markdown(
                        f"**{row['category']}** <span class='{badge_cls}'>{badge_txt}</span>  \n"
                        f"{format_currency(row['spent'])} / {format_currency(row['monthly_limit'])} "
                        f"({row['percent_used']:.1f}%) · Remaining: **{format_currency(row['remaining'])}**",
                        unsafe_allow_html=True,
                    )
                    bc1.progress(pct)
                    if bc2.button("✕", key=f"rm_budget_{row['category']}", help="Remove budget"):
                        delete_budget(conn, row["category"])
                        st.rerun()

    with right:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Recurring Expenses</div>', unsafe_allow_html=True)
            with st.form("recurring_form", clear_on_submit=True):
                r1, r2 = st.columns(2)
                r_name = r1.text_input("Name", placeholder="e.g., Rent")
                r_amount = r2.number_input(f"Amount ({CURRENCY_SYMBOL})", min_value=1.0, value=1000.0, step=50.0)
                r3, r4 = st.columns(2)
                r_cat = r3.selectbox("Category", cats, key="rec_cat")
                r_day = r4.number_input("Day of month", min_value=1, max_value=31, value=1)
                r_add = st.form_submit_button("Add Recurring Item", width="stretch")
            if r_add:
                try:
                    add_recurring_item(conn, r_name, r_amount, r_cat, int(r_day))
                    st.success(f"Added '{r_name}'.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

            rec_items = list_recurring_items(conn)
            if rec_items:
                st.dataframe(pd.DataFrame(rec_items), width="stretch", hide_index=True)
                if st.button(f"Generate for {selected_ym}", type="primary", width="stretch"):
                    created = generate_recurring_for_month(conn, selected_ym)
                    st.success(f"Generated {created} new transaction(s) for {selected_ym}.")
                    st.rerun()
                dc1, dc2 = st.columns([2.2, 1])
                del_id = dc1.selectbox("Delete item", [f"{i['id']}: {i['name']}" for i in rec_items], label_visibility="collapsed")
                if dc2.button("Delete", width="stretch"):
                    delete_recurring_item(conn, int(del_id.split(":")[0]))
                    st.rerun()
            else:
                st.info("No recurring items configured yet.")


def page_summary(conn) -> None:
    months = available_months(conn)
    render_hero(
        "Monthly Summary & Comparison",
        "Category breakdown, bar chart, CSV export, and month-over-month deltas.",
    )
    if not months:
        st.info("No transactions yet. Import a CSV or load sample data on the **Import** page.")
        return

    c_sel, c_exp = st.columns([3, 1])
    selected_ym = c_sel.selectbox("Select month", months, index=0)
    df = monthly_category_totals(conn, selected_ym)
    mom_df = month_over_month_comparison(conn, selected_ym)

    if not df.empty:
        c_exp.markdown("<div style='height:1.65rem'></div>", unsafe_allow_html=True)
        c_exp.download_button(
            label="Export CSV",
            data=export_summary_csv(df),
            file_name=f"expense_summary_{selected_ym}.csv",
            mime="text/csv",
            width="stretch",
        )

    tx_month = search_transactions(conn, start_date=f"{selected_ym}-01", end_date=f"{selected_ym}-31")
    total = float(df["total"].sum()) if not df.empty else 0.0
    last_total = float(mom_df["last_month"].sum()) if not mom_df.empty else 0.0
    delta_val = round(total - last_total, 2)
    top_cat = str(df.iloc[0]["category"]) if not df.empty else "—"

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"Total ({selected_ym})", format_currency(total))
    k2.metric("Transactions", len(tx_month))
    k3.metric("Top Category", top_cat)
    k4.metric("vs Last Month", format_currency(abs(delta_val)), delta=f"{'+' if delta_val > 0 else '-'}{format_currency(abs(delta_val))}" if delta_val != 0 else "0")

    if df.empty:
        st.info(f"No expenses recorded in {selected_ym}.")
    else:
        left, right = st.columns([1.45, 1], gap="medium")
        with left:
            with st.container(border=True):
                st.markdown('<div class="panel-label">Spend by Category</div>', unsafe_allow_html=True)
                st.bar_chart(df.set_index("category")["total"], height=300)
        with right:
            with st.container(border=True):
                st.markdown('<div class="panel-label">Category Totals</div>', unsafe_allow_html=True)
                st.dataframe(df, width="stretch", hide_index=True, height=300)

    with st.container(border=True):
        st.markdown('<div class="panel-label">Month-over-Month Comparison</div>', unsafe_allow_html=True)
        if mom_df.empty:
            st.info("Not enough data for comparison.")
        else:
            st.dataframe(mom_df, width="stretch", hide_index=True)


def page_income(conn) -> None:
    months = available_months(conn)
    default_ym = current_year_month()
    if default_ym not in months:
        months = [default_ym] + months

    render_hero(
        "Income & Monthly Net",
        "Track income sources and monitor savings (income minus expenses).",
    )
    selected_ym = st.selectbox("Select month", months, index=0)
    cf = monthly_cashflow(conn, selected_ym)
    savings_rate = ((cf["net"] / cf["income"]) * 100.0) if cf["income"] > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Income", format_currency(cf["income"]))
    k2.metric("Expenses", format_currency(cf["expenses"]))
    k3.metric("Net Savings", format_currency(cf["net"]))
    k4.metric("Savings Rate", f"{savings_rate:.1f}%")

    left, right = st.columns([1, 1.3], gap="medium")
    with left:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Add Income Entry</div>', unsafe_allow_html=True)
            with st.form("income_form", clear_on_submit=True):
                i1, i2 = st.columns(2)
                inc_date = i1.text_input("Date (YYYY-MM-DD)", value=date.today().isoformat())
                inc_amount = i2.text_input(f"Amount ({CURRENCY_SYMBOL})", value="")
                inc_source = st.text_input("Source", value="Salary")
                inc_note = st.text_input("Note (optional)", value="")
                submitted = st.form_submit_button("Add Income", type="primary", width="stretch")
            if submitted:
                try:
                    add_income(conn, inc_date, inc_source, inc_amount, inc_note)
                    st.success("Income entry recorded.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    with right:
        with st.container(border=True):
            st.markdown('<div class="panel-label">Recorded Income</div>', unsafe_allow_html=True)
            entries = list_income(conn, selected_ym)
            if entries:
                st.dataframe(pd.DataFrame(entries), width="stretch", hide_index=True)
                dc1, dc2 = st.columns([2.5, 1])
                del_sel = dc1.selectbox(
                    "Remove entry",
                    [f"{e['id']}: {e['date']} — {e['source']} ({format_currency(e['amount'])})" for e in entries],
                    label_visibility="collapsed",
                )
                if dc2.button("Delete", width="stretch"):
                    delete_income(conn, int(del_sel.split(":")[0]))
                    st.rerun()
            else:
                st.info(f"No income entries for {selected_ym}.")


def page_ask(conn) -> None:
    mode_pill = f"LLM: {OLLAMA_MODEL}" if ASK_USE_LLM else "Rule-based parser"
    render_hero(
        "Ask About Your Spending",
        "All totals are calculated deterministically with SQLite — no model ever does arithmetic.",
        [mode_pill, "Verified rows shown"],
    )

    if "ask_input" not in st.session_state:
        st.session_state["ask_input"] = ""
    if "ask_submit" not in st.session_state:
        st.session_state["ask_submit"] = False

    with st.container(border=True):
        c_q, c_btn = st.columns([4.2, 1])
        question = c_q.text_input(
            "Ask a question",
            key="ask_input",
            placeholder="e.g., How much did I spend on food this month?",
            label_visibility="collapsed",
        )
        clicked = c_btn.button("Ask", type="primary", width="stretch")

        st.caption("Quick examples (click to run):")
        chip_cols = st.columns(3)
        for idx, ex in enumerate(EXAMPLE_QUESTIONS):
            if chip_cols[idx % 3].button(ex, key=f"ex_{idx}", width="stretch"):
                st.session_state["ask_pending_q"] = ex
                st.rerun()

    pending_q = st.session_state.pop("ask_pending_q", None)
    active_q = pending_q if pending_q is not None else (question if (clicked and question.strip()) else None)

    if active_q:
        cats = get_categories(conn)
        query, parser_used = parse_with_optional_llm(active_q, categories=cats)
        if query is None:
            st.warning(didnt_understand_message())
        else:
            result = execute_query(conn, query)
            sentence, df = format_answer(result)
            with st.container(border=True):
                st.markdown(f"#### {sentence}")
                st.caption(
                    f"Question: *{active_q}* · Parsed by: `{parser_used}` · Intent: `{query.intent}` · "
                    f"Category: `{query.category or 'All'}` · Period: `{query.period_label or 'All time'}`"
                )
                if not df.empty:
                    st.dataframe(df, width="stretch", hide_index=True)

    with st.container(border=True):
        misc_txs = get_miscellaneous_transactions(conn)
        st.markdown(
            f'<div class="panel-label">Miscellaneous (Uncategorized & Misc) — {len(misc_txs)} item(s)</div>',
            unsafe_allow_html=True,
        )
        cats = [c for c in get_categories(conn) if c != "Uncategorized"]
        if not misc_txs:
            st.success("No Miscellaneous or Uncategorized transactions left.")
        else:
            for tx in misc_txs[:50]:
                c1, c2, c3 = st.columns([4, 2, 1])
                c1.write(f"`{tx['date']}` · **{tx['description']}** · **{format_currency(tx['amount'])}** (`{tx['category']}`)")
                new_cat = c2.selectbox("Category", cats, key=f"misc_cat_{tx['id']}", label_visibility="collapsed")
                if c3.button("Update", key=f"misc_btn_{tx['id']}", width="stretch"):
                    save_correction(
                        conn,
                        int(tx["id"]),
                        tx["description"],
                        new_cat,
                        rule_keyword=tx["description"].split("#")[0].strip(),
                        create_rule=True,
                        rules_path=DEFAULT_RULES_PATH,
                    )
                    st.rerun()


def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    with get_db() as conn:
        page = render_sidebar(conn)
        if page == "Import":
            page_import(conn)
        elif page == "Review":
            page_review(conn)
        elif page == "Add and Edit":
            page_add_edit(conn)
        elif page == "Search":
            page_search(conn)
        elif page == "Budgets":
            page_budgets(conn)
        elif page == "Summary":
            page_summary(conn)
        elif page == "Income":
            page_income(conn)
        elif page == "Ask":
            page_ask(conn)


if __name__ == "__main__":
    main()
