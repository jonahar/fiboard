from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fiboard.app import create_app
from fiboard.config import WidgetConfig, WidgetGroup, load_config
from fiboard.core import load_snapshot
from fiboard.dashboard import account_matches, dashboard, make_buckets
from fiboard.service import LedgerService

FIXTURES = Path(__file__).parent.parent / "fixtures"
AS_OF = date(2024, 3, 31)


@pytest.fixture(scope="module")
def snap():
    return load_snapshot(FIXTURES / "dashboard.beancount")


def run(snap, widgets, **kwargs):
    return dashboard(
        snap,
        widgets,
        nw_period=kwargs.pop("nw_period", "all"),
        nw_granularity=kwargs.pop("nw_granularity", "monthly"),
        ie_period=kwargs.pop("ie_period", "all"),
        ie_granularity=kwargs.pop("ie_granularity", "monthly"),
        currency="USD",
        as_of=AS_OF,
        **kwargs,
    )


def rows_by_label(widget):
    return {row["label"]: Decimal(row["amount"]) for row in widget["rows"]}


def test_snapshot_metadata(snap):
    assert snap.account_meta["Assets:Bank:Checking"]["location"] == "Domestic"
    assert snap.account_meta["Assets:Broker:Main"] == {"location": "Abroad"}
    assert snap.commodity_meta["ACME"]["category"] == "Equities"
    assert "Assets:Wallet" not in snap.account_meta


def test_overview_net_worth_market_vs_book(snap):
    overview = run(snap, [])["overview"]
    points = overview["net_worth"]
    assert [p["label"] for p in points] == ["Jan 2024", "Feb 2024", "Mar 2024"]
    assert Decimal(points[-1]["market"]) == Decimal("16920")
    assert Decimal(points[-1]["book"]) == Decimal("16620")
    assert Decimal(points[0]["market"]) == Decimal("12260")
    assert all(not p["incomplete"] for p in points)
    # Gain is supplied decimal-exact: 16920 - 16620.
    assert Decimal(points[-1]["gain"]) == Decimal("300")


def test_overview_income_expenses_buckets(snap):
    buckets = run(snap, [])["overview"]["income_expenses"]
    assert [(b["income"], b["expenses"]) for b in buckets] == [
        ("0", "0"),
        ("3000", "1200"),
        ("3000", "300"),
    ]


def test_allocation_metadata_fallback_chain(snap):
    widget = WidgetConfig(
        type="allocation",
        title="Category",
        group_by=["account-metadata:category", "commodity-metadata:category"],
        default_label="Uncategorized",
    )
    result = run(snap, [widget])["widgets"][0]
    # Checking: account metadata. Sweep: USD commodity metadata.
    # ACME/BNDX: commodity metadata. Wallet EUR: neither -> default.
    assert rows_by_label(result) == {
        "Cash": Decimal("14700"),
        "Equities": Decimal("1300"),
        "Bonds": Decimal("1000"),
        "Uncategorized": Decimal("120"),
    }
    assert Decimal(result["total"]) == Decimal("17120")
    cash = next(r for r in result["rows"] if r["label"] == "Cash")
    assert Decimal(cash["percent"]) == Decimal("85.86")


def test_allocation_location_default_label(snap):
    widget = WidgetConfig(
        type="allocation",
        title="Location",
        group_by=["account-metadata:location"],
        default_label="Unspecified",
    )
    result = run(snap, [widget])["widgets"][0]
    assert rows_by_label(result) == {
        "Domestic": Decimal("13700"),
        "Abroad": Decimal("2300"),
        "Unspecified": Decimal("1120"),
    }


def test_labels_mapping(snap):
    widget = WidgetConfig(
        type="allocation",
        title="Risk",
        group_by=["account-metadata:risk", "commodity-metadata:risk"],
        labels={"true": "Exposed", "false": "Not Exposed"},
        default_label="Not Exposed",
    )
    result = run(snap, [widget])["widgets"][0]
    assert rows_by_label(result) == {
        "Exposed": Decimal("1300"),
        "Not Exposed": Decimal("15820"),
    }


