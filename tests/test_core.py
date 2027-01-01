from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from fiboard.core import (
    aggregate_positions,
    balance_sheet,
    holdings,
    income_statement,
    journal,
    load_snapshot,
)

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(scope="module")
def minimal():
    return load_snapshot(FIXTURES / "minimal.beancount")


@pytest.fixture(scope="module")
def multi():
    return load_snapshot(FIXTURES / "multi.beancount")


def test_minimal_loads_clean(minimal):
    assert minimal.diagnostics() == []
    assert minimal.default_currency == "USD"
    assert len(minimal.transactions) == 5


def test_balance_sheet_minimal(minimal):
    report = balance_sheet(
        minimal, as_of=date(2024, 12, 31), mode="market", currency="USD",
        show_zero=False, show_closed=False,
    )
    totals = report["totals"]
    # Checking 13500, credit card -204.50, opening equity 10000,
    # net income 5000 - 120.50 - 1500 - 84 = 3295.50
    assert Decimal(totals["assets"]) == Decimal("13500")
    assert Decimal(totals["liabilities"]) == Decimal("204.5")
    assert Decimal(totals["equity"]) == Decimal("10000")
    assert Decimal(totals["net_income"]) == Decimal("3295.5")
    assert (
        Decimal(totals["assets"])
        == Decimal(totals["liabilities"])
        + Decimal(totals["equity"])
        + Decimal(totals["net_income"])
    )


