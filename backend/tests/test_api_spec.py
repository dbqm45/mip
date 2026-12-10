"""The OpenAPI file of a repository against the code: what the spec declares and the code does not serve, and the other way round."""

import json

import pytest

from mip.services import api_spec
from tests.test_codeowners import API, _analyse, _project

SPEC = {
    "openapi": "3.0.0",
    "paths": {
        "/api/customers": {"get": {}},
        "/api/customers/{customerId}": {"get": {}, "delete": {}},              # the parameter has another name: still the same path
        "/api/customers/{customerId}/history": {"get": {}},
        "/api/customers/{customerId}/addresses": {"get": {}},
        "/api/customers/{customerId}/archive": {"post": {}},                    # declared, not served
        # PUT /api/customers/{id} is served and not declared
    },
}


def test_a_parameter_is_the_same_whatever_it_is_called():
    assert api_spec.key("get", "/Customers/{id}/") == api_spec.key("GET", "/customers/:customer_id") == ("GET", "/customers/{}")
    assert api_spec.key("GET", "/customers/<int:id>") == ("GET", "/customers/{}")


def test_operations_are_read_from_json_and_yaml_and_a_file_that_is_not_a_spec_declares_none():
    ops = api_spec.operations("openapi: 3.0.0\nbasePath: /x\npaths:\n  /a/{id}:\n    get: {}\n    parameters: []\n")
    assert [(o["method"], o["path"]) for o in ops] == [("GET", "/x/a/{id}")]  # a Swagger 2 basePath is part of the path
    assert [(o["method"], o["path"]) for o in api_spec.operations(json.dumps({"swagger": "2.0", "basePath": "/v1", "paths": {"/a": {"post": {}}}}))] == [("POST", "/v1/a")]
    assert api_spec.operations("just: some yaml") == [] and api_spec.operations("{ not json") == []


@pytest.mark.parametrize("name", ["openapi.json", "swagger.json", "openapi.yaml", "openapi-v2.yml"])
def test_which_files_are_specs(name):
    assert api_spec.is_spec_file(f"docs/{name}")


def test_other_files_are_not_specs():
    assert not api_spec.is_spec_file("package.json") and not api_spec.is_spec_file("src/openapi_client.py")


def test_where_the_spec_and_the_code_disagree_there_is_a_gap(client, tmp_path):
    p, apps, source = _project(client, tmp_path, None)
    (source / "openapi.json").write_text(json.dumps(SPEC))
    _analyse(client, p, apps)
    gaps = client.get(f"{API}/projects/{p['id']}/gaps?limit=500").json()["items"]
    detail = [client.get(f"{API}/gaps/{g['id']}").json() for g in gaps]
    text = " ".join(d["description"] or "" for d in detail if "OpenAPI file" in (d["description"] or ""))
    assert "POST /api/customers/{customerId}/archive" in text          # in the spec, not served
    assert "PUT /api/customers/{id}" in text                            # served, not in the spec
    assert "GET /api/customers/{id}" not in text                        # these agree, whatever the parameter is called


def test_without_a_spec_nothing_is_said(client, tmp_path):
    p, apps, _ = _project(client, tmp_path, None)
    _analyse(client, p, apps)
    detail = [client.get(f"{API}/gaps/{g['id']}").json() for g in client.get(f"{API}/projects/{p['id']}/gaps?limit=500").json()["items"]]
    assert not [d for d in detail if "OpenAPI file" in (d["description"] or "")]
