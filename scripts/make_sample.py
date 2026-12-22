"""Generate a synthetic bank statement CSV (~200 rows) across several months.

Uses only fake merchant names and amounts. No real financial data.
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

MERCHANTS = [
    ("SWIGGY ORDER", 180, 950),
    ("ZOMATO DELIVERY", 200, 1100),
    ("STARBUCKS COFFEE", 220, 620),
    ("CAFE COFFEE DAY", 150, 480),
    ("UBER RIDE", 120, 650),
    ("OLA CAB", 140, 580),
    ("METRO CARD RECHARGE", 200, 1000),
    ("BIGBASKET GROCERIES", 600, 3200),
    ("BLINKIT INSTANT", 180, 1400),
    ("DMART SUPERMARKET", 800, 4500),
    ("ELECTRICITY BILL", 1200, 3800),
    ("AIRTEL BROADBAND", 799, 1499),
    ("NETFLIX SUBSCRIPTION", 499, 649),
    ("SPOTIFY PREMIUM", 119, 199),
    ("BOOKMYSHOW TICKETS", 350, 1200),
    ("AMAZON SHOPPING", 450, 4200),
    ("FLIPKART ORDER", 500, 3600),
    ("APOLLO PHARMACY", 180, 1600),
    ("LOCAL BAKERY", 90, 420),
    ("NEIGHBORHOOD HARDWARE", 150, 980),
    ("STATIONERY MART", 80, 540),
    ("RANDOM KIOSK", 60, 350),
]


def generate_sample_csv(output_path: Path, count: int = 200, seed: int = 42) -> Path:
    rng = random.Random(seed)
    today = date.today()
    start = today.replace(day=1) - timedelta(days=120)
    span_days = (today - start).days

    rows: list[tuple[str, str, str]] = []
    for i in range(count):
        tx_date = start + timedelta(days=rng.randint(0, max(span_days, 1)))
        merchant, low, high = rng.choice(MERCHANTS)
        amount = round(rng.uniform(low, high), 2)
        rows.append((tx_date.strftime("%Y-%m-%d"), f"{merchant} #{1000 + i}", f"{amount:.2f}"))

    # Add a few monthly rent entries
    seen_months = sorted({r[0][:7] for r in rows})
    for ym in seen_months:
        rows.append((f"{ym}-01", "LANDLORD HOUSE RENT", "18000.00"))

    rows.sort(key=lambda r: r[0])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "description", "amount"])
        writer.writerows(rows)
    return output_path


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "data" / "sample_transactions.csv"
    path = generate_sample_csv(out, count=200)
    print(f"Generated synthetic CSV at {path}")