def test_balance_sheet_as_of_excludes_future(minimal):
    report = balance_sheet(
        minimal, as_of=date(2024, 1, 31), mode="market", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert Decimal(report["totals"]["assets"]) == Decimal("15000")
    assert Decimal(report["totals"]["net_income"]) == Decimal("4879.5")


def test_income_statement_minimal(minimal):
    report = income_statement(
        minimal, date_from=date(2024, 1, 1), date_to=date(2024, 12, 31),
        mode="market", currency="USD", show_zero=False, show_closed=False,
    )
    assert Decimal(report["totals"]["income"]) == Decimal("5000")
    assert Decimal(report["totals"]["expenses"]) == Decimal("1704.5")
    assert Decimal(report["totals"]["net"]) == Decimal("3295.5")
    assert report["tag"] is None


def test_income_statement_tag_filter(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Income:Salary USD\n"
        "2024-01-01 open Income:Side-Gig USD\n"
        "2024-01-01 open Expenses:Food USD\n"
        "2024-01-01 open Expenses:Travel USD\n"
        '2024-02-01 * "Employer" "Salary" #work\n'
        "  Assets:Cash 3000 USD\n"
        "  Income:Salary -3000 USD\n"
        '2024-02-05 * "Client" "Freelance"\n'
        "  Assets:Cash 500 USD\n"
        "  Income:Side-Gig -500 USD\n"
        '2024-02-10 * "Airline" "Flight" #work\n'
        "  Expenses:Travel 400 USD\n"
        "  Assets:Cash -400 USD\n"
        '2024-02-12 * "Market" "Groceries" #groceries\n'
        "  Expenses:Food 120 USD\n"
        "  Assets:Cash -120 USD\n"
    )
    snapshot = load_snapshot(ledger)

    def report(tag):
        return income_statement(
            snapshot, date_from=date(2024, 1, 1), date_to=date(2024, 12, 31),
            mode="market", currency="USD", show_zero=False, show_closed=False,
            tag=tag,
        )

    filtered = report("work")
    assert filtered["tag"] == "work"
    assert Decimal(filtered["totals"]["income"]) == Decimal("3000")
    assert Decimal(filtered["totals"]["expenses"]) == Decimal("400")
    assert Decimal(filtered["totals"]["net"]) == Decimal("2600")
    income = next(s for s in filtered["sections"] if s["account"] == "Income")
    assert [c["account"] for c in income["children"]] == ["Income:Salary"]

    # A leading "#" is accepted, as in the journal tag filter.
    assert report("#work")["totals"] == filtered["totals"]

    unknown = report("no-such-tag")
    assert Decimal(unknown["totals"]["income"]) == Decimal("0")
    assert Decimal(unknown["totals"]["expenses"]) == Decimal("0")
    assert Decimal(unknown["totals"]["net"]) == Decimal("0")


def test_multi_market_conversion_cross_rate(multi):
    report = balance_sheet(
        multi, as_of=date(2024, 12, 31), mode="market", currency="ILS",
        show_zero=False, show_closed=False,
    )
    # ACME: 11 units left (10+5-4) at 145 USD, USD/ILS 3.70 -> 11*145*3.7 = 5901.50
    # Checking 68000 ILS; USD bank: 2000-1000-600+560 = 960 USD -> 3552 ILS
    # Assets = 68000 + 3552 + 5901.50 = 77453.50
    assert Decimal(report["totals"]["assets"]) == Decimal("77453.5")
    assert any(w["kind"] == "cross-rate" and w["severity"] == "info" for w in report["warnings"])


def test_multi_cost_mode(multi):
    report = balance_sheet(
        multi, as_of=date(2024, 12, 31), mode="cost", currency="ILS",
        show_zero=False, show_closed=False,
    )
    # ACME lots: 6 @100 + 5 @120 = 1200 USD cost -> *3.70 = 4440 ILS
    # Assets = 68000 + 3552 + 4440 = 75992
    assert Decimal(report["totals"]["assets"]) == Decimal("75992")


def test_units_mode_has_no_total(multi):
    report = balance_sheet(
        multi, as_of=date(2024, 12, 31), mode="units", currency="ILS",
        show_zero=False, show_closed=False,
    )
    assert report["totals"]["assets"] is None
    assets = next(s for s in report["sections"] if s["account"] == "Assets")
    units = {u["commodity"]: Decimal(u["amount"]) for u in assets["units"]}
    assert units["ACME"] == Decimal("11")
    assert units["ILS"] == Decimal("68000")


def test_missing_price_is_incomplete_not_silent(multi):
    # Before any ACME price directive (first is 2024-03-15), market value
    # of ACME is unknown and must be flagged, not zeroed.
    report = balance_sheet(
        multi, as_of=date(2024, 2, 15), mode="market", currency="ILS",
        show_zero=False, show_closed=False,
    )
    assert report["totals"]["incomplete"] is True
    assert any(w["kind"] == "missing-price" for w in report["warnings"])
    # The unconvertible position is reported as a residual on the holding
    # account and every ancestor, Fava-style.
    def find(nodes, account):
        for node in nodes:
            if node["account"] == account:
                return node
            found = find(node["children"], account)
            if found:
                return found
        return None

    for account in ("Assets", "Assets:Investments", "Assets:Investments:Brokerage"):
        node = find(report["sections"], account)
        assert node is not None
        assert {"commodity": "ACME", "amount": "10"} in node["residuals"]


def test_cost_mode_residual_is_cost_amount_not_units(tmp_path):
    # 10 ACME bought at 5 XYZ; ACME is priced in USD but XYZ is not.
    # Market mode values the shares; cost mode cannot convert the
    # 50 XYZ cost basis, and the residual must say so — not "10 ACME".
    ledger = tmp_path / "cost-residual.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Equity:Opening-Balances\n"
        '2024-01-02 * "Buy"\n'
        "  Assets:Brokerage  10 ACME {5 XYZ}\n"
        "  Equity:Opening-Balances\n"
        "2024-01-03 price ACME 15 USD\n"
    )
    snap = load_snapshot(ledger)

    def brokerage(report):
        assets = next(s for s in report["sections"] if s["account"] == "Assets")
        return assets["children"][0]

    market = balance_sheet(
        snap, as_of=date(2024, 12, 31), mode="market", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert Decimal(market["totals"]["assets"]) == Decimal("150")
    assert brokerage(market)["incomplete"] is False
    assert brokerage(market)["residuals"] == []

    cost = balance_sheet(
        snap, as_of=date(2024, 12, 31), mode="cost", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert cost["totals"]["incomplete"] is True
    assets = next(s for s in cost["sections"] if s["account"] == "Assets")
    assert assets["residuals"] == [{"commodity": "XYZ", "amount": "50"}]
    assert brokerage(cost)["residuals"] == [{"commodity": "XYZ", "amount": "50"}]
    assert any(
        w["kind"] == "missing-price" and w["commodity"] == "XYZ"
        for w in cost["warnings"]
    )


def test_old_price_is_used_without_warning(multi):
    # Years-old prices are normal (month-end pricing, residual balances);
    # only a missing price warns.
    report = balance_sheet(
        multi, as_of=date(2026, 12, 21), mode="market", currency="ILS",
        show_zero=False, show_closed=False,
    )
    assert not any(w["kind"] == "stale-price" for w in report["warnings"])


def test_journal_filters(multi):
    by_tag = journal(multi, tag="travel")
    assert by_tag["total"] == 1
    assert by_tag["transactions"][0]["payee"] == "Hotel"

    by_account = journal(multi, account="Assets:Investments")
    assert by_account["total"] == 3

    by_text = journal(multi, query="lisbon")
    assert by_text["total"] == 1

    # Multiple terms must all match, in any order and across fields
    # (payee, narration, posting accounts), case-insensitively.
    assert journal(multi, query="LISBON hotel")["total"] == 1
    assert journal(multi, query="lisbon expenses:travel")["total"] == 1
    assert journal(multi, query="hotel groceries")["total"] == 0
    assert journal(multi, query="   ")["total"] == journal(multi)["total"]

    by_date = journal(multi, date_from=date(2024, 4, 1), date_to=date(2024, 4, 30))
    assert by_date["total"] == 3


def test_journal_detail_fields(multi):
    result = journal(multi, tag="groceries")
    txn = result["transactions"][0]
    assert txn["meta"]["receipt"] == "market-2024-04-05.pdf"
    assert txn["tags"] == ["groceries"]


def test_broken_ledger_diagnostics():
    snapshot = load_snapshot(FIXTURES / "broken.beancount")
    diagnostics = snapshot.diagnostics()
    assert len(diagnostics) >= 1
    assert any("balance" in d.message.lower() for d in diagnostics)


def test_plugin_import_via_python_paths(tmp_path):
    """Plugins in a package at a repo root import when that root is passed."""
    pkg = tmp_path / "plugins"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "noop.py").write_text(
        "__plugins__ = ('noop',)\n\n\ndef noop(entries, options_map):\n    return entries, []\n"
    )
    ledger_dir = tmp_path / "ledger"
    ledger_dir.mkdir()
    ledger = ledger_dir / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        'plugin "plugins.noop"\n'
        "2024-01-01 open Assets:Cash USD\n"
    )
    snapshot = load_snapshot(ledger, python_paths=[tmp_path])
    assert snapshot.diagnostics() == []


