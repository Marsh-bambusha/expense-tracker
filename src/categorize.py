"""Transaction categorization via rules.json and optional scikit-learn classifier."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from src.config import (
    DEFAULT_RULES_PATH,
    MIN_CLASSIFIER_CONFIDENCE,
    MIN_TRAINING_CLASSES,
    MIN_TRAINING_EXAMPLES,
)
from src.storage import add_training_example, get_training_examples, update_transaction


def load_rules(rules_path: Path | str | None = None) -> dict[str, str]:
    """Load keyword-to-category rules from JSON file."""
    path = Path(rules_path) if rules_path is not None else DEFAULT_RULES_PATH
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {}
    return {str(k).strip().upper(): str(v).strip() for k, v in data.items() if str(k).strip()}


def save_rules(rules: dict[str, str], rules_path: Path | str | None = None) -> None:
    """Persist keyword-to-category rules to JSON file."""
    path = Path(rules_path) if rules_path is not None else DEFAULT_RULES_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = {str(k).strip().upper(): str(v).strip() for k, v in rules.items() if str(k).strip()}
    path.write_text(json.dumps(normalized, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def add_rule(keyword: str, category: str, rules_path: Path | str | None = None) -> dict[str, str]:
    """Add or update a single keyword rule in rules.json."""
    rules = load_rules(rules_path)
    key = keyword.strip().upper()
    if not key:
        raise ValueError("Rule keyword must not be empty.")
    rules[key] = category.strip()
    save_rules(rules, rules_path)
    return rules


def match_rule(description: str, rules: dict[str, str]) -> str | None:
    """Return matching category if any rule keyword appears in description (case-insensitive)."""
    upper_desc = description.upper()
    # Check longest keywords first so more specific rules win.
    for keyword in sorted(rules.keys(), key=len, reverse=True):
        if keyword and keyword in upper_desc:
            return rules[keyword]
    return None


def train_classifier(examples: list[tuple[str, str]]) -> Pipeline | None:
    """Train a TF-IDF + LogisticRegression classifier when enough data exists."""
    valid = [(d.strip(), c.strip()) for d, c in examples if d.strip() and c.strip() and c.strip() != "Uncategorized"]
    unique_classes = {c for _, c in valid}
    if len(valid) < MIN_TRAINING_EXAMPLES or len(unique_classes) < MIN_TRAINING_CLASSES:
        return None
    texts = [d for d, _ in valid]
    labels = [c for _, c in valid]
    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), lowercase=True)),
            ("clf", LogisticRegression(max_iter=1000)),
        ]
    )
    pipeline.fit(texts, labels)
    return pipeline


def categorize_description(
    description: str,
    rules: dict[str, str] | None = None,
    classifier: Pipeline | None = None,
    *,
    rules_path: Path | str | None = None,
    min_confidence: float = MIN_CLASSIFIER_CONFIDENCE,
) -> str:
    """Categorize a single description using rules first, then classifier, else Uncategorized."""
    active_rules = rules if rules is not None else load_rules(rules_path)
    matched = match_rule(description, active_rules)
    if matched is not None:
        return matched

    if classifier is not None and description.strip():
        probs = classifier.predict_proba([description])[0]
        best_idx = int(probs.argmax())
        if float(probs[best_idx]) >= min_confidence:
            return str(classifier.classes_[best_idx])

    return "Uncategorized"


def categorize_with_conn(
    description: str,
    conn: sqlite3.Connection,
    rules_path: Path | str | None = None,
) -> str:
    """Categorize using rules.json and classifier trained from SQLite training examples."""
    rules = load_rules(rules_path)
    matched = match_rule(description, rules)
    if matched is not None:
        return matched
    examples = get_training_examples(conn)
    clf = train_classifier(examples)
    return categorize_description(description, rules=rules, classifier=clf)


def save_correction(
    conn: sqlite3.Connection,
    tx_id: int,
    description: str,
    new_category: str,
    *,
    rule_keyword: str | None = None,
    create_rule: bool = True,
    rules_path: Path | str | None = None,
) -> None:
    """Save a user category correction, add a training example, and optionally create a rule."""
    clean_cat = new_category.strip()
    if not clean_cat:
        raise ValueError("Category must not be empty.")
    update_transaction(conn, tx_id, category=clean_cat)
    if clean_cat != "Uncategorized":
        add_training_example(conn, description, clean_cat)
        if create_rule:
            keyword = (rule_keyword or description).strip()
            if keyword:
                add_rule(keyword, clean_cat, rules_path=rules_path)
