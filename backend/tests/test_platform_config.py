"""Settings a shared deployment depends on: the database from the platform's three values, and the switches."""

from dataclasses import replace
from types import SimpleNamespace

import pytest
from sqlalchemy.engine import make_url

from mip.api import demo as demo_api
from mip.config import database_url_from_env
from mip.services import scanner

API = "/api/v1"


# --------------------------------------------------------------------------- the database

def test_explicit_database_url_wins():
    env = {"MIP_DATABASE_URL": "postgresql+psycopg://u:p@h:5432/d", "DB_URL": "x:1/y", "DB_USERNAME": "a", "DB_PASSWORD": "b"}
    assert database_url_from_env(env) == "postgresql+psycopg://u:p@h:5432/d"


def test_platform_values_are_put_together_into_a_postgres_url():
    url = make_url(database_url_from_env({
        "DB_URL": "evnm-test.abc.eu-central-1.rds.amazonaws.com:5432/migration_intelligence",
        "DB_USERNAME": "migration_intelligence", "DB_PASSWORD": "s3cret",
    }))
    assert url.drivername == "postgresql+psycopg"
    assert (url.host, url.port, url.database) == ("evnm-test.abc.eu-central-1.rds.amazonaws.com", 5432, "migration_intelligence")
    assert (url.username, url.password) == ("migration_intelligence", "s3cret")
    assert url.query == {"sslmode": "require"}  # TLS unless the operator says otherwise


def test_a_password_with_special_characters_survives():
    nasty = "p@ss:/w?rd#%&=+ ü"
    rendered = database_url_from_env({"DB_URL": "h:5432/d", "DB_USERNAME": "u", "DB_PASSWORD": nasty})
    assert make_url(rendered).password == nasty
    assert nasty not in rendered  # it is encoded, so it cannot change the meaning of the URL


def test_ssl_mode_can_be_changed():
    rendered = database_url_from_env({"DB_URL": "h:5432/d", "DB_USERNAME": "u", "DB_PASSWORD": "p", "MIP_DB_SSLMODE": "disable"})
    assert make_url(rendered).query == {"sslmode": "disable"}


def test_nothing_set_means_a_sqlite_file():
    assert database_url_from_env({}).startswith("sqlite:///")


@pytest.mark.parametrize("env", [
    {"DB_URL": "h:5432/d"},
    {"DB_USERNAME": "u", "DB_PASSWORD": "p"},
    {"DB_URL": "h:5432/d", "DB_USERNAME": "u", "DB_PASSWORD": " "},
])
def test_half_set_platform_values_fail_loudly(env):
    with pytest.raises(ValueError, match="Incomplete database settings"):
        database_url_from_env(env)


@pytest.mark.parametrize("raw", ["postgresql://h:5432/d", "h/d", "h:5432", "h:port/d", "u:p@h:5432/d"])
def test_a_malformed_db_url_fails_loudly(raw):
    with pytest.raises(ValueError, match="DB_URL must be host:port/database"):
        database_url_from_env({"DB_URL": raw, "DB_USERNAME": "u", "DB_PASSWORD": "p"})


# --------------------------------------------------------------------------- the switches

def test_local_paths_can_be_switched_off_for_new_repositories(client, demo, monkeypatch):
    from mip.api import projects as projects_api

    monkeypatch.setattr(projects_api, "settings", replace(projects_api.settings, allow_local_paths=False))
    app_id = demo["source"]["id"]
    local = client.post(f"{API}/applications/{app_id}/repositories", json={"name": "x", "provider_url": "samples/app-b/frontend"})
    assert local.status_code == 422
    assert local.json()["error"]["code"] == "local_path_not_allowed"
    remote = client.post(f"{API}/applications/{app_id}/repositories", json={"name": "r", "provider_url": "https://github.com/o/r.git"})
    assert remote.status_code == 201
    client.delete(f"{API}/repositories/{remote.json()['id']}")


def test_a_local_path_is_not_scanned_when_switched_off(monkeypatch):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, allow_local_paths=False))
    with pytest.raises(scanner.ScanError, match="Local paths are switched off"):
        scanner.checkout("r1", "samples/app-b/frontend", None)


def test_the_demo_can_be_switched_off(client, monkeypatch):
    monkeypatch.setattr(demo_api, "settings", SimpleNamespace(enable_demo=False))
    assert client.get(f"{API}/demo").json()["enabled"] is False
    r = client.post(f"{API}/demo")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "demo_disabled"
