from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import fiboard.app as app_module
from fiboard.app import create_app, normalize_prefix
from fiboard.cli import main
from fiboard.service import LedgerService

FIXTURES = Path(__file__).parent.parent / "fixtures"

INDEX_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <title>FiBoard</title>
    <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
    <link rel="apple-touch-icon" href="/icon-192.png" />
    <link rel="manifest" href="/manifest.webmanifest" crossorigin="use-credentials" />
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
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path / "icon-192.png").write_bytes(b"\x89PNG")
    (tmp_path / "manifest.webmanifest").write_text(
        '{"name": "FiBoard", "start_url": ".", "scope": ".",'
        ' "display": "standalone", "icons": []}'
    )
    monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def prefixed_client(static_dir):
    service = LedgerService(FIXTURES / "minimal.beancount")
    return TestClient(create_app(service, prefix="/fiboard"), base_url="http://localhost")


def test_normalize_prefix():
    assert normalize_prefix(None) == ""
    assert normalize_prefix("") == ""
    assert normalize_prefix("/") == ""
    assert normalize_prefix("fiboard") == "/fiboard"
    assert normalize_prefix("/fiboard") == "/fiboard"
    assert normalize_prefix("/fiboard/") == "/fiboard"
    assert normalize_prefix("/apps/fiboard") == "/apps/fiboard"


@pytest.mark.parametrize(
    "raw",
    [
        "//fiboard",
        "/a//b",
        "/../etc",
        "/bean lens",
        "/fiboard?x=1",
        "/fiboard#frag",
        "/bean\\lens",
        "https://example.com/fiboard",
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
    response = prefixed_client.get("/fiboard/api/v1/status")
    assert response.status_code == 200
    assert response.json()["snapshot_id"]


def test_unprefixed_paths_404(prefixed_client):
    assert prefixed_client.get("/api/v1/status").status_code == 404
    assert prefixed_client.get("/dashboard").status_code == 404
    assert prefixed_client.get("/assets/index-test.js").status_code == 404
    assert prefixed_client.get("/docs").status_code == 404


def test_redirects_land_on_prefixed_default_page(prefixed_client):
    for path in ("/", "/fiboard", "/fiboard/"):
        response = prefixed_client.get(path, follow_redirects=False)
        assert response.status_code == 307, path
        assert response.headers["location"] == "/fiboard/dashboard", path


def test_index_injects_base_and_rewrites_assets(prefixed_client):
    response = prefixed_client.get("/fiboard/dashboard")
    assert response.status_code == 200
    assert 'window.__FIBOARD_BASE__="/fiboard"' in response.text
    assert 'src="/fiboard/assets/index-test.js"' in response.text
    assert 'href="/fiboard/assets/index-test.css"' in response.text
    assert 'href="/fiboard/favicon.svg"' in response.text
    assert 'href="/fiboard/icon-192.png"' in response.text
    assert 'href="/fiboard/manifest.webmanifest"' in response.text
    assert '"/assets/' not in response.text


def test_assets_served_under_prefix(prefixed_client):
    response = prefixed_client.get("/fiboard/assets/index-test.js")
    assert response.status_code == 200
    assert response.text == "// bundle"
    assert prefixed_client.get("/fiboard/favicon.svg").status_code == 200
    assert prefixed_client.get("/fiboard/icon-192.png").status_code == 200
    manifest = prefixed_client.get("/fiboard/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    # Relative start_url/scope resolve under the prefix, so the
    # installed app is scoped to this deployment wherever it is mounted.
    assert manifest.json()["start_url"] == "."
    assert manifest.json()["scope"] == "."


def test_no_prefix_behavior_unchanged(static_dir):
    service = LedgerService(FIXTURES / "minimal.beancount")
    client = TestClient(create_app(service), base_url="http://localhost")
    assert client.get("/api/v1/status").status_code == 200
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/dashboard"
    index = client.get("/dashboard")
    assert index.status_code == 200
    # Only the theme attribute + stored-theme script are injected;
    # no base-path script.
    assert '<html data-theme="calm" lang="en">' in index.text
    assert "localStorage.getItem('fiboard-theme')" in index.text
    assert "['calm','terminal','editorial']" in index.text
    assert "__FIBOARD_BASE__" not in index.text
    assert client.get("/assets/index-test.js").status_code == 200
