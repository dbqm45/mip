"""Metrics for Prometheus: bounded labels, served apart from the API, and what they count."""

import socket
import urllib.request
from datetime import timedelta

import pytest
from prometheus_client import REGISTRY, generate_latest

from mip import metrics
from mip.db import SessionLocal
from mip.enums import JobStatus
from mip.models import AnalysisRun, utcnow
from mip.services import liveness

API = "/api/v1"


def sample(name: str, **labels) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def scrape() -> str:
    return generate_latest().decode()


# --------------------------------------------------------------------------- requests

def test_a_request_is_counted_by_the_route_template_not_by_the_path(client, demo):
    route = f"{API}/projects/{{project_id}}"
    before = sample("mip_http_requests_total", method="GET", route=route, status="200")
    client.get(f"{API}/projects/{demo['project']['id']}")
    assert sample("mip_http_requests_total", method="GET", route=route, status="200") == before + 1
    assert demo["project"]["id"] not in scrape(), "an id in a label would make a series of every project"


def test_whatever_is_asked_for_cannot_make_new_series(client):
    before = sample("mip_http_requests_total", method="GET", route="unmatched", status="404")
    for i in range(5):
        client.get(f"/no/such/path/{i}?token=SECRET-VALUE")
    assert sample("mip_http_requests_total", method="GET", route="unmatched", status="404") == before + 5
    text = scrape()
    assert "no/such/path" not in text and "SECRET-VALUE" not in text


def test_the_duration_of_a_request_is_observed(client):
    route = f"{API}/projects"
    before = sample("mip_http_request_duration_seconds_count", method="GET", route=route)
    client.get(route)
    assert sample("mip_http_request_duration_seconds_count", method="GET", route=route) == before + 1
    assert sample("mip_http_request_duration_seconds_sum", method="GET", route=route) > 0


def test_the_api_does_not_serve_the_metrics(client):
    # the API is behind the load balancer: the metrics have a port of their own
    assert client.get("/metrics").status_code == 404
    assert client.get(f"{API}/metrics").status_code == 404


# --------------------------------------------------------------------------- jobs

def test_a_finished_job_is_counted_with_its_duration():
    before = sample("mip_jobs_finished_total", kind="scan", outcome="completed")
    count_before = sample("mip_job_duration_seconds_count", kind="scan")
    metrics.job_finished("scan", "COMPLETED", 2.5)
    assert sample("mip_jobs_finished_total", kind="scan", outcome="completed") == before + 1
    assert sample("mip_job_duration_seconds_count", kind="scan") == count_before + 1


@pytest.fixture
def active_run(demo):
    with SessionLocal() as db:
        run = AnalysisRun(project_id=demo["project"]["id"], source_application_id=demo["source"]["id"],
                          target_application_id=demo["target"]["id"], status=JobStatus.RUNNING)
        db.add(run)
        db.commit()
        run_id = run.id
    yield run_id
    with SessionLocal() as db:
        db.delete(db.get(AnalysisRun, run_id))
        db.commit()


def test_active_jobs_come_from_the_database(active_run):
    assert sample("mip_jobs_active", kind="analysis", state="running") >= 1
    assert sample("mip_jobs_active", kind="scan", state="queued") >= 0  # present for every kind and state
    for kind in ("analysis", "scan", "verification"):
        for state in ("queued", "running"):
            assert f'mip_jobs_active{{kind="{kind}",state="{state}"}}' in scrape()


def test_an_interrupted_job_is_counted(active_run):
    before = sample("mip_jobs_finished_total", kind="analysis", outcome="interrupted")
    with SessionLocal() as db:
        run = db.get(AnalysisRun, active_run)
        run.owner, run.heartbeat_at = "a-server-that-has-stopped", utcnow() - timedelta(minutes=10)
        db.commit()
        liveness.recover_interrupted(db)
    assert sample("mip_jobs_finished_total", kind="analysis", outcome="interrupted") == before + 1


# --------------------------------------------------------------------------- the model

