from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from fiboard.cli import main
from fiboard.config import load_config
from fiboard.core import balance_sheet, load_snapshot
from fiboard.demo import generate_demo_ledger, write_demo_files


@pytest.fixture(scope="module")
def demo_ledger(tmp_path_factory) -> Path:
    return write_demo_files(tmp_path_factory.mktemp("demo"))


def test_demo_ledger_loads_clean(demo_ledger):
    snapshot = load_snapshot(demo_ledger)
    assert snapshot.diagnostics() == []
    assert snapshot.default_currency == "USD"
    # Three years of monthly life, not a stub.
    assert len(snapshot.transactions) > 400


def test_demo_dates_are_relative_to_today():
    today = date(2030, 5, 17)
    text = generate_demo_ledger(today)
    assert "2027-06-01" in text  # start: 35 months back
    assert "2030-05-01" in text  # current month's salary
    assert "2030-06" not in text  # nothing in the future


def test_demo_generation_is_deterministic():
    today = date(2026, 12, 27)
    assert generate_demo_ledger(today) == generate_demo_ledger(today)


def test_demo_balance_sheet_is_sane(demo_ledger):
    snapshot = load_snapshot(demo_ledger)
    report = balance_sheet(
        snapshot, as_of=date.today() + timedelta(days=1), mode="cost",
        currency="USD", show_zero=False, show_closed=False,
    )
    totals = report["totals"]
    assert Decimal(totals["assets"]) > Decimal("50000")
    assert Decimal(totals["net_income"]) > 0
    assert Decimal(totals["net_worth"]) > Decimal("50000")
    assert totals["incomplete"] is False


def test_demo_config_parses_clean(demo_ledger):
    result = load_config(demo_ledger)
    assert result.errors == []
    assert len(result.widgets) == 3
    assert all(widget.error is None for widget in result.widgets)


def test_cli_demo_rejects_ledger_argument(tmp_path):
    ledger = tmp_path / "x.beancount"
    ledger.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["--demo", str(ledger)])


def test_cli_requires_ledger_or_demo():
    with pytest.raises(SystemExit):
        main([])
