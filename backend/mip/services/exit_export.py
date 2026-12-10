"""The exit plan as a file to hand on: CSV for a spreadsheet, Markdown for a document (todo #25).

A tech lead or a delivery manager reads this without the tool. So each export says which analysis it comes from and the commits that
were read, and has the same words and the same numbers as the exit plan on screen: it is built from it, not counted again.
"""

from __future__ import annotations

import csv
import io
from typing import Any

from sqlalchemy.orm import Session

from ..models import Project
from . import exit_plan

COLUMNS = ["area", "feature", "key", "verdict", "reason", "sunset_blocker", "owner", "owner_certainty", "open_questions",
           "threatens_deadline", "users", "usage", "waiting_for", "analysis_id"]


def _safe(value: Any) -> str:
    """A cell that a spreadsheet would read as a formula is written as text."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def _row(i: dict[str, Any], analysis_id: str | None) -> dict[str, str]:
    return {
        "area": i["capability"] or "", "feature": i["feature"], "key": i["feature_key"], "verdict": i["verdict"],
        "reason": i["verdict_reason"] or "", "sunset_blocker": i["sunset_blocker"], "owner": i["owner_team"] or "",
        "owner_certainty": i["owner_certainty"], "open_questions": str(i["open_questions"]),
        "threatens_deadline": "yes" if i["at_risk"] else "no",
        "users": "; ".join(f"{u['user_group']} ({u['access'].lower()}, {u['certainty'].lower()})" for u in i["users"]),
        "usage": f"{i['usage']['said']} ({i['usage']['certainty'].lower()})" if i.get("usage") else "",
        "waiting_for": "; ".join(p["title"] for p in i["prerequisites"] if p["holds"]),
        "analysis_id": analysis_id or "",
    }


def csv_text(db: Session, project: Project) -> str:
    plan = exit_plan.build(db, project)
    aid = (plan["analysis"] or {}).get("id")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS)
    w.writeheader()
    w.writerows({k: _safe(v) for k, v in _row(i, aid).items()} for i in plan["items"])
    return buf.getvalue()


def markdown_text(db: Session, project: Project) -> str:
    plan = exit_plan.build(db, project)
    a, c = plan["analysis"], plan["counts"]
    out = [f"# Exit plan: {project.name}", ""]
    if a:
        out += [f"- Analysis: `{a['id']}`", f"- Source commits: {', '.join(map(str, a['source_commits'])) or 'none'}",
                f"- Target commits: {', '.join(map(str, a['target_commits'])) or 'none'}"]
    else:
        out.append("- No analysis yet.")
    if plan["deadline"]:
        left = plan["days_left"]
        out.append(f"- Deadline: {plan['deadline']}" + (f" ({left} days left)" if left is not None and left >= 0 else " (passed)" if left is not None else ""))
    v = c["verdicts"]
    out += ["", f"{v['READY']} of {c['in_scope']} features can move, {v['NEEDS_WORK']} need work, {v['BLOCKED']} are blocked, "
                f"{v['UNKNOWN']} are not known yet; {c['out_of_scope']} are out of scope. {c['at_risk']} threaten the deadline.", ""]
    out += ["## By area", "", "| Area | Features | Can move | Needs work | Blocked | Not known | Threaten the deadline |", "| --- | --- | --- | --- | --- | --- | --- |"]
    out += [f"| {g['name'] or 'No area'} | {g['in_scope']} | {g['verdicts']['READY']} | {g['verdicts']['NEEDS_WORK']} | {g['verdicts']['BLOCKED']} "
            f"| {g['verdicts']['UNKNOWN']} | {g['at_risk']} |" for g in plan["groups"]]
    out += ["", "## Waiting for", ""]
    out += [f"- **{w['who']}**: {w['count']} features" + (f", {w['at_risk']} at risk" if w["at_risk"] else "") for w in plan["waiting"]] or ["Nobody holds anything back."]
    out += ["", "## Features", "", "| Feature | Area | Verdict | Switch-off blocker | Owner | Reason |", "| --- | --- | --- | --- | --- | --- |"]
    for i in plan["items"]:
        reason = (i["verdict_reason"] or "").replace("|", "/").replace("\n", " ")
        out.append(f"| {i['feature']} | {i['capability'] or ''} | {i['verdict']} | {i['sunset_blocker']} | {i['owner_team'] or ''} | {reason} |")
    return "\n".join(out) + "\n"
