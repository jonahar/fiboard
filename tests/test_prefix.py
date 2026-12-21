from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import beanlens.app as app_module
from beanlens.app import create_app, normalize_prefix
from beanlens.cli import main
from beanlens.service import LedgerService

FIXTURES = Path(__file__).parent.parent / "fixtures"

INDEX_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <title>Beanlens</title>
    <script type="module" crossorigin src="/assets/index-test.js"></script>
    <link rel="stylesheet" crossorigin href="/assets/index-test.css">
  </head>
  <body><div id="root"></div></body>
</html>
"""


@pytest.fixture()
def static_dir(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX_HTML)
    (tmp_path / "assets" / "index-test.js").write_text("// bundle")
    (tmp_path / "assets" / "index-test.css").write_text("/* styles */")
    monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def prefixed_client(static_dir):
    service = LedgerService(FIXTURES / "minimal.beancount")
    return TestClient(create_app(service, prefix="/beanlens"))


def test_normalize_prefix():
    assert normalize_prefix(None) == ""
    assert normalize_prefix("") == ""
    assert normalize_prefix("/") == ""
    assert normalize_prefix("beanlens") == "/beanlens"
    assert normalize_prefix("/beanlens") == "/beanlens"
    assert normalize_prefix("/beanlens/") == "/beanlens"
    assert normalize_prefix("/apps/beanlens") == "/apps/beanlens"


@pytest.mark.parametrize(
    "raw",
    [
        "//beanlens",
        "/a//b",
        "/../etc",
        "/bean lens",
        "/beanlens?x=1",
        "/beanlens#frag",
        "/bean\\lens",
        "https://example.com/beanlens",
        "/%2e%2e",
    ],
)
def test_normalize_prefix_rejects_invalid(raw):
    with pytest.raises(ValueError, match="invalid --prefix"):
        normalize_prefix(raw)


def test_cli_rejects_invalid_prefix(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--prefix", "/bean lens", str(FIXTURES / "minimal.beancount")])
    assert excinfo.value.code == 2
    assert "invalid --prefix" in capsys.readouterr().err


def test_api_under_prefix(prefixed_client):
    response = prefixed_client.get("/beanlens/api/v1/status")
    assert response.status_code == 200
    assert response.json()["snapshot_id"]


def test_unprefixed_paths_404(prefixed_client):
    assert prefixed_client.get("/api/v1/status").status_code == 404
    assert prefixed_client.get("/dashboard").status_code == 404
    assert prefixed_client.get("/assets/index-test.js").status_code == 404
    assert prefixed_client.get("/docs").status_code == 404


def test_redirects_land_on_prefixed_default_page(prefixed_client):
    for path in ("/", "/beanlens", "/beanlens/"):
        response = prefixed_client.get(path, follow_redirects=False)
        assert response.status_code == 307, path
        assert response.headers["location"] == "/beanlens/dashboard", path


def test_index_injects_base_and_rewrites_assets(prefixed_client):
    response = prefixed_client.get("/beanlens/dashboard")
    assert response.status_code == 200
    assert 'window.__BEANLENS_BASE__="/beanlens"' in response.text
    assert 'src="/beanlens/assets/index-test.js"' in response.text
    assert 'href="/beanlens/assets/index-test.css"' in response.text
    assert '"/assets/' not in response.text


def test_assets_served_under_prefix(prefixed_client):
    response = prefixed_client.get("/beanlens/assets/index-test.js")
    assert response.status_code == 200
    assert response.text == "// bundle"


def test_no_prefix_behavior_unchanged(static_dir):
    service = LedgerService(FIXTURES / "minimal.beancount")
    client = TestClient(create_app(service))
    assert client.get("/api/v1/status").status_code == 200
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/dashboard"
    index = client.get("/dashboard")
    assert index.status_code == 200
    assert index.text == INDEX_HTML  # served as-is, no injection
    assert client.get("/assets/index-test.js").status_code == 200