def test_the_totals_of_an_analysis_are_added_to_the_counters():
    names = ["mip_llm_calls_total", "mip_llm_failures_total", "mip_llm_cost_usd_total", "mip_llm_cost_incomplete_total"]
    before = {n: sample(n) for n in names}
    tokens_before = {k: sample("mip_llm_tokens_total", kind=k) for k in ("input", "output", "cache_read", "cache_write")}
    metrics.record_llm({"calls": 12, "failures": 2, "cost_usd": 0.5, "cost_complete": False,
                        "usage": {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 3000, "cache_creation_input_tokens": 40}})
    assert sample("mip_llm_calls_total") == before["mip_llm_calls_total"] + 12
    assert sample("mip_llm_failures_total") == before["mip_llm_failures_total"] + 2
    assert sample("mip_llm_cost_usd_total") == pytest.approx(before["mip_llm_cost_usd_total"] + 0.5)
    assert sample("mip_llm_cost_incomplete_total") == before["mip_llm_cost_incomplete_total"] + 1
    for kind, added in {"input": 1000, "output": 200, "cache_read": 3000, "cache_write": 40}.items():
        assert sample("mip_llm_tokens_total", kind=kind) == tokens_before[kind] + added


def test_a_summary_with_nothing_in_it_does_not_break_the_counters():
    metrics.record_llm({})  # an analysis that used no model


def test_a_real_analysis_feeds_the_counters(client):
    """The whole path: an analysis with the offline stand-in of the model, on a project of its own."""
    project = client.post(f"{API}/projects", json={"name": "metrics probe"}).json()
    try:
        apps = {}
        for role, repo_name, path in (("SOURCE", "customer-service", "samples/app-b/customer-service"),
                                      ("TARGET", "account-service", "samples/app-a/account-service")):
            app = client.post(f"{API}/projects/{project['id']}/applications", json={"name": role, "role": role}).json()
            client.post(f"{API}/applications/{app['id']}/repositories", json={"name": repo_name, "provider_url": path, "kind": "BACKEND"})
            apps[role] = app
        calls, done = sample("mip_llm_calls_total"), sample("mip_jobs_finished_total", kind="analysis", outcome="completed")
        seconds = sample("mip_job_duration_seconds_count", kind="analysis")
        r = client.post(f"{API}/projects/{project['id']}/analyses", json={
            "source_application_id": apps["SOURCE"]["id"], "target_application_id": apps["TARGET"]["id"], "mapping_provider": "demo"})
        assert r.status_code == 202, r.text
        assert client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()["status"] == "COMPLETED"
        assert sample("mip_jobs_finished_total", kind="analysis", outcome="completed") == done + 1
        assert sample("mip_job_duration_seconds_count", kind="analysis") == seconds + 1
        assert sample("mip_llm_calls_total") > calls, "the model stage reported its calls"
    finally:
        client.delete(f"{API}/projects/{project['id']}")

def test_importing_the_metrics_does_not_ask_the_database_anything(tmp_path):
    """The registry used to call collect() when the collector was registered: at import, before the database exists,
    which wrote a warning with a traceback (plain text, before the logging is set up) at every first start."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    env = {**os.environ, "MIP_DATABASE_URL": f"sqlite:///{(tmp_path / 'never-created.db').as_posix()}"}
    backend = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, "-c", "import mip.metrics"], cwd=backend, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout == "" and r.stderr == "", (r.stdout, r.stderr)
    assert not (tmp_path / "never-created.db").exists(), "it did not even touch the database"

# --------------------------------------------------------------------------- the server

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_the_metrics_are_served_on_a_port_of_their_own():
    port = _free_port()
    try:
        assert metrics.start_server(port, host="127.0.0.1") == port
        body = urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5).read().decode()
        assert "mip_http_requests_total" in body and "mip_jobs_active" in body and "mip_build_info" in body
        assert 'version="dev"' in body or "mip_build_info{" in body
        assert metrics.start_server(port, host="127.0.0.1") == port  # a second start does not start another server
    finally:
        metrics.stop_server()
    with pytest.raises(OSError):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=2)


def test_port_zero_means_not_served():
    assert metrics.start_server(0) is None
