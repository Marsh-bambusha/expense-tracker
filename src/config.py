"""Central configuration and defaults for the expense tracker.

All secrets and optional runtime overrides come from environment variables.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DEFAULT_DB_PATH = Path(os.getenv("EXPENSE_DB_PATH", str(DATA_DIR / "expenses.db")))
DEFAULT_RULES_PATH = Path(os.getenv("EXPENSE_RULES_PATH", str(DATA_DIR / "rules.json")))

DEFAULT_CATEGORIES = [
    "Food",
    "Transport",
    "Groceries",
    "Utilities",
    "Entertainment",
    "Shopping",
    "Health",
    "Rent",
    "Misc",
    "Uncategorized",
]

CURRENCY_SYMBOL = os.getenv("CURRENCY_SYMBOL", "₹")

# Classifier activation thresholds
MIN_TRAINING_EXAMPLES = 10
MIN_TRAINING_CLASSES = 2
MIN_CLASSIFIER_CONFIDENCE = 0.55

# Optional local LLM settings (Part C)
ASK_USE_LLM = os.getenv("ASK_USE_LLM", "false").strip().lower() in {"1", "true", "yes"}
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")


def format_currency(amount: float, symbol: str | None = None) -> str:
    """Format a numeric amount with the configured currency symbol."""
    sym = CURRENCY_SYMBOL if symbol is None else symbol
    return f"{sym}{amount:,.2f}"
