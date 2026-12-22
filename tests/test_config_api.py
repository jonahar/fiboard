from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fiboard.app import create_app
from fiboard.config import load_config
from fiboard.service import LedgerService

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture()
def client():
    service = LedgerService(FIXTURES / "multi.beancount")
    return TestClient(create_app(service))


def test_status(client):
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    body = response.json()
    assert body["default_currency"] == "ILS"
    assert body["settings"]["default_page"] == "dashboard"
    assert body["conversion_currencies"] == ["ILS", "USD"]
    assert body["stale"] is False
    assert body["snapshot_id"]


def test_balance_sheet_endpoint(client):
    response = client.get(
        "/api/v1/reports/balance-sheet",
        params={"as_of": "2024-12-31", "conversion": "market", "currency": "ILS"},
    )
    assert response.status_code == 200
    assert response.json()["totals"]["assets"] == "77453.5"


def test_income_statement_endpoint(client):
    response = client.get(
        "/api/v1/reports/income-statement",
        params={"from": "2024-01-01", "to": "2024-12-31", "currency": "ILS"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["from_"] == "2024-01-01"


def test_journal_endpoint_and_detail(client):
    response = client.get("/api/v1/journal", params={"tag": "travel"})
    assert response.status_code == 200
    txn = response.json()["transactions"][0]
    detail = client.get(f"/api/v1/journal/{txn['id']}")
    assert detail.status_code == 200
    assert detail.json()["links"] == ["lisbon-2024"]
    # Beancount-internal metadata (__tolerances__ etc.) never leaks to the UI.
    assert not any(key.startswith("__") for key in detail.json()["meta"])
    for posting in detail.json()["postings"]:
        assert not any(key.startswith("__") for key in posting["meta"])


def test_config_defaults_and_overrides(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text('option "operating_currency" "USD"\n')
    result = load_config(ledger)
    assert result.errors == []
    assert result.settings.default_page == "dashboard"

    (tmp_path / "fiboard.toml").write_text(
        'default_page = "journal"\nshow_closed_accounts = true\n'
    )
    result = load_config(ledger)
    assert result.errors == []
    assert result.settings.default_page == "journal"
    assert result.settings.show_closed_accounts is True


def test_config_invalid_is_diagnostic(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text('option "operating_currency" "USD"\n')
    (tmp_path / "fiboard.toml").write_text(
        'default_page = "nope"\nunknown_key = 1\nshow_zero_balance_accounts = "yes"\n'
    )
    result = load_config(ledger)
    assert len(result.errors) == 3
    assert result.settings.default_page == "dashboard"


def test_root_redirects_to_default_page(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/dashboard"


def test_root_redirects_to_configured_page(tmp_path):
    ledger = tmp_path / "main.beancount"
    ledger.write_text('option "operating_currency" "USD"\n')
    (tmp_path / "fiboard.toml").write_text('default_page = "journal"\n')
    client = TestClient(create_app(LedgerService(ledger)))
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/journal"
