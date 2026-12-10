"""Gaps of the API, backend and access say which endpoints of B they are about, and where they are."""

API = "/api/v1"


def _gaps(client, pid, category):
    items = [g for g in client.get(f"{API}/projects/{pid}/gaps?limit=500").json()["items"] if g["category"] == category]
    return [client.get(f"{API}/gaps/{g['id']}").json() for g in items]


def test_an_access_gap_names_the_protected_endpoints_of_b_with_their_lines(client, fresh_demo):
    gaps = _gaps(client, fresh_demo["project"]["id"], "SECURITY")
    assert gaps
    named = [g for g in gaps if "In B these endpoints are protected by an access rule, and no endpoint in A is:" in (g["description"] or "")]
    assert named, [g["description"] for g in gaps]
    g = named[0]
    assert "CustomerController.java:" in g["description"] or ".java:" in g["description"] or ".py:" in g["description"]
    assert any(e["kind"] == "API" and e["path"] and e["excerpt"] for e in g["evidence_refs"])


def _mapping(b_endpoints, a_endpoints):
    from types import SimpleNamespace as NS

    target = NS(components={"api_endpoints": a_endpoints})
    return NS(source_feature=NS(components={"api_endpoints": b_endpoints, "data_entities": [], "integrations": []}),
              targets=[NS(target_feature=target)])


def _proposal(category):
    return {"category": category, "description": "d", "evidence": []}


def _ep(method, path, secured=False):
    return {"method": method, "path": path, "file": "src/main/java/CustomerController.java", "line": 12, "secured": secured}


def test_an_api_gap_names_the_methods_a_does_not_offer():
    from mip.agents.gap_analysis import _name_the_missing
    from mip.enums import Dimension

    m = _mapping([_ep("GET", "/c"), _ep("DELETE", "/c/{id}")], [{"method": "GET", "path": "/a"}])
    proposals = [_proposal(Dimension.API)]
    _name_the_missing(m, proposals, 0)
    assert "In B, with no operation of the same HTTP method in A: DELETE /c/{id} (CustomerController.java:12)" in proposals[0]["description"]
    assert proposals[0]["evidence"][0]["excerpt"] == "DELETE /c/{id}" and "GET /c" not in proposals[0]["description"]


def test_a_backend_gap_says_what_serves_the_feature_in_b():
    from mip.agents.gap_analysis import _name_the_missing
    from mip.enums import Dimension

    m = _mapping([_ep("GET", "/c")], [])
    proposals = [_proposal(Dimension.BACKEND)]
    _name_the_missing(m, proposals, 0)
    assert "In B the feature is served by: GET /c (CustomerController.java:12); A has no endpoint for it." in proposals[0]["description"]


def test_nothing_is_added_where_there_is_nothing_to_name():
    from mip.agents.gap_analysis import _name_the_missing
    from mip.enums import Dimension

    m = _mapping([_ep("GET", "/c")], [{"method": "GET", "path": "/a"}])
    proposals = [_proposal(Dimension.API), _proposal(Dimension.SECURITY), _proposal(Dimension.BACKEND)]
    _name_the_missing(m, proposals, 0)
    assert [p["description"] for p in proposals] == ["d", "d", "d"]  # same method in A; nothing protected; A has an endpoint
