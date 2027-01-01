from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fiboard.app import create_app
from fiboard.core import commodities, commodity_detail, load_snapshot
from fiboard.service import LedgerService

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(scope="module")
def snapshot():
    return load_snapshot(FIXTURES / "commodities.beancount")


def test_list_covers_directives_prices_and_postings(snapshot):
    result = commodities(snapshot)
    assert result["snapshot_id"] == snapshot.snapshot_id
    by_name = {row["commodity"]: row for row in result["commodities"]}
    # Declared (ACME, OPTX, UNUSED), price bases/quotes (EUR), posting
    # units (USD) — all seen commodities, sorted.
    assert list(by_name) == ["ACME", "EUR", "OPTX", "UNUSED", "USD"]

    acme = by_name["ACME"]
    assert acme["meta"] == {"name": "Acme Corporation", "category": "Equities"}
    # Reference catalog only: no position data (that is Holdings).
    assert "held_units" not in acme
    assert acme["price_count"] == 5
    assert acme["first_price_date"] == "2024-01-31"
    assert acme["last_price_date"] == "2024-03-31"
    latest = {p["currency"]: p for p in acme["latest_prices"]}
    assert Decimal(latest["USD"]["amount"]) == Decimal(130)
    assert latest["USD"]["date"] == "2024-03-31"
    assert Decimal(latest["EUR"]["amount"]) == Decimal(120)

    # Posting-only commodity still listed (discoverable in the catalog).
    assert by_name["USD"]["latest_prices"] == []

    # Declared but never used or priced.
    unused = by_name["UNUSED"]
    assert unused["price_count"] == 0
    assert unused["first_price_date"] is None
    assert unused["last_price_date"] is None


def test_zero_price_is_latest_not_missing(snapshot):
    by_name = {row["commodity"]: row for row in commodities(snapshot)["commodities"]}
    latest = by_name["OPTX"]["latest_prices"]
    assert len(latest) == 1
    assert Decimal(latest[0]["amount"]) == Decimal(0)
    assert latest[0]["date"] == "2024-03-31"


def test_detail_history_grouped_and_ordered(snapshot):
    detail = commodity_detail(snapshot, "ACME")
    assert detail is not None
    assert detail["snapshot_id"] == snapshot.snapshot_id
    history = {h["currency"]: h["points"] for h in detail["price_history"]}
    assert [p["date"] for p in history["USD"]] == [
        "2024-01-31",
        "2024-02-29",
        "2024-03-31",
    ]
    assert [Decimal(p["amount"]) for p in history["USD"]] == [
        Decimal(110),
        Decimal(120),
        Decimal(130),
    ]
    assert [Decimal(p["amount"]) for p in history["EUR"]] == [
        Decimal(111),
        Decimal(120),
    ]
    assert "positions" not in detail
    assert "held_units" not in detail
    assert detail["meta"] == {"name": "Acme Corporation", "category": "Equities"}


def test_detail_unknown_commodity(snapshot):
    assert commodity_detail(snapshot, "NOPE") is None


def test_api_endpoints_and_404():
    client = TestClient(create_app(LedgerService(FIXTURES / "commodities.beancount")), base_url="http://localhost")
    listing = client.get("/api/v1/commodities")
    assert listing.status_code == 200
    assert listing.json()["snapshot_id"]
    assert len(listing.json()["commodities"]) == 5

    detail = client.get("/api/v1/commodities/ACME")
    assert detail.status_code == 200
    assert detail.json()["commodity"] == "ACME"
    assert detail.json()["price_history"]
    assert "held_units" not in detail.json()
    assert "positions" not in detail.json()
    assert all("held_units" not in row for row in listing.json()["commodities"])

    assert client.get("/api/v1/commodities/NOPE").status_code == 404


def test_same_date_duplicate_price_latest_is_last_directive(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text(
        'option "operating_currency" "USD"\n'
        "2024-01-01 open Assets:Cash USD\n"
        "2024-06-01 price ACME 99.00 USD\n"
        "2024-06-01 price ACME 12.00 USD\n"
    )
    detail = commodity_detail(load_snapshot(ledger), "ACME")
    assert detail["latest_prices"] == [
        {"currency": "USD", "amount": "12", "date": "2024-06-01"}
    ]
    (history,) = detail["price_history"]
    assert [p["amount"] for p in history["points"]] == ["99", "12"]
