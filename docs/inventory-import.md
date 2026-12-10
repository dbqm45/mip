# Importing an inventory table

Some teams keep a table of what an application does: the views and processes, who owns each, what depends on it. The exit
plan can start from that table, with no code analysed at all. Each row becomes a feature of the source application with a
requirement, so it can be given an owner, a sunset blocker answer, questions and an assessment like any other feature.

Open **Exit plan**, press **Import a table**, paste the table (or load a file) and press **Read the table**. Nothing is written
until you press **Import**. The project needs a source application first (Applications & repositories); it needs no
repository.

## The table

The first row holds the column names. Tabs (what a spreadsheet or a wiki page gives when pasted), semicolons and commas are
recognised. Columns are found by what they are called; a column that is not found can be chosen by hand in the reading step.

| Field | Called, for example | What becomes of it |
|---|---|---|
| name (required) | name, feature, functionality, view, process | the name of the feature |
| group | domain, group, area, section | the area (business capability) the feature belongs to |
| owner | owner, owning team, team | the owning team, see below |
| sunset blocker | sunset blocker, sunset | the answer, where nobody has answered yet |
| priority, notes | the same words | kept as written; they decide nothing |
| dependencies | dependencies, depends on | one unverified *prerequisite* per name ("SIM, JDE" gives two), shown on the feature and holding nothing back until a person confirms it |
| kind | kind, type | `view` or `process` |

A column nobody mapped (say "Admin Portal equivalent") is kept as written with the row, so nothing in the table is lost.
A blank group takes the group of the row above, as a merged cell in the source of the table does (this can be switched off).

## What the table says is not what is decided

- **Owner.** `Sparks?` is a guess: the owner is *probable*. `Sparks` is what the table states: *confirmed*. `Sparks / Embers?`
  keeps both names and is probable. The source is recorded as *import*. A person's own entry (Set owner) always beats it.
- **Sunset blocker.** `Yes` and `No` are taken only where nobody has answered, and recorded as a decision with its origin.
  A blank cell, or anything else, leaves it unanswered and is reported.
- **Notes, priority, dependencies** are shown on the feature card as *from the inventory table, not checked*.
- **Scope.** Groups can be left out of scope in the reading step, with one reason written for all of them. The rows stay in the
  list, marked as left out, and can be brought back.

## Importing again

Rows are found by group and name, as the table wrote them. A second import updates the same features and creates no copies. It
does not overrule what a person decided in the meantime: an owner set by hand, a sunset blocker answer, a scope decision, or a
correction of the name, group or kind of a feature (*Correct the feature* on its card). The result says how many it kept.

Because a row is found by its group and name, **a row whose name or group is changed in the table is a new row**, and the old one
stays until somebody leaves it out of scope. To fix a typo, correct it on the feature and leave the table as it is, or correct both:
the feature keeps the name a person gave it.

## Saying that something can move

A row starts as *Not known*: a table says what exists, not whether it can move. Where there is nothing to analyse, a
domain expert records an **assessment** on the feature card (equivalent, equivalent with approved deviations, partial or not
equivalent, with the reasons) and approves the requirement; then it reads *Can move*. The assessment is added to the history
like those of the tool, the newest counts, and it is kept apart from the rule that the tool proposes *equivalent* only after a
passing test.

## The interface to it

```
POST /projects/{id}/inventory     {"table": "...", "dry_run": true}      read it, change nothing (anybody)
POST /projects/{id}/inventory     {"table": "...", "leave_out_groups": ["Customers"], "leave_out_reason": "..."}   (domain expert)
POST /requirements/{id}/assessments   {"outcome": "EQUIVALENT", "rationale": "..."}                              (domain expert)
```

`mapping` (`{"name": "eBO functionality", "owner": "Team"}`), `carry_group` and `default_kind` can be given as well.

## The example

`samples/inventory/ebo-exit-inventory-example.csv` has the shape of the table in EBO-17208: eight domains, 35 rows, owners
with question marks, an empty Sunset Blocker column. **The names of its rows are made up**; it is there to try the import and
is not the real table.
