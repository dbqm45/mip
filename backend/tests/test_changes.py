import hashlib
import hmac
import json

API = "/api/v1"
SECRET = "test-secret"


def _push(client, clone_url, *, delivery="d-1", ref="refs/heads/main", sign=True, event="push", secret=SECRET):
    body = json.dumps({"ref": ref, "after": "a" * 40, "repository": {"clone_url": clone_url},
                       "pusher": {"name": "dev"}, "head_commit": {"message": "Add loyalty points\n\nmore"}}).encode()
    headers = {"X-GitHub-Event": event, "X-GitHub-Delivery": delivery, "Content-Type": "application/json"}
    if sign:
        headers["X-Hub-Signature-256"] = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(f"{API}/webhooks/github", content=body, headers=headers)


def test_urls_are_compared_whatever_form_they_have():
    from mip.services.changes import normalize_url as n

    forms = ["https://github.com/Acme/Orders.git", "git@github.com:acme/orders.git", "ssh://git@github.com/acme/orders",
             "https://github.com/acme/orders/", "github.com/acme/orders"]
    assert len({n(f) for f in forms}) == 1


def test_the_webhook_is_off_without_a_secret_and_checks_the_signature(client, demo, monkeypatch):
    from mip.api import changes

    url = "samples/app-a/account-service"
    assert _push(client, url, sign=False).status_code == 401
    assert _push(client, url, secret="wrong").status_code == 401
    monkeypatch.setattr(changes, "_secret", lambda: "")
    assert _push(client, url).status_code == 503
    monkeypatch.undo()
    assert client.post(f"{API}/webhooks/github", content=b"{}", headers={
        "X-GitHub-Event": "ping", "X-Hub-Signature-256": "sha256=" + hmac.new(SECRET.encode(), b"{}", hashlib.sha256).hexdigest()}).json() == {"ok": True}


def test_a_push_is_recorded_once_and_unrelated_pushes_are_ignored(client, demo):
    pid = demo["project"]["id"]
    before = client.get(f"{API}/projects/{pid}/changes").json()["pending"]
    r = _push(client, "samples/app-a/account-service", delivery="d-1")
    # the same repository can be tracked by more than one project (the demo project uses the same samples): one change each
    assert r.status_code == 200 and r.json()["recorded"] >= 1
    assert _push(client, "samples/app-a/account-service", delivery="d-1").json()["recorded"] == 0  # redelivery
    assert _push(client, "https://github.com/someone/else.git", delivery="d-2").json()["ignored"] == "no analysed repository matches"
    assert _push(client, "samples/app-a/account-service", delivery="d-3", ref="refs/tags/v1").json()["ignored"] == "not a push to a branch"
    after = client.get(f"{API}/projects/{pid}/changes").json()
    assert after["pending"]["target"] == before["target"] + 1 and after["pending"]["source"] == before["source"]
    assert "account-service" in after["repositories"] and after["items"][0]["message"] == "Add loyalty points"


def test_refresh_rescans_only_the_changed_repository_and_marks_the_changes_handled(client, demo):
    pid = demo["project"]["id"]
    repos = demo["repos"]
    count = lambda name: len(client.get(f"{API}/repositories/{repos[name]['id']}/snapshots").json())  # noqa: E731
    changed, untouched = count("account-service"), count("order-service")
    r = client.post(f"{API}/projects/{pid}/refresh", headers={"X-User": "expert"})
    assert r.status_code == 202, r.text
    run = client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()
    assert run["status"] == "COMPLETED", run["error"]
    assert run["config"]["trigger"] == "repository_changes"
    assert count("account-service") == changed + 1 and count("order-service") == untouched  # incremental: only what changed
    assert client.get(f"{API}/projects/{pid}/changes").json()["pending"] == {"source": 0, "target": 0}
    again = client.post(f"{API}/projects/{pid}/refresh")
    assert again.status_code == 409 and again.json()["error"]["code"] == "nothing_to_refresh"


def test_the_timeline_tells_what_happened_newest_first(client, demo):
    pid = demo["project"]["id"]
    events = client.get(f"{API}/projects/{pid}/timeline").json()
    assert [e["at"] for e in events] == sorted((e["at"] for e in events), reverse=True)
    kinds = {e["kind"] for e in events}
    assert {"analysis", "change", "decision"} <= kinds
    refreshed = next(e for e in events if e["title"] == "Analysis after repository changes")
    assert "changed" in refreshed["detail"] or "Same commits" in refreshed["detail"]
    decided = next(e for e in events if e["kind"] == "decision")
    assert decided["decision"] and decided["subject"]  # the decision code and the decided feature, for the state badge
    push = next(e for e in events if e["kind"] == "change")
    assert "account-service" in push["title"] and push["analysis_id"]  # linked to the analysis that took it in
    assert client.get(f"{API}/projects/{pid}/timeline?limit=2").json().__len__() == 2
