"""Host allowlist (DNS rebinding) + CSRF header/Origin checks."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fiboard.app import create_app
from fiboard.service import LedgerService

FIXTURES = Path(__file__).parent.parent / "fixtures"


def make_client(**kwargs) -> TestClient:
    service = LedgerService(FIXTURES / "minimal.beancount")
    return TestClient(create_app(service, **kwargs), base_url="http://localhost")


@pytest.mark.parametrize(
    "host",
    ["localhost", "localhost:8765", "app.localhost", "127.0.0.1:8765",
     "192.168.1.10", "100.64.0.1:8765", "[::1]:8765"],
)
def test_localhost_and_ip_hosts_allowed(host):
    response = make_client().get("/api/v1/status", headers={"host": host})
    assert response.status_code == 200


@pytest.mark.parametrize("path", ["/api/v1/status", "/", "/dashboard"])
def test_domain_host_rejected_with_explanation(path):
    response = make_client().get(
        path, headers={"host": "evil.example.com"}, follow_redirects=False
    )
    assert response.status_code == 400
    assert "FIBOARD_ALLOWED_HOSTS" in response.json()["detail"]
    assert "evil.example.com" in response.json()["detail"]


def test_configured_host_allowed():
    client = make_client(allowed_hosts=["example.com", "*.internal.example.com"])
    assert client.get(
        "/api/v1/status", headers={"host": "example.com"}
    ).status_code == 200
    assert client.get(
        "/api/v1/status", headers={"host": "ledger.internal.example.com:443"}
    ).status_code == 200
    # The wildcard does not cover the bare domain or other domains.
    assert client.get(
        "/api/v1/status", headers={"host": "internal.example.com"}
    ).status_code == 400
    assert client.get(
        "/api/v1/status", headers={"host": "other.example.com"}
    ).status_code == 400


def test_allowed_hosts_from_environment(monkeypatch):
    monkeypatch.setenv("FIBOARD_ALLOWED_HOSTS", "example.com, other.example.org")
    client = make_client()
    assert client.get(
        "/api/v1/status", headers={"host": "other.example.org"}
    ).status_code == 200
    assert client.get(
        "/api/v1/status", headers={"host": "nope.example.org"}
    ).status_code == 400


def test_reload_requires_custom_header():
    client = make_client()
    # Cross-site simple request shape: no custom header.
    assert client.post("/api/v1/reload").status_code == 403
    response = client.post(
        "/api/v1/reload", headers={"x-fiboard-request": "1"}
    )
    assert response.status_code == 200
    assert response.json()["snapshot_id"]


def test_reload_rejects_cross_origin():
    client = make_client()
    response = client.post(
        "/api/v1/reload",
        headers={
            "x-fiboard-request": "1",
            "origin": "https://evil.example.com",
        },
    )
    assert response.status_code == 403
    # Same-origin Origin (as the UI sends behind a proxy) is fine.
    response = client.post(
        "/api/v1/reload",
        headers={"x-fiboard-request": "1", "origin": "http://localhost"},
    )
    assert response.status_code == 200
