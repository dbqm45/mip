"""What a step of the workflow stands on: a few pieces of evidence, with the feature each belongs to."""

API = "/api/v1"


def _steps(client, pid):
    return {s["key"]: s for s in client.get(f"{API}/projects/{pid}/assessment-workflow").json()["steps"]}


def test_the_discovery_step_shows_what_features_were_found_from(client, fresh_demo):
    ev = _steps(client, fresh_demo["project"]["id"])["discovery"]["evidence"]
    assert 0 < len(ev) <= 5
    assert len({e["feature"] for e in ev}) == len(ev)  # a piece for each of different features
    for e in ev:
        assert e["path"] and e["kind"] and e["source_type"] in ("code", "specification", "configuration", "documentation", "test")


def test_the_structural_step_shows_the_evidence_of_open_gaps(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    ev = _steps(client, pid)["structural"]["evidence"]
    assert ev and all(e["path"] and e["feature"] for e in ev)
    gap_paths = {r["path"] for g in client.get(f"{API}/projects/{pid}/gaps?limit=500").json()["items"]
                 for r in client.get(f"{API}/gaps/{g['id']}").json()["evidence_refs"]}
    assert {e["path"] for e in ev} <= gap_paths


def test_the_mapping_step_names_the_features_it_maps(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    ev = _steps(client, pid)["mapping"]["evidence"]
    names = {m["source_feature"]["name"] for m in client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]}
    assert ev and {e["feature"] for e in ev} <= names


def test_a_step_that_stands_on_no_file_has_none(client, fresh_demo):
    steps = _steps(client, fresh_demo["project"]["id"])
    assert steps["assessment"]["evidence"] == [] and steps["journey"]["evidence"] == []
