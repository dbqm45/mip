"""What a user can reach in the interface, and in how many clicks; compared between B and A by what the mapping says is the same."""

import pytest

from mip.services import scanner, ui_journey

API = "/api/v1"


# --------------------------------------------------------------------------- what the scan reads in a frontend

@pytest.mark.parametrize("raw, after, expected", [
    ("/api/customers", "", "/api/customers"),
    ("/api/customers/${id}", "", "/api/customers/{}"),
    ("/api/customers/${id}/history?x=1", "", "/api/customers/{}/history"),
    ("https://eva.example.com/api/accounts", "", "/api/accounts"),
    ("/api/customers/", " + id", "/api/customers/{}"),   # the path of one customer, not of the list
    ("/api/customers/", "", "/api/customers"),
    ("/static/app.js", "", None), ("/logo.svg", "", None), ("customers", "", None), ("", "", None),
])
def test_a_path_in_a_call_or_a_link(raw, after, expected):
    assert scanner.ui_path(raw, after) == expected


REACT = '''import axios from 'axios';
export function CustomerList() {
  fetch('/api/customers');
  fetch(`/api/customers/export`, { method: 'POST' });
  axios.put(`/api/customers/${id}`, form);
  navigate(`/customers/${id}`);
  return <Link to="/customers/new">New</Link>;
}
export const Other = () => <a href="/reports">Reports</a>;
'''
ANGULAR = '''export class CustomerListComponent {
  load() { return this.http.get<Customer[]>('/api/customers'); }
  remove(id) { return this.http.delete(`/api/customers/${id}`); }
  open(id) { this.router.navigate(['/customers', id]); }
}
// <a routerLink="/customers/new">New</a>
'''


def _find(arts, kind):
    return [(a.method, a.path, a.extra.get("component")) if kind == "ui_call" else (a.path, a.extra.get("component"))
            for a in arts if a.kind == kind]


def test_a_react_screen_gives_its_components_calls_and_links():
    arts = scanner.ui_artifacts("src/CustomerList.jsx", REACT.splitlines(), None)
    assert [a.name for a in arts if a.kind == "ui_component"] == ["CustomerList", "Other"]
    assert set(_find(arts, "ui_call")) == {("GET", "/api/customers", "CustomerList"), ("POST", "/api/customers/export", "CustomerList"),
                                           ("PUT", "/api/customers/{}", "CustomerList")}
    assert set(_find(arts, "ui_link")) == {("/customers/{}", "CustomerList"), ("/customers/new", "CustomerList"), ("/reports", "Other")}


def test_an_angular_screen_gives_its_calls_and_the_links_it_navigates_to():
    arts = scanner.ui_artifacts("src/customer-list.component.ts", ANGULAR.splitlines(), None)
    assert set(_find(arts, "ui_call")) == {("GET", "/api/customers", "CustomerListComponent"), ("DELETE", "/api/customers/{}", "CustomerListComponent")}
    assert ("/customers", "CustomerListComponent") in _find(arts, "ui_link")   # router.navigate(['/customers', id])


def test_a_link_to_the_api_is_not_a_screen():
    assert not _find(scanner.ui_artifacts("x.jsx", ['export function X() { return <a href="/api/customers">x</a>; }'], None), "ui_link")


@pytest.mark.parametrize("name, is_test", [
    ("src/CustomerEdit.jsx", False), ("src/Submit.tsx", False), ("src/Credit.ts", False), ("src/Limit.java", False),
    ("src/CustomerControllerTest.java", True), ("src/CustomerIT.java", True), ("src/customer.it.ts", True), ("src/a.spec.ts", True),
    ("src/test_a.py", True), ("src/test/Foo.java", True),
])
def test_a_file_that_only_ends_in_it_is_not_a_test(name, is_test):
    assert scanner._is_test_file(name) is is_test


# --------------------------------------------------------------------------- the journeys of the two sides

def test_routes_match_links_whatever_the_parameters_are_called():
    assert ui_journey._same_path("/customers/:id/edit", "/customers/{}/edit")
    assert ui_journey._same_path("/accounts/:accountId", "/accounts/{}")
    assert not ui_journey._same_path("/customers/:id", "/orders/{}")
    assert not ui_journey._same_path("/customers", "/customers/{}")


def _journeys(client, demo):
    return client.get(f"{API}/projects/{demo['project']['id']}/ui-journeys").json()


def test_the_journeys_of_b_follow_the_links_from_the_menu(client, fresh_demo):
    ops = _journeys(client, fresh_demo)["source"]["operations"]
    assert ops["customer.list"]["steps"] == 0 and ops["customer.list"]["journey"] == ["/customers"]
    assert ops["customer.details"]["journey"] == ["/customers", "/customers/:id"]
    assert ops["customer.update"]["journey"] == ["/customers", "/customers/:id", "/customers/:id/edit"] and ops["customer.update"]["steps"] == 2
    assert ops["customer.history"]["steps"] == 2


def test_a_feature_of_b_that_a_has_and_no_screen_of_a_leads_to_is_said(client, fresh_demo):
    j = _journeys(client, fresh_demo)
    by = {c["feature_key"]: c for c in j["compare"]}
    assert by["customer.history"]["verdict"] == "NOT_REACHED" and by["customer.history"]["targets"] == ["account.history"]
    assert by["customer.history"]["source_steps"] == 2 and by["customer.history"]["target_steps"] is None
    for key in ("customer.list", "customer.details", "customer.update"):
        assert by[key]["verdict"] == "REACHED" and by[key]["source_steps"] == by[key]["target_steps"]
    assert by["customer.export"]["verdict"] == "NO_COUNTERPART"  # nothing in A does it: not a matter of the interface
    assert j["counts"] == {"REACHED": 3, "NOT_REACHED": 1, "NO_COUNTERPART": 1} and j["followed"] is True
    assert j["compare"][0]["verdict"] == "NOT_REACHED"  # what needs attention first


def test_a_project_with_no_analysis_has_no_journeys(client):
    p = client.post(f"{API}/projects", json={"name": "Nothing yet"}).json()
    j = client.get(f"{API}/projects/{p['id']}/ui-journeys").json()
    assert j["compare"] == [] and j["followed"] is False and j["source"]["say"] and j["source"]["operations"] == {}

def test_the_journey_step_of_the_workflow_says_what_a_does_not_lead_to(client, fresh_demo):
    wf = client.get(f"{API}/projects/{fresh_demo['project']['id']}/assessment-workflow").json()
    step = next(s for s in wf["steps"] if s["key"] == "journey")
    assert step["available"] and step["status"] == "NEEDS_REVIEW" and not step["partial"]
    facts = {f["label"]: f["value"] for f in step["facts"]}
    assert facts["reached in a"] == 3 and facts["not reached in a"] == 1 and facts["operations users reach in b"] >= 4
    assert any("Customer — change history" in i and "account.history" in i for i in step["issues"])
    assert step["decisions_required"] == ["1 feature(s) that A has can not be reached from its screens."]


def test_without_an_analysis_the_journey_step_has_not_started(client):
    p = client.post(f"{API}/projects", json={"name": "Nothing yet"}).json()
    step = next(s for s in client.get(f"{API}/projects/{p['id']}/assessment-workflow").json()["steps"] if s["key"] == "journey")
    assert step["status"] == "NOT_STARTED" and step["available"]
