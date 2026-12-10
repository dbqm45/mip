"""The owner of a feature found in the code, from the CODEOWNERS file of its repository."""

import shutil
from pathlib import Path

import pytest

from mip.services import codeowners as co

API = "/api/v1"
SAMPLES = Path(__file__).resolve().parents[2] / "samples"

FILE = """
# default owner of everything
*                         @org/customer-team
*.js                      @org/frontend-team
/build/logs/              @org/ops
/docs/                    @org/writers
docs/*                    docs@example.com
apps/                     @octocat
**/logs                   @org/ops
/src/test/                @org/qa-team
/src/main/java/Worker.java
"""


# --------------------------------------------------------------------------- the rules, as GitHub reads them


def _owner(path, text=FILE):
    return co.owners_of(co.parse(text), path)[0]


@pytest.mark.parametrize("path, expected", [
    ("README.md", ["@org/customer-team"]),                       # the default
    ("a/b/c.py", ["@org/customer-team"]),
    ("app.js", ["@org/frontend-team"]),                          # a later rule beats an earlier one
    ("web/deep/app.js", ["@org/frontend-team"]),                 # *.js matches at any depth
    ("build/logs/today.txt", ["@org/ops"]),
    ("docs/getting-started.md", ["docs@example.com"]),           # docs/* is the files of docs only ...
    ("docs/build-app/troubleshooting.md", ["@org/writers"]),     # ... and /docs/ is all that is below it
    ("src/apps/x.txt", ["@octocat"]),                            # apps/ is any directory called apps
    ("service/logs/run.txt", ["@org/ops"]),                      # **/logs
    ("src/test/ThingTest.java", ["@org/qa-team"]),
    ("src/main/java/Worker.java", []),                           # a rule with no owner takes ownership away
])
def test_the_last_matching_rule_wins(path, expected):
    assert _owner(path) == expected


def test_nobody_owns_a_file_no_rule_matches():
    assert co.owners_of(co.parse("/only/here/ @org/x"), "elsewhere/file.txt") == ([], None)


def test_several_owners_of_one_rule_and_the_comments():
    rules = co.parse("*.md @a @b/c d@e.com  # who reads the docs\n# nothing here\n\n")
    assert rules == [["*.md", ["@a", "@b/c", "d@e.com"]]]
    assert co.owners_of(rules, "x/y.md") == (["@a", "@b/c", "d@e.com"], "*.md")


def test_a_handle_is_shown_the_way_people_say_it():
    assert co.display_name("@circlek-global/sparks-team") == "Sparks Team"
    assert co.display_name("@octocat") == "Octocat"
    assert co.display_name("docs@example.com") == "docs@example.com"
    assert co.display_name("@org/sparks", {"@org/sparks": "Sparks"}) == "Sparks"
    assert co.display_name("@ORG/Sparks", {"@org/sparks": "Sparks"}) == "Sparks"


def test_the_file_is_read_from_the_place_github_looks_first(tmp_path):
    assert co.read(tmp_path) is None
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "CODEOWNERS").write_text("* @org/docs-owner\n")
    assert co.read(tmp_path)["path"] == "docs/CODEOWNERS"
    (tmp_path / "CODEOWNERS").write_text("* @org/root-owner\n")
    assert co.read(tmp_path)["path"] == "CODEOWNERS"
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "CODEOWNERS").write_text("* @org/github-owner\n")
    found = co.read(tmp_path)
    assert found["path"] == ".github/CODEOWNERS" and found["rules"] == [["*", ["@org/github-owner"]]]


# --------------------------------------------------------------------------- through an analysis of real files


def _project(client, tmp_path, codeowners: str | None):
    """A project whose source repository is a copy of a sample, with a CODEOWNERS file when `codeowners` is given."""
    source = tmp_path / "customer-service"
    shutil.copytree(SAMPLES / "app-b" / "customer-service", source)
    if codeowners is not None:
        (source / ".github").mkdir()
        (source / ".github" / "CODEOWNERS").write_text(codeowners)
    p = client.post(f"{API}/projects", json={"name": "Owners from CODEOWNERS"}).json()
    apps = {}
    for role, name, path in (("SOURCE", "customer-service", str(source)), ("TARGET", "account-service", str(SAMPLES / "app-a" / "account-service"))):
        app = client.post(f"{API}/projects/{p['id']}/applications", json={"name": role, "role": role}).json()
        repo = client.post(f"{API}/applications/{app['id']}/repositories", json={"name": name, "provider_url": path, "kind": "BACKEND"}).json()
        apps[role] = (app, repo)
    return p, apps, source


def _analyse(client, p, apps):
    run = client.post(f"{API}/projects/{p['id']}/analyses", json={
        "source_application_id": apps["SOURCE"][0]["id"], "target_application_id": apps["TARGET"][0]["id"], "mapping_provider": "demo"})
    assert run.status_code == 202, run.text


