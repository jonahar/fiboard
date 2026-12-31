"""Built-in demo ledger for `fiboard --demo`.

The ledger is generated in code with dates relative to today, so the demo
always shows a living three years of history (dashboard charts, donuts,
holdings) instead of going stale like a committed sample file would.
Generation is seeded, so every run produces the same amounts.
"""

from __future__ import annotations

import random
import tempfile
from datetime import date
from pathlib import Path

_MONTHS = 36

_DEMO_CONFIG = """\
default_page = "dashboard"

[[dashboard.widgets]]
type = "allocation"
title = "Assets by category"
accounts = ["Assets"]
group_by = "account-metadata:category"
default_label = "Other"

[[dashboard.widgets]]
type = "bars"
title = "Monthly expenses"
accounts = ["Expenses"]
group_by = "account:2"
range = "12m"
granularity = "monthly"

[[dashboard.widgets]]
type = "table"
title = "Cash by account"
accounts = ["Assets"]
group_by = "account"
filter_by = "account-metadata:category"
filter_group = "Cash"
"""

_ACCOUNTS = [
    ("Assets:Checking", "Cash"),
    ("Assets:Savings", "Cash"),
    ("Assets:Euro-Savings", "Cash"),
    ("Assets:Shekel-Checking", "Cash"),
    ("Assets:Brokerage", "Investments"),
    ("Liabilities:Credit-Card", None),
    ("Equity:Opening-Balances", None),
    ("Income:Employment:Salary", None),
    ("Income:Employment:Bonus", None),
    ("Income:Freelance", None),
    ("Income:Dividends", None),
    ("Income:Interest", None),
    ("Expenses:Housing:Rent", None),
    ("Expenses:Housing:Utilities", None),
    ("Expenses:Food:Groceries", None),
    ("Expenses:Food:Dining", None),
    ("Expenses:Transport:Transit", None),
    ("Expenses:Transport:Fuel", None),
    ("Expenses:Leisure:Subscriptions", None),
    ("Expenses:Leisure:Travel", None),
    ("Expenses:Shopping", None),
    ("Expenses:Health", None),
]


def _month_starts(today: date) -> list[date]:
    starts = []
    year, month = today.year, today.month
    for _ in range(_MONTHS):
        starts.append(date(year, month, 1))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(starts))


def _money(amount: float) -> str:
    return f"{amount:,.2f}"