def test_plugin_next_to_ledger_imports_automatically(tmp_path):
    """A plugin module sitting next to the ledger file needs no flags."""
    (tmp_path / "local_plugin.py").write_text(
        "__plugins__ = ('noop',)\n\n\ndef noop(entries, options_map):\n    return entries, []\n"
    )
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        'plugin "local_plugin"\n'
        "2024-01-01 open Assets:Cash USD\n"
    )
    snapshot = load_snapshot(ledger)
    assert snapshot.diagnostics() == []


def test_missing_plugin_is_a_plugin_load_error(tmp_path):
    """A plugin that can't import is skipped, entries still load, and the
    diagnostic is tagged so the UI can banner it — clean message up front,
    Beancount's traceback kept in detail."""
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        'plugin "no_such_pkg.my_plugin"\n'
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Equity:Opening USD\n"
        '2024-01-02 * "x"\n'
        "  Assets:Cash 100 USD\n"
        "  Equity:Opening -100 USD\n"
    )
    snapshot = load_snapshot(ledger)
    assert len(snapshot.transactions) == 1
    (diag,) = snapshot.diagnostics()
    assert diag.kind == "PluginLoadError"
    assert 'Plugin "no_such_pkg.my_plugin"' in diag.message
    assert "--python-path" in diag.message
    assert "Traceback" not in diag.message
    assert diag.detail is not None and "ModuleNotFoundError" in diag.detail


def test_holdings_multi(multi):
    # Lots after the 2024-05-01 sale: 6 ACME {100 USD} + 5 ACME {120 USD};
    # price 145 USD and USD/ILS 3.70 on 2024-05-02.
    report = holdings(multi, as_of=date(2024, 5, 2), currency="ILS")
    (row,) = report["rows"]
    assert row["account"] == "Assets:Investments:Brokerage"
    assert row["commodity"] == "ACME"
    assert Decimal(row["units"]) == Decimal(11)
    assert row["cost_currency"] == "USD"
    assert Decimal(row["average_cost"]) == Decimal("109.090909")  # 1200 / 11
    assert Decimal(row["price"]) == Decimal(145)
    assert row["price_date"] == "2024-05-02"
    assert Decimal(row["cost_basis"]) == Decimal("4440")  # 1200 USD * 3.70
    assert Decimal(row["market_value"]) == Decimal("5901.5")  # 11 * 145 * 3.70
    assert Decimal(row["gain"]) == Decimal("1461.5")
    assert Decimal(row["gain_percent"]) == Decimal("32.92")
    assert [(lot["units"], lot["cost_per_unit"]) for lot in row["lots"]] == [
        ("6", "100"),
        ("5", "120"),
    ]
    assert Decimal(report["totals"]["market_value"]) == Decimal("5901.5")
    assert report["totals"]["incomplete"] is False


def test_holdings_as_of_excludes_future(multi):
    # Before the sale: 15 ACME, cost 1600 USD, price 130 USD on 2024-03-15.
    report = holdings(multi, as_of=date(2024, 3, 15), currency="USD")
    (row,) = report["rows"]
    assert Decimal(row["units"]) == Decimal(15)
    assert Decimal(row["cost_basis"]) == Decimal(1600)
    assert Decimal(row["market_value"]) == Decimal(1950)
    assert Decimal(row["gain"]) == Decimal(350)


def test_holdings_missing_price_is_null_not_zero(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Assets:Cash USD\n"
        '2024-01-02 * "Buy"\n'
        "  Assets:Brokerage  10 NOPRICE {50.00 USD}\n"
        "  Assets:Cash\n"
    )
    report = holdings(load_snapshot(ledger), as_of=date(2024, 1, 3), currency="USD")
    (row,) = report["rows"]
    assert Decimal(row["cost_basis"]) == Decimal(500)
    assert row["price"] is None
    assert row["market_value"] is None
    assert row["gain"] is None
    assert row["gain_percent"] is None
    assert report["totals"]["incomplete"] is True
    assert any(w["kind"] == "missing-price" for w in report["warnings"])


def test_holdings_empty(minimal):
    report = holdings(minimal, as_of=date(2024, 12, 31), currency="USD")
    assert report["rows"] == []
    assert Decimal(report["totals"]["market_value"]) == Decimal(0)


def test_zero_price_is_a_price_not_missing(tmp_path):
    # An expired option written down to 0 must value at 0, not warn as
    # missing and show as a residual.
    ledger = tmp_path / "zero.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Equity:Opening-Balances\n"
        '2024-01-02 * "Buy option"\n'
        "  Assets:Brokerage  10 OPT {5.00 USD}\n"
        "  Equity:Opening-Balances\n"
        "2024-05-24 price OPT 0 USD\n"
    )
    report = balance_sheet(
        load_snapshot(ledger), as_of=date(2024, 12, 31), mode="market",
        currency="USD", show_zero=True, show_closed=False,
    )
    assert report["warnings"] == []
    assert report["totals"]["incomplete"] is False
    assert Decimal(report["totals"]["assets"]) == 0


