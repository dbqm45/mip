"""What a scan could read and what it could not, in words; and that it only reads."""

from dataclasses import replace

import pytest

from mip.db import SessionLocal
from mip.models import RepositorySnapshot
from mip.services import scanner
from tests.test_codeowners import API, SAMPLES, _analyse, _project


def test_the_scanner_may_run_only_git_commands_that_read():
    for bad in (["push"], ["commit", "-m", "x"], ["reset", "--hard"], ["clean", "-fd"], ["checkout", "x"], ["config", "a", "b"], []):
        with pytest.raises(scanner.ScanError, match="not allowed"):
            scanner._git(bad)


def test_git_does_not_even_refresh_the_index_of_a_repository_it_reads():
    assert scanner.git_environment()["GIT_OPTIONAL_LOCKS"] == "0"


def test_a_repository_says_what_it_read_and_what_it_did_not(client, tmp_path):
    p, apps, source = _project(client, tmp_path, None)
    (source / "tools").mkdir()
    (source / "tools" / "a.rb").write_text("puts 1\n")
    (source / "tools" / "b.rb").write_text("puts 2\n")
    (source / "tools" / "main.go").write_text("package main\n")
    _analyse(client, p, apps)
    r = client.get(f"{API}/repositories/{apps['SOURCE'][1]['id']}/readability").json()
    assert r["snapshot"]["status"] == "COMPLETED" and "only reads" in r["read_only"] and "never changes" in r["read_only"]
    read = {x["type"]: x for x in r["read"]}
    assert "endpoints" in read["java"]["reads"] and read["go"]["reads"].startswith("integrations and tests only")
    assert r["found"]["endpoints"] > 0
    assert {"type": "rb", "files": 2} in r["not_read"]
    assert "2 rb files were seen and not read: nothing in them is in the results." in r["say"]
    assert "1 go files were read for integrations and tests only: no endpoint or data is taken from them." in r["say"]
    assert r["never_read"] and r["too_big"] == 0


def test_a_file_over_the_size_limit_is_counted(client, tmp_path, monkeypatch):
    p, apps, source = _project(client, tmp_path, None)
    (source / "huge.py").write_text("x = 1\n" * 10)
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, max_file_bytes=40))
    _analyse(client, p, apps)
    r = client.get(f"{API}/repositories/{apps['SOURCE'][1]['id']}/readability").json()
    assert r["too_big"] >= 1 and any("over the size limit" in s for s in r["say"])


def test_a_repository_not_scanned_yet_says_so(client):
    p = client.post(f"{API}/projects", json={"name": "Not scanned"}).json()
    app = client.post(f"{API}/projects/{p['id']}/applications", json={"name": "B", "role": "SOURCE"}).json()
    repo = client.post(f"{API}/applications/{app['id']}/repositories",
                       json={"name": "r1", "provider_url": str(SAMPLES / "app-b" / "customer-service"), "kind": "BACKEND"}).json()
    r = client.get(f"{API}/repositories/{repo['id']}/readability").json()
    assert r["snapshot"] is None and r["read"] == [] and r["say"] == ["It has not been scanned yet."]


def test_a_scan_made_before_the_figures_were_kept_says_to_scan_again(client):
    p = client.post(f"{API}/projects", json={"name": "Old scan"}).json()
    app = client.post(f"{API}/projects/{p['id']}/applications", json={"name": "B", "role": "SOURCE"}).json()
    repo = client.post(f"{API}/applications/{app['id']}/repositories",
                       json={"name": "r1", "provider_url": str(SAMPLES / "app-b" / "customer-service"), "kind": "BACKEND"}).json()
    with SessionLocal() as db:
        db.add(RepositorySnapshot(repository_id=repo["id"], status="COMPLETED", stats={"languages": {"java": 3}}))
        db.commit()
    r = client.get(f"{API}/repositories/{repo['id']}/readability").json()
    assert r["not_read"] is None and any("scan again" in s for s in r["say"]) and r["read"][0]["type"] == "java"