def _rescan(client, repository_id):
    """Scan the repository again and wait until the scan is done: an analysis reads the newest completed snapshot."""
    import time

    scan = client.post(f"{API}/repositories/{repository_id}/scans", json={}).json()
    for _ in range(100):
        if client.get(scan["status_url"]).json()["status"] == "COMPLETED":
            return
        time.sleep(0.05)
    raise AssertionError("the scan did not finish")


def _owners(client, p):
    items = client.get(f"{API}/projects/{p['id']}/requirements?limit=500").json()["items"]
    return {r["feature"]["key"]: r for r in items}


RULES = "*  @circlek/customer-team\n/src/test/  @circlek/qa-team\n"


def test_a_feature_found_in_the_code_gets_the_owner_the_file_names(client, tmp_path):
    p, apps, _ = _project(client, tmp_path, RULES)
    _analyse(client, p, apps)
    owned = {k: r for k, r in _owners(client, p).items() if r["owner_source"] == "CODEOWNERS"}
    assert owned, "no feature got an owner from the file"
    assert {r["owner_team"] for r in owned.values()} <= {"Customer Team", "Customer Team / Qa Team", "Qa Team"}
    # a feature whose files are owned by two teams (its code, and its test) is a guess, with the team that has most of its files
    guessed = next(r for r in owned.values() if r["owner_certainty"] == "PROBABLE")
    assert guessed["owner_team"] == "Customer Team"
    history = client.get(f"{API}/requirements/{guessed['id']}").json()["decisions"]
    note = next(d for d in history if d["decision"] == "SET_OWNER")
    assert note["reviewer"] == "CODEOWNERS" and "From CODEOWNERS" in note["comment"]


def test_a_person_who_named_the_owner_is_not_overruled_by_the_file(client, tmp_path):
    p, apps, _ = _project(client, tmp_path, RULES)
    _analyse(client, p, apps)
    req = next(r for r in _owners(client, p).values() if r["owner_source"] == "CODEOWNERS")
    r = client.post(f"{API}/requirements/{req['id']}/decisions", json={
        "decision": "SET_OWNER", "owner_team": "Sparks", "owner_certainty": "CONFIRMED"}, headers={"X-User": "pm"})
    assert r.status_code == 200
    _analyse(client, p, apps)  # the next analysis reads the file again
    after = client.get(f"{API}/requirements/{req['id']}").json()
    assert (after["owner_team"], after["owner_source"]) == ("Sparks", "MANUAL")
    others = [x for x in _owners(client, p).values() if x["id"] != req["id"]]
    assert any(x["owner_source"] == "CODEOWNERS" for x in others)  # the rest still follow the file


def test_the_owner_follows_the_file_and_goes_when_the_file_names_nobody(client, tmp_path):
    p, apps, source = _project(client, tmp_path, RULES)
    _analyse(client, p, apps)
    before = {k: r["owner_team"] for k, r in _owners(client, p).items() if r["owner_source"] == "CODEOWNERS"}
    assert before and set(before.values()) <= {"Customer Team", "Customer Team / Qa Team", "Qa Team"}

    (source / ".github" / "CODEOWNERS").write_text("*  @circlek/customer-care\n/src/test/  @circlek/qa-team\n")
    _rescan(client, apps['SOURCE'][1]['id'])
    _analyse(client, p, apps)
    after = {k: r["owner_team"] for k, r in _owners(client, p).items() if r["owner_source"] == "CODEOWNERS"}
    assert set(after) == set(before) and all("Customer Care" in v or v == "Qa Team" for v in after.values()), after  # one analysis is enough

    (source / ".github" / "CODEOWNERS").write_text("# nobody owns anything now\n")
    _rescan(client, apps['SOURCE'][1]['id'])
    _analyse(client, p, apps)
    gone = _owners(client, p)
    assert all(r["owner_source"] != "CODEOWNERS" for r in gone.values())
    assert all(gone[k]["owner_team"] is None for k in before)


def test_a_project_can_name_a_handle_the_way_its_people_say_it(client, tmp_path):
    p, apps, _ = _project(client, tmp_path, "*  @circlek/customer-team\n")
    client.patch(f"{API}/projects/{p['id']}", json={"config": {"owner_names": {"@circlek/customer-team": "Customer Care"}}})
    _analyse(client, p, apps)
    owned = [r for r in _owners(client, p).values() if r["owner_source"] == "CODEOWNERS"]
    assert owned and {r["owner_team"] for r in owned} == {"Customer Care"}
    assert {r["owner_certainty"] for r in owned} == {"CONFIRMED"}  # every file names the same owner


def test_without_a_file_nobody_is_named(client, tmp_path):
    p, apps, _ = _project(client, tmp_path, None)
    _analyse(client, p, apps)
    assert all(r["owner_source"] is None and r["owner_team"] is None for r in _owners(client, p).values())
