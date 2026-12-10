"""A data or integration gap names what is missing, with where it is in B."""

API = "/api/v1"


def test_a_data_gap_names_the_entity_that_has_no_counterpart(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    gaps = [g for g in client.get(f"{API}/projects/{pid}/gaps?limit=500").json()["items"] if g["category"] == "DATA"]
    assert gaps
    detail = client.get(f"{API}/gaps/{gaps[0]['id']}").json()
    assert "In B, with no entity of the same name in A: Customer (table CUSTOMER)" in detail["description"]
    assert any(e["kind"] == "SCHEMA" and e["excerpt"] == "Customer" for e in detail["evidence_refs"])