def generate_demo_ledger(today: date | None = None) -> str:
    today = today or date.today()
    rng = random.Random(20261227)
    months = _month_starts(today)
    start = months[0]
    lines: list[str] = [
        "; FiBoard demo ledger - generated sample data, not real finances.",
        'option "title" "FiBoard demo"',
        'option "operating_currency" "USD"',
        'option "operating_currency" "EUR"',
        # ILS cash is held regularly, so it is an operating currency
        # too; otherwise it would warn as a cost-less position.
        'option "operating_currency" "ILS"',
        "",
        f"{start} commodity GLBX",
        '  name: "Global Equity Fund"',
        '  category: "Investments"',
        f"{start} commodity BONDX",
        '  name: "Bond Fund"',
        '  category: "Investments"',
        "",
    ]
    account_currencies = {
        "Assets:Euro-Savings": "EUR",
        "Assets:Shekel-Checking": "ILS",
        # No constraint on the brokerage: it holds fund shares.
        "Assets:Brokerage": "",
    }
    for account, category in _ACCOUNTS:
        currency = account_currencies.get(
            account, "USD" if account.startswith(("Assets", "Liabilities")) else ""
        )
        lines.append(f"{start} open {account}{' ' + currency if currency else ''}")
        if category:
            lines.append(f'  category: "{category}"')
    lines += [
        "",
        f'{start} * "Opening balances"',
        "  Assets:Checking  12,000.00 USD",
        "  Assets:Savings  8,000.00 USD",
        "  Assets:Euro-Savings  6,000.00 EUR @@ 6,480.00 USD",
        "  Assets:Shekel-Checking  3,000.00 ILS @@ 810.00 USD",
        "  Equity:Opening-Balances  -27,290.00 USD",
        "",
    ]

    def txn(day: date, payee: str, narration: str, postings: list[str], tags: str = "") -> None:
        if day > today:
            return
        suffix = f" {tags}" if tags else ""
        lines.append(f'{day} * "{payee}" "{narration}"{suffix}')
        lines.extend(f"  {posting}" for posting in postings)
        lines.append("")

    prices = {"GLBX": 100.0, "BONDX": 50.0}
    fx = {"EUR": 1.08, "ILS": 0.27}  # USD per unit
    card_due = 0.0  # previous month's card spend, paid mid-month

    for index, month in enumerate(months):
        year_index = index // 12
        salary = 6800 + 200 * year_index
        rent = 1850 + 50 * year_index
        card_spend = 0.0

        def on(day: int, month: date = month) -> date:
            return date(month.year, month.month, day)

        txn(on(1), "Acme Corp", "Monthly salary", [
            f"Assets:Checking  {_money(salary)} USD",
            f"Income:Employment:Salary  -{_money(salary)} USD",
        ])
        if month.month == 12:
            bonus = 4000 + 250 * year_index
            txn(on(20), "Acme Corp", "Annual bonus", [
                f"Assets:Checking  {_money(bonus)} USD",
                f"Income:Employment:Bonus  -{_money(bonus)} USD",
            ])
        txn(on(2), "Landlord", "Rent", [
            f"Expenses:Housing:Rent  {_money(rent)} USD",
            f"Assets:Checking  -{_money(rent)} USD",
        ])
        utilities = rng.uniform(110, 190) * (1.25 if month.month in (12, 1, 2) else 1.0)
        txn(on(10), "City Utilities", "Electricity and water", [
            f"Expenses:Housing:Utilities  {_money(utilities)} USD",
            f"Assets:Checking  -{_money(utilities)} USD",
        ])
        txn(on(5), "Metro Transit", "Monthly pass", [
            "Expenses:Transport:Transit  95.00 USD",
            "Assets:Checking  -95.00 USD",
        ])
        txn(on(8), "Streaming Co", "Subscriptions", [
            "Expenses:Leisure:Subscriptions  45.00 USD",
            "Assets:Checking  -45.00 USD",
        ])
        for week in range(4):
            groceries = rng.uniform(95, 165)
            txn(on(3 + 7 * week), "Market Basket", "Groceries", [
                f"Expenses:Food:Groceries  {_money(groceries)} USD",
                f"Assets:Checking  -{_money(groceries)} USD",
            ])
        for _ in range(rng.randint(3, 5)):
            dining = rng.uniform(24, 92)
            card_spend += dining
            txn(on(rng.randint(1, 28)), rng.choice(
                ["Noodle House", "Pizza Place", "Cafe Luna", "Sushi Bar"]), "Dinner", [
                f"Expenses:Food:Dining  {_money(dining)} USD",
                f"Liabilities:Credit-Card  -{_money(dining)} USD",
            ], tags="#friends" if rng.random() < 0.3 else "")
        if rng.random() < 0.7:
            fuel = rng.uniform(38, 64)
            txn(on(rng.randint(1, 28)), "Fuel Station", "Fuel", [
                f"Expenses:Transport:Fuel  {_money(fuel)} USD",
                f"Assets:Checking  -{_money(fuel)} USD",
            ])
        if rng.random() < 0.6:
            shopping = rng.uniform(35, 240)
            card_spend += shopping
            txn(on(rng.randint(1, 28)), "Online Store", "Shopping", [
                f"Expenses:Shopping  {_money(shopping)} USD",
                f"Liabilities:Credit-Card  -{_money(shopping)} USD",
            ])
        if rng.random() < 0.35:
            health = rng.uniform(30, 160)
            txn(on(rng.randint(1, 28)), "Pharmacy", "Health", [
                f"Expenses:Health  {_money(health)} USD",
                f"Assets:Checking  -{_money(health)} USD",
            ])
        if month.month in (6, 11):  # two trips a year, spent in euros
            trip = rng.uniform(650, 1150)
            txn(on(14), "Airline", "Flights and hotel", [
                f"Expenses:Leisure:Travel  {_money(trip)} EUR",
                f"Assets:Euro-Savings  -{_money(trip)} EUR",
            ], tags="#vacation")
        if month.month in (2, 5, 8, 11):  # quarterly freelance work, paid in euros
            freelance = rng.uniform(900, 1600)
            txn(on(18), "Client GmbH", "Freelance invoice", [
                f"Assets:Euro-Savings  {_money(freelance)} EUR",
                f"Income:Freelance  -{_money(freelance)} EUR",
            ])
        if month.month in (4, 10):  # occasional spending in shekels
            shekels = rng.uniform(400, 900)
            txn(on(12), "Corner Cafe", "Family visit", [
                f"Expenses:Food:Dining  {_money(shekels)} ILS",
                f"Assets:Shekel-Checking  -{_money(shekels)} ILS",
            ], tags="#family")
            top_up_ils = 1500.0
            top_up_usd = round(top_up_ils * fx["ILS"], 2)
            txn(on(20), "Bank", "Top up shekel account", [
                f"Assets:Shekel-Checking  {_money(top_up_ils)} ILS @@ {_money(top_up_usd)} USD",
                f"Assets:Checking  -{_money(top_up_usd)} USD",
            ])
        if card_due > 0:
            txn(on(15), "Card Issuer", "Credit card payment", [
                f"Liabilities:Credit-Card  {_money(card_due)} USD",
                f"Assets:Checking  -{_money(card_due)} USD",
            ])
        card_due = card_spend

        txn(on(3), "Bank", "Transfer to savings", [
            "Assets:Savings  800.00 USD",
            "Assets:Checking  -800.00 USD",
        ])
        interest = rng.uniform(18, 42)
        txn(on(28), "Bank", "Savings interest", [
            f"Assets:Savings  {_money(interest)} USD",
            f"Income:Interest  -{_money(interest)} USD",
        ])

        # Monthly investing: 700 into the equity fund, 300 into bonds.
        for symbol, amount in (("GLBX", 700.0), ("BONDX", 300.0)):
            price = prices[symbol]
            quantity = round(amount / price, 4)
            cost = round(quantity * price, 2)
            txn(on(4), "Broker", f"Buy {symbol}", [
                f"Assets:Brokerage  {quantity} {symbol} {{{price:.2f} USD}}",
                f"Assets:Checking  -{_money(cost)} USD",
            ])
        if month.month in (3, 6, 9, 12):
            dividend = rng.uniform(60, 150) * (1 + index / _MONTHS)
            txn(on(25), "Broker", "Dividends", [
                f"Assets:Checking  {_money(dividend)} USD",
                f"Income:Dividends  -{_money(dividend)} USD",
            ])

        # Month-end prices (today's date for the current month).
        price_day = min(on(28), today)
        for symbol, drift, volatility in (("GLBX", 0.007, 0.035), ("BONDX", 0.0025, 0.008)):
            # Round to cents so buys computed from this price balance
            # against the price as printed in the ledger.
            prices[symbol] = round(prices[symbol] * (1 + rng.gauss(drift, volatility)), 2)
            if price_day <= today:
                lines.append(f"{price_day} price {symbol} {prices[symbol]:.2f} USD")
        for currency, drift, volatility in (("EUR", 0.0, 0.012), ("ILS", 0.0, 0.015)):
            fx[currency] = round(fx[currency] * (1 + rng.gauss(drift, volatility)), 4)
            if price_day <= today:
                lines.append(f"{price_day} price {currency} {fx[currency]:.4f} USD")
        lines.append("")

    return "\n".join(lines)


def write_demo_files(directory: Path) -> Path:
    """Write the demo ledger and its fiboard.toml into `directory`."""
    ledger = directory / "demo.beancount"
    ledger.write_text(generate_demo_ledger(), encoding="utf-8")
    (directory / "fiboard.toml").write_text(_DEMO_CONFIG, encoding="utf-8")
    return ledger


def demo_directory() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="fiboard-demo-")
