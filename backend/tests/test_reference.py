API = "/api/v1"
ROWS = [{"name": "Search customers", "area": "Customers"}, {"name": "Export customers to file"},
        {"name": "View customer change history"}, {"name": "Sunset the fax gateway", "description": "Legacy fax channel"}]


def _import(client, pid, **body):
    return client.post(f"{API}/projects/{pid}/reference-rows", json=body, headers={"X-User": "expert"})


def _fresh(client, demo):
    """The demo project is shared between test files, so every test starts by replacing the rows."""
    r = _import(client, demo["project"]["id"], rows=ROWS, replace=True)
    assert r.status_code == 200, r.text
    return r.json()


def _row(report, name):
    return next(i for i in report["items"] if i["name"] == name)


def test_rows_are_matched_to_features_by_meaning_not_by_wording(client, demo):
    rep = _fresh(client, demo)
    assert rep["rows"] == 4 and rep["added"] == 4
    assert _row(rep, "Search customers")["feature"]["key"] == "customer.list"          # search ~ list
    assert _row(rep, "Export customers to file")["feature"]["key"] == "customer.export"
    assert _row(rep, "View customer change history")["feature"]["key"] == "customer.history"
    assert _row(rep, "Sunset the fax gateway")["status"] == "MISSING"
    assert (rep["found"], rep["missing"], rep["coverage"]) == (3, 1, 0.75)
    assert rep["meets_target"] is False and rep["target"] == 0.9
    assert rep["extra"] > 0 and {"id", "name", "key"} <= set(rep["extras"][0])        # found in code, absent from the list


def test_a_difference_is_shown_as_a_result_and_a_person_can_overrule_either_side(client, demo):
    pid = demo["project"]["id"]
    rep = _fresh(client, demo)
    fax = _row(rep, "Sunset the fax gateway")
    feats = {f["key"]: f for f in client.get(f"{API}/applications/{demo['source']['id']}/features?limit=500").json()["items"]}
    # the tool matched this row, but the expert says it is not there
    export = _row(rep, "Export customers to file")
    rep = client.patch(f"{API}/reference-rows/{export['id']}", json={"none": True}, headers={"X-User": "expert"}).json()
    assert _row(rep, "Export customers to file")["status"] == "MISSING" and _row(rep, "Export customers to file")["how"] == "manual"
    # and the other way round: a row the tool missed is linked by hand
    rep = client.patch(f"{API}/reference-rows/{fax['id']}", json={"feature_id": feats["order.cancel"]["id"]}).json()
    assert _row(rep, "Sunset the fax gateway")["feature"]["key"] == "order.cancel" and _row(rep, "Sunset the fax gateway")["how"] == "manual"
    rep = client.patch(f"{API}/reference-rows/{fax['id']}", json={"clear": True}).json()
    assert _row(rep, "Sunset the fax gateway")["status"] == "MISSING" and _row(rep, "Sunset the fax gateway")["how"] == "auto"
    assert client.patch(f"{API}/reference-rows/{fax['id']}", json={}).status_code == 422
    assert client.get(f"{API}/projects/{pid}/reference-coverage").json()["found"] == 2


def test_csv_import_with_header_semicolons_and_duplicates(client, demo):
    pid = demo["project"]["id"]
    r = _import(client, pid, csv="name;description;area\nSearch customers;find a customer;Customers\nCancel order;;Orders\n", replace=True)
    assert r.json()["added"] == 2 and r.json()["rows"] == 2
    again = _import(client, pid, csv="Search customers\nGenerate report\n")  # no header: first column is the name; duplicate skipped
    assert again.json()["added"] == 1 and again.json()["rows"] == 3
    assert _row(again.json(), "Cancel order")["feature"]["key"] == "order.cancel"
    assert _import(client, pid, csv="   ").status_code == 422


def test_without_rows_there_is_no_coverage_and_rows_can_be_deleted(client, demo):
    p = client.post(f"{API}/projects", json={"name": "No rows"}).json()
    rep = client.get(f"{API}/projects/{p['id']}/reference-coverage").json()
    assert rep["rows"] == 0 and rep["coverage"] is None and rep["meets_target"] is None
    rep = _fresh(client, demo)
    assert client.delete(f"{API}/reference-rows/{rep['items'][0]['id']}").status_code == 204
    assert client.get(f"{API}/projects/{demo['project']['id']}/reference-coverage").json()["rows"] == 3