def test_explicit_groups_and_other(snap):
    widget = WidgetConfig(
        type="allocation",
        title="Groups",
        groups=[
            WidgetGroup("Bank", ["Assets:Bank"]),
            WidgetGroup("Broker", ["Assets:Broker:*"]),
        ],
    )
    result = run(snap, [widget])["widgets"][0]
    assert rows_by_label(result) == {
        "Bank": Decimal("13700"),
        "Broker": Decimal("3300"),
        "Other": Decimal("120"),
    }


def test_table_filter_group_with_filter_by(snap):
    widget = WidgetConfig(
        type="table",
        title="Cash",
        group_by=["account"],
        filter_by=["account-metadata:category", "commodity-metadata:category"],
        filter_group="Cash",
    )
    result = run(snap, [widget])["widgets"][0]
    assert rows_by_label(result) == {
        "Assets:Bank:Checking": Decimal("13700"),
        "Assets:Broker:Sweep": Decimal("1000"),
    }
    assert Decimal(result["total"]) == Decimal("14700")


def test_table_absolute_value_and_top_limit(snap):
    liab = WidgetConfig(
        type="table",
        title="Liabilities",
        accounts=["Liabilities"],
        group_by=["account"],
        value="absolute",
    )
    top = WidgetConfig(
        type="top",
        title="Top categories",
        group_by=["account-metadata:category", "commodity-metadata:category"],
        default_label="Uncategorized",
        limit=2,
    )
    results = run(snap, [liab, top])["widgets"]
    assert rows_by_label(results[0]) == {"Liabilities:Card": Decimal("200")}
    assert [r["label"] for r in results[1]["rows"]] == ["Cash", "Equities"]
    # Total still covers all groups, not just the shown rows.
    assert Decimal(results[1]["total"]) == Decimal("17120")


def test_series_balance_and_bars_flow(snap):
    series = WidgetConfig(
        type="series",
        title="Assets vs liabilities",
        accounts=["Assets", "Liabilities"],
        group_by=["account:1"],
        range="all",
    )
    bars = WidgetConfig(
        type="bars",
        title="Expenses",
        accounts=["Expenses"],
        group_by=["account:2"],
        range="all",
    )
    results = run(snap, [series, bars])["widgets"]
    by_label = {s["label"]: s["points"] for s in results[0]["series"]}
    assert Decimal(by_label["Assets"][-1]["value"]) == Decimal("17120")
    assert Decimal(by_label["Liabilities"][-1]["value"]) == Decimal("-200")
    feb = results[1]["buckets"][1]
    assert {v["label"]: Decimal(v["value"]) for v in feb["values"]} == {
        "Food": Decimal("200"),
        "Rent": Decimal("1000"),
    }


def test_account_patterns():
    assert account_matches("Assets:Bank", "Assets:Bank:Checking")
    assert account_matches("Assets:Bank", "Assets:Bank")
    assert not account_matches("Assets:Bank", "Assets:Banking")
    assert account_matches("Assets:Broker:*", "Assets:Broker:Main:Sub")
    assert account_matches("Assets:*:Checking", "Assets:Bank:Checking")
    assert not account_matches("Assets:*:Checking", "Assets:Bank:Sub:Checking")


def test_buckets_period_and_granularity():
    buckets = make_buckets("12m", "monthly", date(2026, 12, 21), None)
    assert len(buckets) == 12
    assert buckets[-1].end == date(2026, 12, 21)
    yearly = make_buckets("5y", "yearly", date(2026, 12, 21), None)
    assert len(yearly) == 5
    assert yearly[-1].label == "2026"


def test_overview_charts_have_independent_periods(snap):
    body = run(
        snap, [], nw_period="6m", ie_period="all", ie_granularity="yearly"
    )
    assert len(body["overview"]["net_worth"]) == 6
    assert [b["label"] for b in body["overview"]["income_expenses"]] == ["2024"]
    assert body["nw_period"] == "6m"
    assert body["ie_granularity"] == "yearly"


