# Expense Tracker

A local-first personal expense tracker built with Python 3.11, pandas, scikit-learn, Pydantic, SQLite, and Streamlit. All data stays on your machine in `data/expenses.db` with no external service calls.

## WSL Setup

Inside Ubuntu on WSL 2:

```bash
cd ~/projects/expense-tracker
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Generate synthetic sample data (optional):

```bash
python scripts/make_sample.py
```

## Running the App

```bash
source .venv/bin/activate
streamlit run app.py
```

## Running Tests

```bash
source .venv/bin/activate
python -m pytest -v
```

Tests run against temporary SQLite databases with no network access and no LLM required.

## How Rules & Categorization Work

1. When a transaction is imported, `src/categorize.py` checks `data/rules.json` first (case-insensitive substring match, longest keyword checked first).
2. If no rule matches, a `scikit-learn` `TfidfVectorizer` + `LogisticRegression` classifier trained on your saved corrections runs — **only** once at least 10 corrected examples exist spanning at least 2 categories, and only if the top class probability is ≥ `0.55`.
3. Otherwise, the transaction is labeled `Uncategorized` instead of guessing.
4. Saving a correction on the **Review** page (or quick-recategorizing on the **Ask** page) stores a training example in SQLite and adds/updates the keyword rule in `data/rules.json`.

## Supported Question Patterns (Ask Page)

Every number is computed deterministically by SQLite/pandas — no model performs arithmetic or sees transaction rows.

- *"How much did I spend on food this month?"*
- *"How much went to miscellaneous in March?"* (`Miscellaneous` covers `Uncategorized` + `Misc`)
- *"What was my total spending last month?"*
- *"What is my biggest expense this month?"*
- *"Compare my food spending with last month"*
- *"Which categories are over budget this month?"*
- *"List my transport transactions in March"*

Unrecognized questions return an **"I didn't understand"** message with examples instead of guessing.

## Optional Local Model (Ollama)

By default, the **Ask** page uses the rule-based parser (`src/ask/parser.py`). To enable the optional local Ollama parser:

```bash
ollama pull qwen2.5:3b
export ASK_USE_LLM=true
export OLLAMA_URL=http://localhost:11434
export OLLAMA_MODEL=qwen2.5:3b
streamlit run app.py
```

Only the question text and the list of valid category names are sent to Ollama — never transaction data. Every model response is validated against the Pydantic `StructuredQuery` schema (`src/ask/schema.py`). If Ollama is unreachable or returns invalid output, the app falls back to the rule-based parser and logs only that a fallback occurred.

## Privacy Notes

- All financial data is stored locally in `data/expenses.db` (ignored by `.gitignore`).
- No external APIs or cloud services are called.
- Only generated synthetic data is used in tests and `scripts/make_sample.py`.
- Application logs never record transaction descriptions, amounts, notes, or questions typed by the user.

## Defaults Chosen

- **Currency symbol**: `₹` (override with `CURRENCY_SYMBOL` env var, e.g. `export CURRENCY_SYMBOL="$"`).
- **Default Ollama model**: `qwen2.5:3b` (override with `OLLAMA_MODEL` env var).
- **Optional LLM flag**: `ASK_USE_LLM=false` (default), `OLLAMA_URL=http://localhost:11434`.
- **Categories**: `Food`, `Transport`, `Groceries`, `Utilities`, `Entertainment`, `Shopping`, `Health`, `Rent`, `Misc`, `Uncategorized`.
- **CSV format presets**:
  - Standard CSV: `date`, `description`, `amount` (`YYYY-MM-DD`, positive = expense).
  - Bank Export: `Transaction Date`, `Merchant`, `Debit` (`MM/DD/YYYY`, optional negative debit normalization).
- **Duplicate key**: exact match on `(date, description.strip(), round(amount, 2))` enforced via SQLite `UNIQUE` constraint.
- **Classifier threshold**: activates at `≥ 10` user corrections across `≥ 2` categories with probability `≥ 0.55`.
- **Recurring day clamping**: `day_of_month` values beyond a month's length (e.g., 31 in February) clamp to the last day of that month.
- **Database path**: `data/expenses.db` (override with `EXPENSE_DB_PATH` env var).
- **Rules path**: `data/rules.json` (override with `EXPENSE_RULES_PATH` env var).

## Hosting Note

This project keeps dependencies pinned in `requirements.txt`, reads configuration/overrides from environment variables, and starts with a single documented command (`streamlit run app.py`). To host it later, deploy it inside a container or Python PaaS (e.g., Streamlit Community Cloud, Render, or Fly.io) with persistent storage mounted for `data/` — or swap `src/storage.py` to a managed PostgreSQL database and add authentication in front of the app.
