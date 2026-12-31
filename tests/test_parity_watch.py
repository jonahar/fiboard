"""Parity-diff against bean-query and file-watch behavior."""

import csv
import io
import shutil
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from fiboard.core import aggregate_positions, balance_sheet, holdings, load_snapshot
from fiboard.service import LedgerService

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


def _write_ledger(tmp_path, text=None):
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        text
        or (
            'option "operating_currency" "USD"\n'
            "2024-01-01 open Assets:Cash USD\n"
            "2024-01-01 open Equity:Opening USD\n"
            '2024-01-02 * "Open"\n'
            "  Assets:Cash 10 USD\n"
            "  Equity:Opening -10 USD\n"
        )
    )
    return ledger


def test_config_created_and_deleted_marks_stale(tmp_path):
    service = LedgerService(_write_ledger(tmp_path))
    assert service.is_stale() is False
    assert service.status()["settings"]["default_page"] == "dashboard"

    config = tmp_path / "fiboard.toml"
    config.write_text('default_page = "journal"\n')
    assert service.is_stale() is True
    service.reload()
    assert service.is_stale() is False
    assert service.status()["settings"]["default_page"] == "journal"
    assert service.status()["config_file"] == str(config)

    config.unlink()
    assert service.is_stale() is True
    service.reload()
    assert service.is_stale() is False
    assert service.status()["settings"]["default_page"] == "dashboard"


def test_option_only_include_marks_stale_and_changes_snapshot(tmp_path):
    (tmp_path / "opts.beancount").write_text(
        'option "operating_currency" "EUR"\n'
    )
    ledger = _write_ledger(
        tmp_path,
        'include "opts.beancount"\n'
        "2024-01-01 open Assets:Cash EUR\n"
        "2024-01-01 open Equity:Opening EUR\n"
        '2024-01-02 * "Open"\n'
        "  Assets:Cash 10 EUR\n"
        "  Equity:Opening -10 EUR\n",
    )
    service = LedgerService(ledger)
    assert service.status()["default_currency"] == "EUR"
    first_id = service.snapshot.snapshot_id

    (tmp_path / "opts.beancount").write_text(
        'option "operating_currency" "USD"\n'
    )
    assert service.is_stale() is True
    service.reload()
    assert service.is_stale() is False
    assert service.snapshot.snapshot_id != first_id
    assert service.status()["default_currency"] == "USD"


def test_plugin_edit_marks_stale_and_reload_picks_it_up(tmp_path):
    plugin = tmp_path / "watchplugin.py"
    plugin.write_text(
        "def transform(entries, options_map):\n"
        "    return [\n"
        "        e._replace(narration='v1') if hasattr(e, 'narration') else e\n"
        "        for e in entries\n"
        "    ], []\n"
        "__plugins__ = ['transform']\n"
    )
    ledger = _write_ledger(
        tmp_path,
        'option "operating_currency" "USD"\n'
        'plugin "watchplugin"\n'
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Equity:Opening USD\n"
        '2024-01-02 * "Open"\n'
        "  Assets:Cash 10 USD\n"
        "  Equity:Opening -10 USD\n",
    )
    service = LedgerService(ledger)
    assert service.snapshot.transactions[0].narration == "v1"
    first_id = service.snapshot.snapshot_id

    plugin.write_text(plugin.read_text().replace("'v1'", "'v2'"))
    assert service.is_stale() is True
    service.reload()
    assert service.is_stale() is False
    assert service.snapshot.snapshot_id != first_id
    assert service.snapshot.transactions[0].narration == "v2"


def test_plugin_created_after_failed_import_marks_stale(tmp_path):
    ledger = _write_ledger(
        tmp_path,
        'option "operating_currency" "USD"\n'
        'plugin "lateplugin"\n'
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Equity:Opening USD\n"
        '2024-01-02 * "Open"\n'
        "  Assets:Cash 10 USD\n"
        "  Equity:Opening -10 USD\n",
    )
    service = LedgerService(ledger)
    assert any(d.kind == "PluginLoadError" for d in service.diagnostics())
    assert service.is_stale() is False

    (tmp_path / "lateplugin.py").write_text("__plugins__ = []\n")
    assert service.is_stale() is True
    service.reload()
    assert service.diagnostics() == []


def test_failed_reload_keeps_previous_pair(tmp_path):
    ledger = _write_ledger(tmp_path)
    (tmp_path / "fiboard.toml").write_text('default_page = "journal"\n')
    service = LedgerService(ledger)
    snapshot_before, config_before = service.current()
    status_before = service.status()

    ledger.unlink()
    ledger.mkdir()
    try:
        service.reload()
        raise AssertionError("reload should have raised")
    except OSError:
        pass
    # Previous pair intact and still serving consistently.
    assert service.current() == (snapshot_before, config_before)
    assert service.status()["snapshot_id"] == status_before["snapshot_id"]
    assert service.status()["settings"]["default_page"] == "journal"

    ledger.rmdir()
    _write_ledger(tmp_path)
    service.reload()
    assert service.status()["transaction_count"] == 1


def test_reload_with_load_errors_swaps_and_surfaces_diagnostics(tmp_path):
    ledger = _write_ledger(tmp_path)
    service = LedgerService(ledger)
    first_id = service.snapshot.snapshot_id
    with ledger.open("a") as handle:
        handle.write(
            '\n2024-01-03 * "Unbalanced"\n'
            "  Assets:Cash 5 USD\n"
            "  Equity:Opening -4 USD\n"
        )
    service.reload()
    assert service.snapshot.snapshot_id != first_id
    assert service.status()["diagnostics_count"] > 0
    assert service.diagnostics()


def test_current_pair_is_consistent_across_reload(tmp_path):
    ledger = _write_ledger(tmp_path)
    service = LedgerService(ledger)
    snapshot_before, config_before = service.current()
    with ledger.open("a") as handle:
        handle.write("\n; comment\n")
    service.reload()
    # The captured pair still describes the old state as a unit.
    assert snapshot_before.snapshot_id != service.snapshot.snapshot_id
    assert config_before is not service.config
    snapshot_after, _ = service.current()
    assert snapshot_after is service.snapshot
    assert service.status()["snapshot_id"] == snapshot_after.snapshot_id