def test_overview_granularity_defaults(snap):
    # Net worth stays monthly over long periods; income vs expenses
    # falls back to yearly bars beyond 2y.
    body = run(
        snap, [], nw_period="5y", nw_granularity=None, ie_period="5y", ie_granularity=None
    )
    assert body["nw_granularity"] == "monthly"
    assert len(body["overview"]["net_worth"]) == 60
    assert body["ie_granularity"] == "yearly"
    # Calendar-aligned yearly buckets: Apr 2019..Mar 2024 spans 6 years.
    assert len(body["overview"]["income_expenses"]) == 6


def test_invalid_widget_config_is_diagnostic_and_error_card(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text((FIXTURES / "dashboard.beancount").read_text())
    (tmp_path / "fiboard.toml").write_text(
        """
        default_page = "dashboard"

        [[dashboard.widgets]]
        type = "allocation"
        title = "Broken"
        group_by = ["nonsense:thing"]
        bogus_field = 1

        [[dashboard.widgets]]
        type = "allocation"
        title = "Location"
        group_by = "account-metadata:location"
        default_label = "Unspecified"
        """
    )
    config = load_config(ledger)
    assert config.settings.default_page == "dashboard"
    assert len(config.errors) == 1
    assert "Broken" in config.errors[0]

    client = TestClient(create_app(LedgerService(ledger)))
    response = client.get(
        "/api/v1/dashboard",
        params={"nw_period": "all", "ie_period": "all", "as_of": "2024-03-31"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["widgets"][0]["error"]
    assert body["widgets"][0]["rows"] == []
    # The valid widget still computes.
    assert rows_by_label(body["widgets"][1])["Domestic"] == Decimal("13700")
    diagnostics = client.get("/api/v1/diagnostics").json()["diagnostics"]
    assert any(d["kind"] == "ConfigError" for d in diagnostics)


def test_dashboard_endpoint_defaults(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text((FIXTURES / "dashboard.beancount").read_text())
    client = TestClient(create_app(LedgerService(ledger)))
    body = client.get("/api/v1/dashboard", params={"as_of": "2024-03-31"}).json()
    assert body["nw_period"] == "5y"
    assert body["nw_granularity"] == "monthly"
    assert body["ie_period"] == "12m"
    assert body["ie_granularity"] == "monthly"
    assert body["currency"] == "USD"
    assert body["widgets"] == []
    assert len(body["overview"]["net_worth"]) == 60
    assert len(body["overview"]["income_expenses"]) == 12


def test_net_worth_book_excludes_expired_lot(tmp_path):
    # A worthless expiry booked without a cost spec must not leave its
    # cost basis in the book-value line.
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
        '2024-02-04 * "Expire"\n'
        "  Assets:Brokerage  -1 OPT @ 0 USD\n"
        "  Assets:Cash  0 USD\n"
        "2024-02-04 price OPT 0 USD\n"
    )
    overview = dashboard(
        load_snapshot(ledger),
        [],
        nw_period="all",
        nw_granularity="monthly",
        ie_period="all",
        ie_granularity="monthly",
        currency="USD",
        as_of=date(2024, 2, 29),
    )["overview"]
    last = overview["net_worth"][-1]
    assert Decimal(last["market"]) == Decimal("9996")
    assert Decimal(last["book"]) == Decimal("9996")


def _tagged_snapshot(tmp_path):
    ledger = tmp_path / "tagged.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Expenses:Food USD\n"
        "2024-01-01 open Equity:Opening-Balances\n"
        '2024-01-01 * "Fund" #savings\n'
        "  Assets:Cash  1000 USD\n"
        "  Equity:Opening-Balances\n"
        '2024-02-05 * "Groceries" #groceries #weekly\n'
        "  Expenses:Food  50 USD\n"
        "  Assets:Cash\n"
        '2024-02-06 * "Snacks"\n'
        "  Expenses:Food  20 USD\n"
        "  Assets:Cash\n"
    )
    return load_snapshot(ledger)


def test_filter_by_tag_without_grouping_by_tag(tmp_path):
    # Filtering by tag must match even when the widget groups by
    # something else, in both flow (bars) and balance (table) widgets.
    snap = _tagged_snapshot(tmp_path)
    bars = WidgetConfig(
        type="bars",
        title="Groceries",
        accounts=["Expenses"],
        group_by=["account:2"],
        range="all",
        filter_by=["tag"],
        filter_group="groceries",
    )
    table = WidgetConfig(
        type="table",
        title="Savings cash",
        accounts=["Assets"],
        group_by=["account"],
        filter_by=["tag"],
        filter_group="savings",
    )
    results = run(snap, [bars, table])["widgets"]
    feb = results[0]["buckets"][1]
    # The multi-tag groceries posting counts once; untagged excluded.
    assert {v["label"]: Decimal(v["value"]) for v in feb["values"]} == {
        "Food": Decimal("50")
    }
    assert rows_by_label(results[1]) == {"Assets:Cash": Decimal("1000")}


def _tagged_metadata_snapshot(tmp_path):
    ledger = tmp_path / "tagged-metadata.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Cash USD\n"
        "2024-01-01 open Expenses:Food USD\n"
        '  category: "FoodCat"\n'
        '2024-02-05 * "Groceries" #groceries #weekly\n'
        "  Expenses:Food  50 USD\n"
        "  Assets:Cash\n"
    )
    return load_snapshot(ledger)


def test_filter_chain_decided_before_tag_counts_once(tmp_path):
    # filter_by is a coalesce chain: account metadata already decides
    # the label, so the posting must not expand (and count) per tag.
    snap = _tagged_metadata_snapshot(tmp_path)
    bars = WidgetConfig(
        type="bars",
        title="Food",
        accounts=["Expenses"],
        group_by=["account:2"],
        range="all",
        filter_by=["account-metadata:category", "tag"],
        filter_group="FoodCat",
    )
    feb = run(snap, [bars])["widgets"][0]["buckets"][0]
    assert {v["label"]: Decimal(v["value"]) for v in feb["values"]} == {
        "Food": Decimal("50")
    }


def test_group_chain_decided_before_tag_counts_once(tmp_path):
    snap = _tagged_metadata_snapshot(tmp_path)
    table = WidgetConfig(
        type="table",
        title="Category",
        accounts=["Expenses"],
        group_by=["account-metadata:category", "tag"],
    )
    result = run(snap, [table])["widgets"][0]
    assert rows_by_label(result) == {"FoodCat": Decimal("50")}


def test_group_by_tag_respects_tags_selection(tmp_path):
    # Grouping by tag counts once per tag, but a `tags` selection must
    # not leak the posting's other tags as groups.
    snap = _tagged_snapshot(tmp_path)
    selected = WidgetConfig(
        type="table",
        title="Selected tag",
        accounts=["Expenses"],
        group_by=["tag"],
        tags=["groceries"],
    )
    unselected = WidgetConfig(
        type="table",
        title="All tags",
        accounts=["Expenses"],
        group_by=["tag"],
    )
    results = run(snap, [selected, unselected])["widgets"]
    assert rows_by_label(results[0]) == {"groceries": Decimal("50")}
    assert rows_by_label(results[1]) == {
        "groceries": Decimal("50"),
        "weekly": Decimal("50"),
        "Other": Decimal("20"),
    }


def test_group_by_tag_labels_collapse_counts_once(tmp_path):
    snap = _tagged_snapshot(tmp_path)
    table = WidgetConfig(
        type="table",
        title="Collapsed",
        accounts=["Expenses"],
        group_by=["tag"],
        labels={"groceries": "Food", "weekly": "Food"},
    )
    result = run(snap, [table])["widgets"][0]
    assert rows_by_label(result) == {
        "Food": Decimal("50"),
        "Other": Decimal("20"),
    }


def test_buckets_clip_first_bucket_to_period_start():
    # 12m yearly as of mid-June: the first yearly bucket starts at the
    # period start, not Jan 1, so flow covers exactly 12 months.
    buckets = make_buckets("12m", "yearly", date(2026, 6, 15), None)
    assert [(b.start, b.end, b.label) for b in buckets] == [
        (date(2025, 6, 16), date(2025, 12, 31), "2025"),
        (date(2026, 1, 1), date(2026, 6, 15), "2026"),
    ]
    # Monthly buckets already start inside the period: unchanged.
    monthly = make_buckets("12m", "monthly", date(2026, 6, 15), None)
    assert len(monthly) == 12
    assert monthly[0].start == date(2025, 7, 1)
    # "all" is never clipped.
    all_buckets = make_buckets("all", "yearly", date(2026, 6, 15), date(2024, 3, 1))
    assert all_buckets[0].start == date(2024, 1, 1)


def test_income_expenses_yearly_excludes_before_period(tmp_path):
    ledger = tmp_path / "flow.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2025-01-01 open Assets:Cash USD\n"
        "2025-01-01 open Expenses:Food USD\n"
        '2025-03-01 * "Before period"\n'
        "  Expenses:Food  111 USD\n"
        "  Assets:Cash\n"
        '2025-07-01 * "Inside period"\n'
        "  Expenses:Food  222 USD\n"
        "  Assets:Cash\n"
    )
    body = dashboard(
        load_snapshot(ledger),
        [],
        nw_period="12m",
        nw_granularity="yearly",
        ie_period="12m",
        ie_granularity="yearly",
        currency="USD",
        as_of=date(2026, 6, 15),
    )
    buckets = body["overview"]["income_expenses"]
    assert [(b["start"], b["expenses"]) for b in buckets] == [
        ("2025-06-16", "222"),
        ("2026-01-01", "0"),
    ]


