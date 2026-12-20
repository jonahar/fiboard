"""Parity-diff against bean-query and file-watch behavior."""

import csv
import io
import shutil
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from beanlens.core import aggregate_positions, balance_sheet, holdings, load_snapshot
from beanlens.service import LedgerService

FIXTURES = Path(__file__).parent.parent / "fixtures"


def bean_query(ledger: Path, query: str) -> list[dict[str, str]]:
    result = subprocess.run(
        [sys.executable, "-m", "beanquery", "-f", "csv", str(ledger), query],
        capture_output=True,
        text=True,
        check=True,
    )
    return list(csv.DictReader(io.StringIO(result.stdout)))


def test_account_balances_match_bean_query():
    for fixture in ("minimal.beancount", "multi.beancount"):
        ledger = FIXTURES / fixture
        rows = bean_query(
            ledger,
            "SELECT account, sum(position) AS bal GROUP BY account ORDER BY account",
        )
        snapshot = load_snapshot(ledger)
        ours = aggregate_positions(snapshot.transactions)
        for row in rows:
            account = row["account"]
            # bean-query renders e.g. "13500.00 USD" or multi-position lists;
            # compare single-currency accounts exactly.
            parts = row["bal"].strip().split(", ")
            if len(parts) != 1:
                continue
            amount, currency = parts[0].rsplit(" ", 1)
            our_total = sum(
                units
                for (commodity, _cost, _ccy), units in ours.get(account, {}).items()
                if commodity == currency
            )
            assert our_total == Decimal(amount), (fixture, account)


def test_converted_assets_match_bean_query():
    rows = bean_query(
        FIXTURES / "multi.beancount",
        "SELECT sum(convert(position, 'ILS')) AS total "
        "WHERE account ~ '^Assets:' AND date <= 2024-12-31",
    )
    amount, currency = rows[0]["total"].strip().rsplit(" ", 1)
    assert currency == "ILS"
    snapshot = load_snapshot(FIXTURES / "multi.beancount")
    report = balance_sheet(
        snapshot, as_of=date(2024, 12, 31), mode="market", currency="ILS",
        show_zero=False, show_closed=False,
    )
    assert Decimal(report["totals"]["assets"]) == Decimal(amount)


def test_holdings_match_bean_query():
    rows = bean_query(
        FIXTURES / "multi.beancount",
        "SELECT sum(convert(position, 'ILS')) AS mv, sum(cost(position)) AS cost "
        "WHERE account = 'Assets:Investments:Brokerage' AND date <= 2024-05-02",
    )
    mv_amount, mv_currency = rows[0]["mv"].strip().rsplit(" ", 1)
    cost_amount, cost_currency = rows[0]["cost"].strip().rsplit(" ", 1)
    assert (mv_currency, cost_currency) == ("ILS", "USD")
    snapshot = load_snapshot(FIXTURES / "multi.beancount")
    report = holdings(snapshot, as_of=date(2024, 5, 2), currency="ILS")
    assert Decimal(report["totals"]["market_value"]) == Decimal(mv_amount)
    # Cost basis in ILS at the 2024-05-02 USD price of 3.70.
    assert Decimal(report["totals"]["cost_basis"]) == Decimal(cost_amount) * Decimal(
        "3.70"
    )


def test_watch_stale_then_reload(tmp_path):
    ledger = tmp_path / "main.beancount"
    shutil.copy(FIXTURES / "minimal.beancount", ledger)
    service = LedgerService(ledger)
    assert service.is_stale() is False
    first_snapshot = service.snapshot.snapshot_id
    with ledger.open("a") as handle:
        handle.write(
            '\n2024-03-01 * "Cafe" "Coffee" #food\n'
            "  Expenses:Food:Restaurants  6.00 USD\n"
            "  Assets:Bank:Checking\n"
        )
    assert service.is_stale() is True
    # Stale view still serves the old snapshot until explicit reload.
    assert service.snapshot.snapshot_id == first_snapshot
    service.reload()
    assert service.is_stale() is False
    assert service.snapshot.snapshot_id != first_snapshot
    assert service.status()["transaction_count"] == 6