def test_costless_reduction_closes_lot(tmp_path):
    # An option expiring worthless is often booked as a reduction with a
    # zero price and no cost spec. It must close the remaining lot, not
    # leave a phantom 1-unit holding carrying its cost basis.
    ledger = tmp_path / "expiry.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Equity:Opening-Balances\n"
        "2024-01-01 open Income:Gains\n"
        '2024-01-01 * "Fund"\n'
        "  Assets:Cash  10000 USD\n"
        "  Equity:Opening-Balances\n"
        '2024-01-02 * "Buy"\n'
        "  Assets:Brokerage  4 OPT {10.00 USD}\n"
        "  Assets:Cash  -40 USD\n"
        '2024-01-03 * "Sell"\n'
        "  Assets:Brokerage  -3 OPT {10.00 USD} @ 12.00 USD\n"
        "  Assets:Cash  36 USD\n"
        "  Income:Gains  -6 USD\n"
        '2024-01-04 * "Expire"\n'
        "  Assets:Brokerage  -1 OPT @ 0 USD\n"
        "  Assets:Cash  0 USD\n"
        "2024-01-04 price OPT 0 USD\n"
    )
    snapshot = load_snapshot(ledger)
    report = holdings(snapshot, as_of=date(2024, 12, 31), currency="USD")
    assert report["rows"] == []
    assert Decimal(report["totals"]["cost_basis"]) == 0
    assert Decimal(report["totals"]["market_value"]) == 0
    # Cost-mode balance sheet carries no phantom cost either: cash only.
    sheet = balance_sheet(
        snapshot, as_of=date(2024, 12, 31), mode="cost", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert Decimal(sheet["totals"]["assets"]) == Decimal("9996")


def test_costless_reduction_consumes_lots_fifo(tmp_path):
    ledger = tmp_path / "fifo.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Equity:Opening-Balances\n"
        '2024-01-01 * "Fund"\n'
        "  Assets:Cash  10000 USD\n"
        "  Equity:Opening-Balances\n"
        '2024-01-02 * "Buy"\n'
        "  Assets:Brokerage  5 ACME {10.00 USD}\n"
        "  Assets:Cash  -50 USD\n"
        '2024-02-02 * "Buy more"\n'
        "  Assets:Brokerage  5 ACME {20.00 USD}\n"
        "  Assets:Cash  -100 USD\n"
        '2024-03-02 * "Write off"\n'
        "  Assets:Brokerage  -2 ACME @ 0 USD\n"
        "  Assets:Cash  0 USD\n"
        "2024-04-01 price ACME 25.00 USD\n"
    )
    report = holdings(
        load_snapshot(ledger), as_of=date(2024, 4, 2), currency="USD"
    )
    (row,) = report["rows"]
    assert Decimal(row["units"]) == Decimal(8)
    assert [(lot["units"], lot["cost_per_unit"]) for lot in row["lots"]] == [
        ("3", "10"),
        ("5", "20"),
    ]
    assert Decimal(row["cost_basis"]) == Decimal(130)
    assert Decimal(row["market_value"]) == Decimal(200)


def test_costless_spending_spends_cash_before_cost_lots(tmp_path):
    # Plain cash and cost lots of the same currency in one account:
    # spending the currency reduces the cash, not the lots.
    ledger = tmp_path / "cash.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        'option "operating_currency" "ILS"\n'
        "2024-01-01 open Assets:Wallet\n"
        "2024-01-01 open Equity:Opening-Balances\n"
        "2024-01-01 open Expenses:Food\n"
        '2024-01-01 * "Fund"\n'
        "  Assets:Wallet  100 USD\n"
        "  Equity:Opening-Balances\n"
        '2024-01-02 * "Buy dollars"\n'
        "  Assets:Wallet  10 USD {3.00 ILS}\n"
        "  Equity:Opening-Balances  -30 ILS\n"
        '2024-01-03 * "Spend"\n'
        "  Assets:Wallet  -50 USD\n"
        "  Expenses:Food  50 USD\n"
    )
    snapshot = load_snapshot(ledger)
    positions = aggregate_positions(snapshot.transactions)["Assets:Wallet"]
    assert positions[("USD", None, None)] == Decimal(50)
    assert positions[("USD", Decimal("3.00"), "ILS")] == Decimal(10)


def test_holdings_total_gain_only_over_valued_rows(tmp_path):
    # An unpriced row's cost must not drag the total gain down: gain is
    # computed only over rows where both cost and market value exist.
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Assets:Cash USD\n"
        '2024-01-02 * "Buy"\n'
        "  Assets:Brokerage  10 AAA {10.00 USD}\n"
        "  Assets:Brokerage  10 BBB {10.00 USD}\n"
        "  Assets:Cash\n"
        "2024-01-03 price AAA 15.00 USD\n"
    )
    report = holdings(load_snapshot(ledger), as_of=date(2024, 1, 4), currency="USD")
    totals = report["totals"]
    assert Decimal(totals["cost_basis"]) == Decimal(200)
    assert Decimal(totals["market_value"]) == Decimal(150)
    assert Decimal(totals["gain"]) == Decimal(50)
    assert Decimal(totals["gain_percent"]) == Decimal(50)
    assert totals["incomplete"] is True


def test_holdings_total_gain_null_when_nothing_valued(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Assets:Cash USD\n"
        '2024-01-02 * "Buy"\n'
        "  Assets:Brokerage  10 BBB {10.00 USD}\n"
        "  Assets:Cash\n"
    )
    report = holdings(load_snapshot(ledger), as_of=date(2024, 1, 3), currency="USD")
    assert report["totals"]["gain"] is None
    assert report["totals"]["gain_percent"] is None
    assert report["totals"]["incomplete"] is True


def test_same_date_duplicate_price_last_directive_wins(tmp_path):
    # A same-day price correction: the last directive wins, not the max.
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Assets:Cash USD\n"
        '2024-01-02 * "Buy"\n'
        "  Assets:Brokerage  10 ACME {10.00 USD}\n"
        "  Assets:Cash\n"
        "2024-06-01 price ACME 99.00 USD\n"
        "2024-06-01 price ACME 12.00 USD\n"
    )
    snapshot = load_snapshot(ledger)
    report = holdings(snapshot, as_of=date(2024, 6, 2), currency="USD")
    (row,) = report["rows"]
    assert Decimal(row["price"]) == Decimal(12)
    assert Decimal(row["market_value"]) == Decimal(120)


