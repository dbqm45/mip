"""The API serves the built interface: files, the single-page fallback, and nothing outside the build."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from mip import frontend, metrics
from mip.main import http_error


@pytest.fixture
def site(tmp_path):
    """A build as vite leaves it, and a secret next to it that must never be served."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>MIP</title><div id=root></div>")
    (dist / "assets" / "index-3f2a9c.js").write_text("console.log('app')")
    (dist / "assets" / "index-3f2a9c.css").write_text("body{margin:0}")
    (dist / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("TOP-SECRET")
    return dist


def make_app(dist) -> tuple[FastAPI, bool]:
    app = FastAPI()
    app.add_exception_handler(HTTPException, http_error)  # the error shape of the real application

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/v1/ping")
    def ping():
        return {"pong": True}

    return app, frontend.mount(app, str(dist))


@pytest.fixture
def client(site):
    app, mounted = make_app(site)
    assert mounted
    return TestClient(app)


def test_the_root_is_the_interface_and_is_not_cached(client):
    r = client.get("/")
    assert r.status_code == 200 and "<title>MIP</title>" in r.text
    assert r.headers["cache-control"] == "no-cache"  # a new build is seen at once
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "same-origin"


@pytest.mark.parametrize("path", ["/p/9f1c/features", "/projects/new", "/p/1/mapping?open=abc", "/no/such/page"])
def test_a_page_of_the_application_is_answered_with_the_interface(client, path):
    r = client.get(path)
    assert r.status_code == 200 and "<title>MIP</title>" in r.text  # the browser routes from here


def test_files_with_a_hash_in_the_name_are_cached_for_ever(client):
    js = client.get("/assets/index-3f2a9c.js")
    assert js.status_code == 200 and js.text == "console.log('app')"
    assert js.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "javascript" in js.headers["content-type"]
    assert js.headers["x-content-type-options"] == "nosniff"
    assert "text/css" in client.get("/assets/index-3f2a9c.css").headers["content-type"]


def test_a_file_of_the_build_outside_assets_is_served(client):
    r = client.get("/favicon.svg")
    assert r.status_code == 200 and r.text == "<svg/>"


def test_a_missing_asset_is_a_404_not_the_interface(client):
    assert client.get("/assets/gone-123.js").status_code == 404


@pytest.mark.parametrize("path", [
    "/../secret.txt", "/..%2fsecret.txt", "/%2e%2e/secret.txt", "/%2e%2e%2fsecret.txt",
    "/assets/../../secret.txt", "/assets/..%2f..%2fsecret.txt", "/assets/%2e%2e/%2e%2e/secret.txt",
    "/....//secret.txt", "//secret.txt", "/..\\secret.txt",
])
def test_nothing_outside_the_build_can_be_read(client, path):
    r = client.get(path)
    assert "TOP-SECRET" not in r.text


def test_an_address_of_the_api_that_does_not_exist_is_an_error_of_the_api(client):
    for path in ("/api/v1/no-such", "/api/anything", "/api"):
        r = client.get(path)
        assert r.status_code == 404, path
        assert r.json()["error"]["code"] == "not_found", path
        assert "<title>" not in r.text


def test_the_headers_of_a_page_can_be_asked_for_without_its_body(client):
    page = client.head("/p/1/features")
    assert page.status_code == 200 and page.text == ""
    assert page.headers["x-frame-options"] == "DENY" and page.headers["cache-control"] == "no-cache"
    asset = client.head("/assets/index-3f2a9c.js")
    assert asset.status_code == 200 and asset.headers["cache-control"].endswith("immutable")
    assert client.head("/favicon.svg").status_code == 200


def test_the_health_check_can_be_asked_with_head_too():
    from mip.main import app

    assert TestClient(app).head("/health").status_code == 200  # monitors use HEAD

def test_the_routes_of_the_api_are_not_shadowed(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/v1/ping").json() == {"pong": True}


def test_without_a_build_nothing_is_served(tmp_path):
    app = FastAPI()
    assert frontend.mount(app, str(tmp_path / "missing")) is False
    assert TestClient(app).get("/").status_code == 404


def test_whatever_page_is_asked_for_it_is_one_value_of_the_metrics_label():
    """Thousands of different addresses must not become thousands of series."""
    scope = {"route": SimpleNamespace(path="/{path:path}"), "path": "/p/9f1c/features/abc", "path_params": {"path": "p/9f1c/features/abc"}}
    other = {"route": SimpleNamespace(path="/{path:path}"), "path": "/another/one", "path_params": {"path": "another/one"}}
    assert metrics.route_of(scope) == metrics.route_of(other) == "/{path:path}"
