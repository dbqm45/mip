"""The scans of the repositories, on the discovery step of the workflow."""

from mip.db import SessionLocal
from mip.models import RepositorySnapshot

API = "/api/v1"


def _discovery(client, pid):
    wf = client.get(f"{API}/projects/{pid}/assessment-workflow").json()
    return next(s for s in wf["steps"] if s["key"] == "discovery")


def test_the_step_says_how_many_repositories_are_scanned(client, fresh_demo):
    step = _discovery(client, fresh_demo["project"]["id"])
    facts = {f["label"]: f["value"] for f in step["facts"]}
    total = sum(len(client.get(f"{API}/applications/{a['id']}/repositories").json()) for a in (fresh_demo["source"], fresh_demo["target"]))
    assert facts["repositories scanned"] == f"{total} of {total}"
    assert not [i for i in step["issues"] if "scan" in i]


def test_a_scan_that_failed_is_named_with_its_reason(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    repo = client.get(f"{API}/applications/{fresh_demo['source']['id']}/repositories").json()[0]
    with SessionLocal() as db:
        db.add(RepositorySnapshot(repository_id=repo["id"], status="FAILED", error="could not reach the host"))
        db.commit()
    step = _discovery(client, pid)
    assert f"The last scan of {repo['name']} failed: could not reach the host" in step["issues"]
    assert {f["label"]: f["value"] for f in step["facts"]}["repositories scanned"].split(" of ")[0] != "0"
    # a newer scan that went through replaces the failure
    with SessionLocal() as db:
        db.add(RepositorySnapshot(repository_id=repo["id"], status="COMPLETED"))
        db.commit()
    assert not [i for i in _discovery(client, pid)["issues"] if "failed" in i]
