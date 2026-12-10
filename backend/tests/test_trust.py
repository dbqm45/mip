"""How far an edge of the mapping and a piece of evidence can be trusted, in words."""

import pytest

from mip.services.trust import source_type
from tests.test_decision_carry import _decide, _mapping, _reanalyse, _tamper

API = "/api/v1"


@pytest.mark.parametrize("kind, path, expected", [
    ("API", "src/main/java/CustomerController.java", "code"), ("SCHEMA", "db/schema.sql", "code"), ("CODE", "app.py", "code"),
    ("API", "docs/openapi.json", "specification"), ("API", "swagger-v2.yaml", "specification"),
    ("CODE", "config/application.yml", "configuration"), ("CODE", ".env.local", "configuration"),
    ("DOC", "README.md", "documentation"), ("TEST", "tests/test_x.py", "test"), ("RUN", "x", "test"),
])
def test_where_a_piece_of_evidence_comes_from(kind, path, expected):
    assert source_type(kind, path) == expected


def test_a_mapping_nobody_decided_is_inferred_unless_the_code_argues_with_it(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    items = client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
    assert {m["edge_status"] for m in items} <= {"INFERRED", "CONFLICTING", "CONFIRMED"}
    for m in items:
        heavy = any(f.get("severity") in ("HIGH", "CRITICAL") for f in m["findings"])
        if m["review_status"] in ("PENDING", "NOT_REQUIRED"):
            assert m["edge_status"] == ("CONFLICTING" if heavy else "INFERRED")


def test_a_decision_confirms_a_rejection_conflicts_and_the_analysis_sending_it_back_conflicts(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    assert _decide(client, m["id"])["edge_status"] == "CONFIRMED"
    assert _decide(client, m["id"], "REJECT_MAPPING")["edge_status"] == "CONFLICTING"
    _decide(client, m["id"])
    _tamper(m["source_feature"]["id"], ["profile.old-target"])
    _reanalyse(client, fresh_demo)
    assert _mapping(client, pid)["edge_status"] == "CONFLICTING"


def test_the_evidence_of_a_mapping_carries_where_it_comes_from(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    detail = client.get(f"{API}/mappings/{m['id']}").json()
    assert detail["source_evidence"] and all(e["source_type"] in ("code", "specification", "configuration", "documentation", "test")
                                             for e in detail["source_evidence"])