def test_cross_rate_tie_prefers_freshest_legs(tmp_path):
    # Two equally short paths ACME->EUR: via AAA priced in 2020 (rate 1)
    # and via ZZZ priced in 2024 (rate 100). The fresh cross must win
    # over the alphabetically earlier stale one.
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "EUR"\n'
        "2020-01-01 open Assets:Brokerage\n"
        "2020-01-01 open Equity:Opening-Balances\n"
        '2020-01-02 * "Buy"\n'
        "  Assets:Brokerage  1 ACME {1.00 EUR}\n"
        "  Equity:Opening-Balances\n"
        "2020-06-01 price ACME 1.00 AAA\n"
        "2020-06-01 price AAA 1.00 EUR\n"
        "2024-06-01 price ACME 10.00 ZZZ\n"
        "2024-06-01 price ZZZ 10.00 EUR\n"
    )
    snapshot = load_snapshot(ledger)
    found = snapshot.prices.rate("ACME", "EUR", date(2024, 12, 31))
    assert found is not None
    rate, _oldest, path = found
    assert path == ["ACME", "ZZZ", "EUR"]
    assert rate == Decimal(100)


def test_inverse_conversion_reported_as_info(tmp_path):
    # Only EUR->USD is priced; converting USD cash to EUR uses the
    # inverse, which is not direct and must be reported as info.
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "EUR"\n'
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Equity:Opening-Balances\n"
        '2024-01-02 * "Fund"\n'
        "  Assets:Cash  100 USD\n"
        "  Equity:Opening-Balances\n"
        "2024-01-03 price EUR 1.25 USD\n"
    )
    report = balance_sheet(
        load_snapshot(ledger), as_of=date(2024, 12, 31), mode="market",
        currency="EUR", show_zero=False, show_closed=False,
    )
    assert Decimal(report["totals"]["assets"]) == Decimal(80)
    (info,) = [w for w in report["warnings"] if w["severity"] == "info"]
    assert "inverse" in info["message"]
    assert not any(w["severity"] == "warning" for w in report["warnings"])


def test_missing_price_warning_names_account(multi):
    report = balance_sheet(
        multi, as_of=date(2024, 2, 15), mode="market", currency="ILS",
        show_zero=False, show_closed=False,
    )
    missing = [w for w in report["warnings"] if w["kind"] == "missing-price"]
    assert missing
    assert all(w["account"] for w in missing)
    assert any("Assets:Investments:Brokerage" in w["message"] for w in missing)


