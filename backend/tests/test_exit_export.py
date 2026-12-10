"""The exit plan as CSV and Markdown, with the analysis and the commits it was read from."""

import csv
import io

from mip.services.exit_export import _safe
from tests.test_exit_plan import _plan

API = "/api/v1"


def test_the_csv_has_a_row_per_feature_and_the_analysis_on_each(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    plan = _plan(client, pid)
    r = client.get(f"{API}/projects/{pid}/exit-plan/export")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == len(plan["items"])
    assert {x["analysis_id"] for x in rows} == {plan["analysis"]["id"]}
    one = next(x for x in rows if x["key"] == "customer.list")
    item = next(i for i in plan["items"] if i["feature_key"] == "customer.list")
    assert (one["verdict"], one["reason"], one["area"]) == (item["verdict"], item["verdict_reason"], item["capability"])


def test_the_markdown_carries_the_numbers_of_the_plan_and_where_they_come_from(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    plan = _plan(client, pid)
    text = client.get(f"{API}/projects/{pid}/exit-plan/export", params={"format": "markdown"}).text
    c = plan["counts"]
    assert text.startswith("# Exit plan: ") and f"- Analysis: `{plan['analysis']['id']}`" in text
    assert f"{c['verdicts']['READY']} of {c['in_scope']} features can move" in text
    assert "## By area" in text and "## Features" in text
    assert sum(1 for line in text.splitlines() if line.startswith("| ") and "customer" in line.lower()) >= 1


def test_a_project_without_an_analysis_exports_what_there_is(client):
    p = client.post(f"{API}/projects", json={"name": "Nothing yet"}).json()
    assert client.get(f"{API}/projects/{p['id']}/exit-plan/export").text.strip().split(",")[0] == "area"
    assert "No analysis yet." in client.get(f"{API}/projects/{p['id']}/exit-plan/export", params={"format": "markdown"}).text
    assert client.get(f"{API}/projects/{p['id']}/exit-plan/export", params={"format": "xml"}).status_code == 422


def test_a_cell_a_spreadsheet_would_read_as_a_formula_is_written_as_text():
    assert [_safe("=1+1"), _safe("+x"), _safe("-x"), _safe("@a"), _safe("plain"), _safe(None)] == ["'=1+1", "'+x", "'-x", "'@a", "plain", ""]
