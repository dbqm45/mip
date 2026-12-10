import os
import shutil
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="mip-test-")
# SQLite file by default; MIP_TEST_DATABASE_URL runs the same tests on another database (CI: PostgreSQL).
os.environ["MIP_DATABASE_URL"] = os.environ.get("MIP_TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["MIP_SYNC_JOBS"] = "true"
os.environ["MIP_WORKDIR"] = f"{_tmp}/work"
os.environ.setdefault("MIP_ALLOW_LOCAL_VERIFICATION", "true")
os.environ.setdefault("MIP_GITHUB_WEBHOOK_SECRET", "test-secret")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from mip.db import engine, init_db  # noqa: E402
from mip.main import app  # noqa: E402

init_db()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _build_demo(client, name: str):
    p = client.post("/api/v1/projects", json={"name": name}).json()
    b = client.post(f"/api/v1/projects/{p['id']}/applications", json={"name": "B", "role": "SOURCE"}).json()
    a = client.post(f"/api/v1/projects/{p['id']}/applications", json={"name": "A", "role": "TARGET"}).json()
    repos = {}
    for app_, items in ((b, [("customer-service", "samples/app-b/customer-service", "BACKEND"),
                             ("order-service", "samples/app-b/order-service", "BACKEND"),
                             ("reporting-service", "samples/app-b/reporting-service", "BACKEND"),
                             ("b-frontend", "samples/app-b/frontend", "FRONTEND")]),
                        (a, [("account-service", "samples/app-a/account-service", "BACKEND"),
                             ("profile-service", "samples/app-a/profile-service", "BACKEND"),
                             ("order-management", "samples/app-a/order-management", "BACKEND"),
                             ("a-frontend", "samples/app-a/frontend", "FRONTEND")])):
        for name, path, kind in items:
            r = client.post(f"/api/v1/applications/{app_['id']}/repositories",
                            json={"name": name, "provider_url": path, "kind": kind})
            assert r.status_code == 201, r.text
            repos[name] = r.json()
    res = client.post(f"/api/v1/projects/{p['id']}/analyses",
                      json={"source_application_id": b["id"], "target_application_id": a["id"]})
    assert res.status_code == 202, res.text
    return {"project": p, "source": b, "target": a, "repos": repos, "analysis_id": res.json()["analysis_id"]}


@pytest.fixture(scope="session")
def demo(client):
    """Project with sample apps B (source) and A (target), analysed once. Shared by the whole session: do not leave it changed."""
    return _build_demo(client, "Test B→A")


@pytest.fixture()
def fresh_demo(client):
    """The same project, made anew for one test, for tests that decide things the other tests must not see."""
    return _build_demo(client, "Test B→A (own)")


def pytest_sessionfinish(session, exitstatus):
    """The directory made above (database file, clones) is not left behind in the temporary directory."""
    engine.dispose()  # on Windows an open database file cannot be deleted
    shutil.rmtree(_tmp, ignore_errors=True)