def test_balance_sheet_net_worth_total(minimal):
    report = balance_sheet(
        minimal, as_of=date(2024, 12, 31), mode="market", currency="USD",
        show_zero=False, show_closed=False,
    )
    # Assets 13500 - liabilities 204.50, supplied decimal-exact.
    assert Decimal(report["totals"]["net_worth"]) == Decimal("13295.5")
    units = balance_sheet(
        minimal, as_of=date(2024, 12, 31), mode="units", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert units["totals"]["net_worth"] is None


def test_dec_str_exact_and_no_negative_zero():
    from fiboard.core import dec_str

    assert dec_str(Decimal("-0.00")) == "0"
    assert dec_str(Decimal("0.000")) == "0"
    big = Decimal("123456789012345678901234567890.123")
    assert dec_str(big) == "123456789012345678901234567890.123"
    assert dec_str(Decimal("1.500")) == "1.5"


def test_round6_huge_value_does_not_crash():
    from fiboard.core import _round6

    assert _round6(Decimal("1E+30")) == "1000000000000000000000000000000"
    assert _round6(Decimal("1.1234567")) == "1.123457"


def test_cost_bearing_reduction_consumes_costless_balance():
    # Symmetry with cost-less reductions: +10 cost-less then -10 at a
    # cost nets to zero, not +10 / -10 standing side by side. (A valid
    # Beancount ledger cannot book this; robustness for plugin entries.)
    from fiboard.core import LotBook

    book = LotBook()
    book.add("Assets:X", "ACME", Decimal(10), on=date(2024, 1, 1))
    book.add(
        "Assets:X", "ACME", Decimal(-10),
        cost_number=Decimal(5), cost_currency="USD", on=date(2024, 1, 2),
    )
    assert book.positions() == {}


def test_cost_bearing_reduction_closes_matching_lot_before_cash():
    # A specified-cost sale still closes its lot, leaving plain cash.
    from fiboard.core import LotBook

    book = LotBook()
    book.add("Assets:X", "USD", Decimal(10), on=date(2024, 1, 1))
    book.add(
        "Assets:X", "USD", Decimal(10),
        cost_number=Decimal("0.9"), cost_currency="EUR", on=date(2024, 1, 2),
    )
    book.add(
        "Assets:X", "USD", Decimal(-10),
        cost_number=Decimal("0.9"), cost_currency="EUR", on=date(2024, 1, 3),
    )
    assert book.positions() == {("Assets:X", "USD", None, None): Decimal(10)}


CUSTOM_ROOTS_LEDGER = """\
option "name_assets" "Actifs"
option "name_liabilities" "Passifs"
option "name_equity" "Capital"
option "name_income" "Revenus"
option "name_expenses" "Depenses"
option "operating_currency" "USD"
2024-01-01 open Actifs:Cash USD
2024-01-01 open Actifs:Broker
2024-01-01 open Passifs:Card USD
2024-01-01 open Capital:Opening USD
2024-01-01 open Revenus:Salary USD
2024-01-01 open Depenses:Food USD
2024-01-02 * "Opening"
  Actifs:Cash 1000 USD
  Capital:Opening -1000 USD
2024-01-03 * "Salary"
  Actifs:Cash 500 USD
  Revenus:Salary -500 USD
2024-01-04 * "Groceries"
  Depenses:Food 100 USD
  Actifs:Cash -100 USD
2024-01-05 * "Buy"
  Actifs:Broker 10 ACME {10 USD}
  Actifs:Cash -100 USD
2024-01-06 * "Card purchase"
  Depenses:Food 30 USD
  Passifs:Card -30 USD
2024-01-31 price ACME 15 USD
"""


def test_custom_account_roots_reports(tmp_path):
    from fiboard.core import commodities

    ledger = tmp_path / "main.beancount"
    ledger.write_text(CUSTOM_ROOTS_LEDGER)
    snapshot = load_snapshot(ledger)
    assert snapshot.diagnostics() == []
    assert snapshot.roots.as_dict() == {
        "assets": "Actifs",
        "liabilities": "Passifs",
        "equity": "Capital",
        "income": "Revenus",
        "expenses": "Depenses",
    }

    sheet = balance_sheet(
        snapshot, as_of=date(2024, 1, 31), mode="market", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert [s["account"] for s in sheet["sections"]] == [
        "Actifs", "Passifs", "Capital",
    ]
    # Cash 1300 + ACME at market 150; card 30; opening 1000.
    assert Decimal(sheet["totals"]["assets"]) == Decimal("1450")
    assert Decimal(sheet["totals"]["liabilities"]) == Decimal("30")
    assert Decimal(sheet["totals"]["equity"]) == Decimal("1000")
    assert Decimal(sheet["totals"]["net_income"]) == Decimal("370")
    assert Decimal(sheet["totals"]["net_worth"]) == Decimal("1420")
    assert sheet["totals"]["incomplete"] is False
    # Credit roots display negated: Passifs section total is +30.
    passifs = sheet["sections"][1]
    assert Decimal(passifs["total"]) == Decimal("30")

    statement = income_statement(
        snapshot, date_from=date(2024, 1, 1), date_to=date(2024, 1, 31),
        mode="market", currency="USD", show_zero=False, show_closed=False,
    )
    assert [s["account"] for s in statement["sections"]] == ["Revenus", "Depenses"]
    assert Decimal(statement["totals"]["income"]) == Decimal("500")
    assert Decimal(statement["totals"]["expenses"]) == Decimal("130")
    assert Decimal(statement["totals"]["net"]) == Decimal("370")

    held = holdings(snapshot, as_of=date(2024, 1, 31), currency="USD")
    assert [row["account"] for row in held["rows"]] == ["Actifs:Broker"]
    assert Decimal(held["rows"][0]["gain"]) == Decimal("50")

    acme = next(
        c for c in commodities(snapshot)["commodities"] if c["commodity"] == "ACME"
    )
    assert "held_units" not in acme  # catalog only, no positions


def _snapshot(tmp_path, body, name="main.beancount"):
    ledger = tmp_path / name
    ledger.write_text(body)
    return load_snapshot(ledger)


GIFT_LEDGER = """\
option "operating_currency" "USD"
2024-01-01 open Assets:Broker
2024-01-01 open Assets:Cash USD
2024-01-01 open Equity:Opening USD
2024-01-02 * "Gift"
  Assets:Broker 10 ACME @ 15 USD
  Equity:Opening -150 USD
2024-01-31 price ACME 15 USD
"""


def test_costless_security_warns_but_calculation_unchanged(tmp_path):
    snapshot = _snapshot(tmp_path, GIFT_LEDGER)
    (diag,) = snapshot.diagnostics()
    assert diag.severity == "warning"
    assert diag.kind == "missing-cost-basis"
    assert diag.message == (
        "10 ACME in Assets:Broker has no recorded cost basis; "
        "cost/book values assume market value. "
        "Add a {cost} to the booking if the cost is known."
    )

    # The assumption is warned about, not changed: cost mode still
    # values the position at market, complete, and Holdings still
    # omits the cost-less position.
    cost = balance_sheet(
        snapshot, as_of=date(2024, 1, 31), mode="cost", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert Decimal(cost["totals"]["assets"]) == Decimal("150")
    assert cost["totals"]["incomplete"] is False
    assert [w["kind"] for w in cost["warnings"]] == ["missing-cost-basis"]
    assert cost["warnings"][0]["severity"] == "warning"
    assert cost["warnings"][0]["account"] == "Assets:Broker"

    market = balance_sheet(
        snapshot, as_of=date(2024, 1, 31), mode="market", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert Decimal(market["totals"]["assets"]) == Decimal("150")
    assert market["warnings"] == []

    held = holdings(snapshot, as_of=date(2024, 1, 31), currency="USD")
    assert held["rows"] == []


def test_costless_cash_and_costed_lots_do_not_warn(tmp_path):
    snapshot = _snapshot(
        tmp_path,
        """\
option "operating_currency" "USD"
option "operating_currency" "EUR"
2024-01-01 open Assets:Cash USD
2024-01-01 open Assets:Euro EUR
2024-01-01 open Assets:Broker
2024-01-01 open Equity:Opening USD
2024-01-02 * "Opening"
  Assets:Cash 100 USD
  Assets:Euro 50 EUR @ 1.1 USD
  Assets:Broker 10 ACME {10 USD}
  Assets:Broker 5 BETA {0 USD}
  Equity:Opening -255 USD
2024-01-31 price ACME 15 USD
2024-01-31 price BETA 20 USD
2024-01-31 price EUR 1.1 USD
""",
    )
    # Operating-currency cash is face value; an explicit {0 USD} cost
    # asserts zero basis. Neither warns.
    assert snapshot.diagnostics() == []


def test_costless_iso_currency_cash_does_not_warn(tmp_path):
    # EUR/CHF are not operating currencies here, but they are ISO 4217
    # currencies: a cost-less balance is plain cash (or margin debt),
    # not a position with an unknown cost basis.
    snapshot = _snapshot(
        tmp_path,
        """\
option "operating_currency" "USD"
2024-01-01 open Assets:Euro EUR
2024-01-01 open Liabilities:Margin CHF
2024-01-01 open Equity:Opening USD
2024-01-02 * "Opening"
  Assets:Euro 50 EUR @ 1.1 USD
  Liabilities:Margin -20 CHF @ 1.15 USD
  Equity:Opening -32 USD
2024-01-31 price EUR 1.1 USD
2024-01-31 price CHF 1.15 USD
""",
    )
    assert snapshot.diagnostics() == []
    cost = balance_sheet(
        snapshot, as_of=date(2024, 1, 31), mode="cost", currency="USD",
        show_zero=False, show_closed=False,
    )
    assert cost["warnings"] == []
    assert Decimal(cost["totals"]["assets"]) == Decimal("55")
    assert Decimal(cost["totals"]["liabilities"]) == Decimal("23")


def test_costless_commodity_metadata_overrides_iso(tmp_path):
    # COP is an ISO code but declared a security (the stock), so it
    # warns; USDT and HRK are not current ISO codes but declared
    # currencies, so they do not; XAU is an ISO code for gold, a
    # commodity, so it warns. A security declaration beats a
    # conflicting currency one (TRY).
    snapshot = _snapshot(
        tmp_path,
        """\
option "operating_currency" "USD"
2024-01-01 commodity COP
  type: "security"
2024-01-01 commodity USDT
  type: "currency"
2024-01-01 commodity HRK
  asset-class: "cash"
2024-01-01 commodity TRY
  type: "currency"
  asset-class: "stock"
2024-01-01 open Assets:Broker
2024-01-01 open Assets:Cash USD
2024-01-01 open Equity:Opening USD
2024-01-02 * "Opening"
  Assets:Broker 10 COP @ 5 USD
  Assets:Broker 100 USDT @ 1 USD
  Assets:Broker 70 HRK @ 0.15 USD
  Assets:Broker 2 XAU @ 2000 USD
  Assets:Broker 30 TRY @ 0.03 USD
  Equity:Opening -4161.4 USD
2024-01-31 price COP 5 USD
2024-01-31 price USDT 1 USD
2024-01-31 price HRK 0.15 USD
2024-01-31 price XAU 2000 USD
2024-01-31 price TRY 0.03 USD
""",
    )
    messages = [d.message for d in snapshot.diagnostics()]
    assert [m.split(" ")[1] for m in messages] == ["COP", "TRY", "XAU"]


def test_costless_position_closed_or_netted(tmp_path):
    closed = _snapshot(
        tmp_path,
        GIFT_LEDGER
        + """\
2024-02-01 * "Sell"
  Assets:Broker -10 ACME @ 15 USD
  Assets:Cash 150 USD
""",
        name="closed.beancount",
    )
    assert closed.diagnostics() == []

    partial = _snapshot(
        tmp_path,
        GIFT_LEDGER
        + """\
2024-02-01 * "Sell some"
  Assets:Broker -4 ACME @ 15 USD
  Assets:Cash 60 USD
""",
        name="partial.beancount",
    )
    (diag,) = partial.diagnostics()
    assert diag.message.startswith("6 ACME in Assets:Broker ")

    # A cost-less reduction closing a cost lot leaves nothing to warn.
    expired = _snapshot(
        tmp_path,
        """\
option "operating_currency" "USD"
2024-01-01 open Assets:Broker
2024-01-01 open Assets:Cash USD
2024-01-02 * "Buy"
  Assets:Broker 10 ACME {10 USD}
  Assets:Cash -100 USD
2024-02-01 * "Expiry"
  Assets:Broker -10 ACME @ 0 USD
""",
        name="expired.beancount",
    )
    assert expired.diagnostics() == []


def test_costless_short_and_liability_warn(tmp_path):
    snapshot = _snapshot(
        tmp_path,
        """\
option "operating_currency" "USD"
2024-01-01 open Assets:Broker
2024-01-01 open Assets:Cash USD
2024-01-01 open Liabilities:Loan
2024-01-01 open Equity:Opening
2024-01-02 * "Short"
  Assets:Broker -10 ACME @ 15 USD
  Assets:Cash 150 USD
2024-01-03 * "Borrowed shares"
  Equity:Opening 5 BETA
  Liabilities:Loan -5 BETA
2024-01-31 price ACME 15 USD
2024-01-31 price BETA 20 USD
""",
    )
    messages = [d.message for d in snapshot.diagnostics()]
    assert messages == [
        "-10 ACME in Assets:Broker has no recorded cost basis; "
        "cost/book values assume market value. "
        "Add a {cost} to the booking if the cost is known.",
        "-5 BETA in Liabilities:Loan has no recorded cost basis; "
        "cost/book values assume market value. "
        "Add a {cost} to the booking if the cost is known.",
    ]


def test_costless_security_custom_roots_warn(tmp_path):
    snapshot = _snapshot(
        tmp_path,
        """\
option "name_assets" "Actifs"
option "name_equity" "Capital"
option "operating_currency" "USD"
2024-01-01 open Actifs:Broker
2024-01-01 open Capital:Opening USD
2024-01-02 * "Gift"
  Actifs:Broker 10 ACME @ 15 USD
  Capital:Opening -150 USD
2024-01-31 price ACME 15 USD
""",
    )
    (diag,) = snapshot.diagnostics()
    assert diag.kind == "missing-cost-basis"
    assert "10 ACME in Actifs:Broker " in diag.message


def _tree_accounts(sections):
    found = set()
    for node in sections:
        found.add(node["account"])
        found |= _tree_accounts(node["children"])
    return found


_FLAG_LEDGER = """
option "operating_currency" "USD"
2020-01-01 open Assets:Cash USD
2020-01-01 open Assets:Old USD
2020-01-01 open Assets:Empty USD
2020-01-01 open Assets:ClosedRich USD
2020-01-01 open Assets:ClosedInWindow USD
2024-06-01 open Assets:New USD
2025-06-01 open Assets:Future USD
2020-01-01 open Equity:Opening USD
2020-01-01 open Expenses:Food USD
2020-01-01 open Expenses:OldSub USD
2020-01-01 open Expenses:EmptySub USD
2024-06-01 open Expenses:NewSub USD
2025-06-01 open Expenses:FutureSub USD
2021-01-01 close Assets:Old
2021-01-01 close Expenses:OldSub
2024-06-01 close Assets:ClosedInWindow
2024-06-01 close Assets:ClosedRich
2020-02-01 * "Opening"
  Assets:Cash 100 USD
  Equity:Opening -100 USD
2020-02-01 * "Rich"
  Assets:ClosedRich 50 USD
  Equity:Opening -50 USD
2024-03-01 * "Groceries"
  Expenses:Food 10 USD
  Assets:Cash -10 USD
"""


@pytest.mark.parametrize(
    ("show_zero", "show_closed"),
    [(False, False), (True, False), (False, True), (True, True)],
)
def test_show_zero_show_closed_matrix_balance(tmp_path, show_zero, show_closed):
    ledger = tmp_path / "main.beancount"
    ledger.write_text(_FLAG_LEDGER)
    report = balance_sheet(
        load_snapshot(ledger), as_of=date(2024, 12, 31), mode="market",
        currency="USD", show_zero=show_zero, show_closed=show_closed,
    )
    accounts = _tree_accounts(report["sections"])
    # Non-zero always shows, even closed.
    assert "Assets:Cash" in accounts
    assert "Assets:ClosedRich" in accounts
    # Closed zero (before or during the window): show_closed only,
    # independent of show_zero.
    assert ("Assets:Old" in accounts) is show_closed
    assert ("Assets:ClosedInWindow" in accounts) is show_closed
    # Open zero (opened before or during the window): show_zero only.
    assert ("Assets:Empty" in accounts) is show_zero
    assert ("Assets:New" in accounts) is show_zero
    # Opened after as_of: never.
    assert "Assets:Future" not in accounts


@pytest.mark.parametrize(
    ("show_zero", "show_closed"),
    [(False, False), (True, False), (False, True), (True, True)],
)
def test_show_zero_show_closed_matrix_income(tmp_path, show_zero, show_closed):
    ledger = tmp_path / "main.beancount"
    ledger.write_text(_FLAG_LEDGER)
    report = income_statement(
        load_snapshot(ledger), date_from=date(2024, 1, 1),
        date_to=date(2024, 12, 31), mode="market", currency="USD",
        show_zero=show_zero, show_closed=show_closed,
    )
    accounts = _tree_accounts(report["sections"])
    assert "Expenses:Food" in accounts
    # Closed before the period: show_closed opts into seeing it.
    assert ("Expenses:OldSub" in accounts) is show_closed
    assert ("Expenses:EmptySub" in accounts) is show_zero
    assert ("Expenses:NewSub" in accounts) is show_zero
    assert "Expenses:FutureSub" not in accounts


def test_show_closed_custom_roots(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        """
option "operating_currency" "USD"
option "name_assets" "Actifs"
option "name_liabilities" "Passifs"
option "name_equity" "Capital"
option "name_income" "Revenus"
option "name_expenses" "Depenses"
2020-01-01 open Actifs:Cash USD
2020-01-01 open Actifs:Vieux USD
2025-06-01 open Actifs:Futur USD
2020-01-01 open Capital:Opening USD
2021-01-01 close Actifs:Vieux
2020-02-01 * "Opening"
  Actifs:Cash 100 USD
  Capital:Opening -100 USD
"""
    )
    snapshot = load_snapshot(ledger)
    shown = balance_sheet(
        snapshot, as_of=date(2024, 12, 31), mode="market", currency="USD",
        show_zero=False, show_closed=True,
    )
    accounts = _tree_accounts(shown["sections"])
    assert "Actifs:Vieux" in accounts
    assert "Actifs:Futur" not in accounts
    hidden = balance_sheet(
        snapshot, as_of=date(2024, 12, 31), mode="market", currency="USD",
        show_zero=True, show_closed=False,
    )
    assert "Actifs:Vieux" not in _tree_accounts(hidden["sections"])
