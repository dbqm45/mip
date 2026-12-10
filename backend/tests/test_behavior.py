API = "/api/v1"


def _mapping(client, demo, key):
    items = client.get(f"{API}/projects/{demo['project']['id']}/mappings?limit=500").json()["items"]
    return next(m for m in items if m["source_feature"]["key"] == key)


def test_java_python_and_js_inputs_are_read_from_the_signature():
    from mip.agents.behavior import profile

    java = {"api_endpoints": [{"file": "A.java", "line": 3, "method": "GET", "path": "/c",
                               "snippet": "@GetMapping\npublic List<D> list(@RequestParam(required = false) String name,\n"
                                          "  @RequestParam(required = false) String cityName) { }"},
                              {"file": "A.java", "line": 9, "method": "PUT", "path": "/c/{id}",
                               "snippet": "@PutMapping\npublic D up(@PathVariable Long id, @RequestBody D dto) { }"}]}
    p = profile(java)
    assert set(p["query"]) == {"name", "cityname"} and p["body"] == ("A.java", 9)

    py = {"api_endpoints": [{"file": "a.py", "line": 5, "method": "GET", "path": "/a/{account_id}",
                             "snippet": '@router.get("/a/{account_id}")\ndef get(account_id: int, city: str | None = None, user=Depends(who)):\n    ...'},
                            {"file": "a.py", "line": 12, "method": "POST", "path": "/a",
                             "snippet": '@router.post("")\ndef create(payload: dict, db: Session):\n    ...'}]}
    p = profile(py)
    assert set(p["query"]) == {"city"} and p["body"] == ("a.py", 12)  # path parameters, Depends and db are not inputs

    js = {"api_endpoints": [{"file": "r.js", "line": 4, "method": "GET", "path": "/o",
                             "snippet": "router.get('/o', (req, res) => { const { status, page: p } = req.query; req.query.sort; })"},
                            {"file": "r.js", "line": 8, "method": "POST", "path": "/o", "snippet": "router.post('/o', (req) => req.body)"}]}
    p = profile(js)
    assert set(p["query"]) == {"status", "page", "sort"} and p["body"] == ("r.js", 8)


def test_an_input_b_accepts_and_a_does_not_becomes_a_candidate_difference(client, demo):
    m = _mapping(client, demo, "customer.list")
    found = [f for f in m["findings"] if f.get("origin") == "behavior"]
    assert len(found) == 1 and "'status'" in found[0]["description"]  # B filters by status, A only by name and city
    assert found[0]["source_path"].endswith("CustomerController.java") and found[0]["target_path"].endswith("api.py")
    gaps = client.get(f"{API}/projects/{demo['project']['id']}/gaps?limit=500").json()["items"]
    gap = next(g for g in gaps if g["feature"]["key"] == "customer.list" and g["category"] == "API")
    detail = client.get(f"{API}/gaps/{gap['id']}").json()
    assert "Behavioral differences" in detail["description"] and "status" in detail["description"]


def test_features_with_the_same_inputs_have_no_behavioral_difference(client, demo):
    m = _mapping(client, demo, "customer.details")
    assert not [f for f in m["findings"] if f.get("origin") == "behavior"]


def test_behavioral_step_reports_the_candidates_for_a_person(client, demo):
    wf = client.get(f"{API}/projects/{demo['project']['id']}/assessment-workflow").json()
    step = next(s for s in wf["steps"] if s["key"] == "behavioral")
    assert step["status"] == "COMPLETED" and step["available"]
    assert any(f["label"] == "differences found" and f["value"] >= 1 for f in step["facts"])
    assert step["decisions_required"] and any("status" in i for i in step["issues"])
