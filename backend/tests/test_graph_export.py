"""The architecture graph as Mermaid, Markdown and JSON, tied to the analysis and the commits it was read from."""

API = "/api/v1"


def _get(client, pid, fmt):
    r = client.get(f"{API}/projects/{pid}/architecture-export", params={"format": fmt})
    assert r.status_code == 200, r.text
    return r


def test_the_graph_has_the_services_of_both_sides_and_the_mapped_features_between_them(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    g = _get(client, pid, "json").json()
    assert g["analysis_id"] and {n["side"] for n in g["nodes"]} == {"A", "B"}
    ids = {n["id"] for n in g["nodes"]}
    assert g["edges"] and all(e["from"] in ids and e["to"] in ids and e["features"] >= 1 for e in g["edges"])
    assert all(e["from"].startswith("B:") and e["to"].startswith("A:") for e in g["edges"])


def test_mermaid_says_where_it_comes_from_and_draws_both_sides(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    g = _get(client, pid, "json").json()
    r = _get(client, pid, "mermaid")
    assert r.headers["content-type"].startswith("text/plain")
    text = r.text
    assert text.startswith(f"%% Analysis {g['analysis_id']};") and "flowchart LR" in text
    assert "subgraph B[" in text and "subgraph A[" in text and "-->|" in text
    assert text.count("-->|") == len(g["edges"])


def test_markdown_is_a_document_with_the_diagram_in_it(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    g = _get(client, pid, "json").json()
    text = _get(client, pid, "markdown").text
    assert text.startswith("# Architecture: ") and f"- Analysis: `{g['analysis_id']}`" in text
    assert "## Source (B)" in text and "## Target (A)" in text and "```mermaid\n%% Analysis" in text


def test_a_project_without_an_analysis_exports_an_empty_graph(client):
    p = client.post(f"{API}/projects", json={"name": "Nothing yet"}).json()
    g = _get(client, p["id"], "json").json()
    assert g["analysis_id"] is None and g["nodes"] == [] and g["edges"] == []
    assert "No services." in _get(client, p["id"], "markdown").text


def test_a_name_with_a_quote_does_not_break_the_diagram():
    from mip.services.graph_export import mermaid

    g = {"analysis_id": "x", "source_commits": [], "target_commits": [], "source": 'B "old"', "target": None,
         "nodes": [{"id": "B:svc", "side": "B", "name": 'svc "one"', "features": [], "migrated": 0}], "edges": []}
    line = next(x for x in mermaid(g).splitlines() if x.strip().startswith('subgraph B'))
    assert line == "  subgraph B[\"B 'old' (source)\"]"
