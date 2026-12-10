"""Where a secret seems to sit in a scanned repository: file, line and kind, never the value."""

import json
from pathlib import Path

import pytest

from mip.services import secret_findings as sf
from tests.test_codeowners import API, _project

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
KEY = "AKIA" + "ABCDEFGHIJKLMNOP"  # shaped like an AWS key


def test_what_is_found_in_a_text_is_the_line_and_the_kind():
    text = f'a = 1\npassword = "hunter2hunter2"\nurl = "x"\naws = "{KEY}"\ntoken: abcdefghijkl\n'
    assert sf.find(text) == [(2, "password"), (4, "aws-access-key"), (5, "token")]


@pytest.mark.parametrize("line", [
    'password = os.environ["DB_PASSWORD"]', "password: ${DB_PASSWORD}", 'secret = "<your secret>"', "token = getenv('TOKEN_VALUE')",
    'password = ""', "api_key = None", 'password = "xxxxxxxx"', "PASSWORD=%(db_password)s", "token = settings.token_value()",
])
def test_a_value_read_from_elsewhere_or_a_placeholder_is_not_a_secret_in_the_file(line):
    assert sf.find(line) == []


@pytest.mark.parametrize("name, yes", [(".env", True), (".env.local", True), ("application.yml", True), ("db.properties", True),
                                       ("main.py", False), ("README.md", False)])
def test_which_files_are_read_for_secrets_besides_code(name, yes):
    assert sf.is_config_file(name) is yes


def test_the_report_names_the_place_and_never_the_value(client, tmp_path):
    p, apps, source = _project(client, tmp_path, None)
    (source / "config").mkdir()
    (source / "config" / "app.properties").write_text('db.password = "correct-horse-battery"\n')
    (source / ".env").write_text(f"AWS={KEY}\n")
    run = client.post(f"{API}/projects/{p['id']}/analyses", json={
        "source_application_id": apps["SOURCE"][0]["id"], "target_application_id": apps["TARGET"][0]["id"], "mapping_provider": "demo"})
    assert run.status_code == 202
    r = client.get(f"{API}/projects/{p['id']}/secret-findings")
    assert r.status_code == 200
    body = r.json()
    found = {(f["file"], f["line"], f["kind"]) for f in body["findings"]}
    assert ("config/app.properties", 1, "password") in found and (".env", 1, "aws-access-key") in found
    assert body["total"] == len(body["findings"]) and body["findings"][0]["role"] == "SOURCE"
    text = json.dumps(body)
    assert "correct-horse-battery" not in text and KEY not in text


def test_a_project_without_a_scan_says_which_repositories_were_not_scanned(client):
    p = client.post(f"{API}/projects", json={"name": "Not scanned"}).json()
    app = client.post(f"{API}/projects/{p['id']}/applications", json={"name": "B", "role": "SOURCE"}).json()
    client.post(f"{API}/applications/{app['id']}/repositories", json={"name": "r1", "provider_url": str(SAMPLES / "app-b" / "customer-service"), "kind": "BACKEND"})
    body = client.get(f"{API}/projects/{p['id']}/secret-findings").json()
    assert body["total"] == 0 and body["findings"] == [] and body["not_scanned"] == ["r1"]