def test_net_worth_gain_null_when_incomplete(tmp_path):
    # Market excludes the unpriced position while book includes its
    # cost; their difference would be a fake loss, so gain is null.
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Brokerage\n"
        "2024-01-01 open Assets:Cash USD\n"
        '2024-01-02 * "Buy"\n'
        "  Assets:Brokerage  10 BBB {10.00 USD}\n"
        "  Assets:Cash  400 USD\n"
        "  Equity:Opening-Balances\n"
        "2024-01-01 open Equity:Opening-Balances\n"
    )
    overview = dashboard(
        load_snapshot(ledger),
        [],
        nw_period="all",
        nw_granularity="monthly",
        ie_period="all",
        ie_granularity="monthly",
        currency="USD",
        as_of=date(2024, 1, 31),
    )["overview"]
    last = overview["net_worth"][-1]
    assert last["incomplete"] is True
    assert last["gain"] is None


def test_custom_account_roots_dashboard(tmp_path):
    from test_core import CUSTOM_ROOTS_LEDGER

    ledger = tmp_path / "main.beancount"
    ledger.write_text(CUSTOM_ROOTS_LEDGER)
    # No explicit accounts: defaults to the ledger's assets root.
    widget = WidgetConfig(type="allocation", title="By account", group_by=["account:2"])
    result = dashboard(
        load_snapshot(ledger),
        [widget],
        nw_period="all",
        nw_granularity="monthly",
        ie_period="all",
        ie_granularity="monthly",
        currency="USD",
        as_of=date(2024, 1, 31),
    )
    overview = result["overview"]
    assert Decimal(overview["net_worth"][-1]["market"]) == Decimal("1420")
    bucket = overview["income_expenses"][-1]
    assert Decimal(bucket["income"]) == Decimal("500")
    assert Decimal(bucket["expenses"]) == Decimal("130")
    assert rows_by_label(result["widgets"][0]) == {
        "Cash": Decimal("1300"),
        "Broker": Decimal("150"),
    }
