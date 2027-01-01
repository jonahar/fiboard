"""API robustness: unknown paths/params fail loudly, headers, dates."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import fiboard.app as app_module
from fiboard.app import create_app
from fiboard.service import LedgerService

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture()
def static_dir(tmp_path, monkeypatch):
    # CI runs pytest before the frontend is built, so the real static
    # bundle may not exist; provide a minimal one.
    (tmp_path / "index.html").write_text(
        "<!doctype html><html><head><title>FiBoard</title></head>"
        "<body><div id=\"root\"></div></body></html>"
    )
    monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def client(static_dir):
    service = LedgerService(FIXTURES / "minimal.beancount")
    return TestClient(create_app(service), base_url="http://localhost")


@pytest.fixture()
def prefixed_client(static_dir):
    service = LedgerService(FIXTURES / "minimal.beancount")
    return TestClient(
        create_app(service, prefix="/fiboard"), base_url="http://localhost"
    )


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/nope",
        "/api/v1/reports/nope",
        "/api/v2/status",
        "/api/v1/commodities/USD%2FEUR",
        "/api",
        "/api/",
    ],
)
def test_unknown_api_path_is_json_404(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"detail": "Not found"}


def test_unknown_api_path_post_is_json_404(client):
    response = client.post(
        "/api/v1/nope", headers={"X-FiBoard-Request": "1"}
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}


def test_unknown_api_path_under_prefix_is_json_404(prefixed_client):
    response = prefixed_client.get("/fiboard/api/v1/nope")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}
    # Real prefixed API still works.
    assert prefixed_client.get("/fiboard/api/v1/status").status_code == 200


def test_spa_fallback_unchanged(client):
    response = client.get("/journal")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/status?bogus=1",
        "/api/v1/reports/balance-sheet?curreny=EUR",
        "/api/v1/reports/balance-sheet?conversionn=cost",
        "/api/v1/dashboard?period=12m",
        "/api/v1/journal?query=coffee",
        "/api/v1/commodities?limit=5",
        "/api/v1/diagnostics?verbose=true",
    ],
)
def test_unknown_query_param_is_422_naming_it(client, path):
    response = client.get(path)
    assert response.status_code == 422
    param = path.split("?")[1].split("=")[0]
    assert param in response.json()["detail"]


def test_declared_query_params_still_accepted(client):
    response = client.get(
        "/api/v1/reports/balance-sheet",
        params={
            "as_of": "2024-12-31",
            "conversion": "cost",
            "currency": "USD",
            "show_zero": "true",
            "show_closed": "false",
        },
    )
    assert response.status_code == 200


@pytest.mark.parametrize("currency", ["usd", "", "us d", "1USD", "-USD"])
def test_malformed_currency_is_422(client, currency):
    for path in (
        "/api/v1/reports/balance-sheet",
        "/api/v1/reports/income-statement",
        "/api/v1/reports/holdings",
        "/api/v1/dashboard",
    ):
        response = client.get(path, params={"currency": currency})
        assert response.status_code == 422, (path, currency)


def test_wellformed_unknown_currency_is_incomplete_not_error(client):
    # ZZZ is a valid commodity name; it may have prices in some
    # ledger. Without them the totals report incomplete, not 422.
    response = client.get(
        "/api/v1/reports/balance-sheet", params={"currency": "ZZZ"}
    )
    assert response.status_code == 200
    assert response.json()["totals"]["incomplete"] is True


def test_inverted_income_range_is_422(client):
    response = client.get(
        "/api/v1/reports/income-statement",
        params={"from": "2024-12-31", "to": "2024-01-01"},
    )
    assert response.status_code == 422
    assert "from" in response.json()["detail"]


def test_inverted_journal_range_is_422(client):
    response = client.get(
        "/api/v1/journal", params={"from": "2024-12-31", "to": "2024-01-01"}
    )
    assert response.status_code == 422


def test_same_day_range_is_ok(client):
    for path in ("/api/v1/reports/income-statement", "/api/v1/journal"):
        response = client.get(
            path, params={"from": "2024-06-15", "to": "2024-06-15"}
        )
        assert response.status_code == 200, path


@pytest.mark.parametrize("as_of", ["9999-12-31", "0001-01-01"])
def test_dashboard_extreme_as_of_does_not_500(client, as_of):
    for params in (
        {"as_of": as_of},
        {"as_of": as_of, "nw_period": "12m", "nw_granularity": "monthly"},
        {"as_of": as_of, "ie_period": "6m", "ie_granularity": "monthly"},
        {"as_of": as_of, "nw_period": "5y", "ie_period": "5y"},
    ):
        response = client.get("/api/v1/dashboard", params=params)
        assert response.status_code == 200, params


@pytest.mark.parametrize("as_of", ["9999-12-31", "0001-01-01"])
def test_reports_extreme_as_of_does_not_500(client, as_of):
    for path in ("/api/v1/reports/balance-sheet", "/api/v1/reports/holdings"):
        response = client.get(path, params={"as_of": as_of})
        assert response.status_code == 200, (path, as_of)
    response = client.get(
        "/api/v1/reports/income-statement",
        params={"from": "0001-01-01", "to": "9999-12-31"},
    )
    assert response.status_code == 200
    response = client.get(
        "/api/v1/journal", params={"from": "0001-01-01", "to": "9999-12-31"}
    )
    assert response.status_code == 200


def test_api_json_has_no_store_and_security_headers(client):
    response = client.get("/api/v1/status")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    # Errors under /api/ get them too.
    response = client.get("/api/v1/nope")
    assert response.headers["cache-control"] == "no-store"
    response = client.get("/api/v1/status?bogus=1")
    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"


def test_openapi_reflects_currency_pattern(client):
    spec = client.get("/openapi.json").json()
    params = spec["paths"]["/api/v1/reports/balance-sheet"]["get"]["parameters"]
    currency = next(p for p in params if p["name"] == "currency")
    assert "pattern" in str(currency["schema"])


def test_head_api_paths_are_json_not_spa(client):
    # FastAPI GET routes do not answer HEAD (405, pre-existing);
    # unknown API paths must still be JSON, never the SPA.
    assert client.head("/api/v1/status").status_code == 405
    response = client.head("/api/v1/nope")
    assert response.status_code == 405
    assert response.headers["content-type"].startswith("application/json")
