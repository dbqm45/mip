# The exit plan: can the old application be switched off?

The **Exit plan** screen answers, for anybody and not only for engineers: *what of the old application can move to the new one,
what stands, who does it wait for, and how far is the date.* It works from a table your team already keeps, from an analysis of
the code, or from both. This page is how to use it. The reasons behind it are in [`plan.md`](plan.md) (in Polish).

## 1. Start from a table

You need a table of the views and processes of the old application, one row each, with a header row. Owners, groups,
priorities, dependencies and notes help but are not required: only the **name** is.

1. **Make a project of its own.** On the list of projects choose *New project*, name it (for example "eBO exit"), and tick
   **I have a table of the views and processes, and no code to analyse yet**. The form then asks only for the name of the old
   application (for example "eBO"): no repository, no target application, no analysis. Use a project of its own and not one that
   already has code analysed: the rows of the table would be mapped to that code by the next analysis, and that muddies the result.
2. **Create the project.** It opens on the **Exit plan**, which says there is nothing to read yet.
3. Press **Import a table**. Paste the table (copying from a spreadsheet, a wiki page or a design board works) or load a CSV file,
   and press **Read the table**. Nothing is written yet.
4. **Check what it read.** It says how many rows and groups, which column it took for what, how many owners are guesses (a
   question mark after the name), and lists problems row by row. If a column was taken wrongly, choose the right one in the
   list; it reads the table again.
5. **Leave out what is not yours.** Tick the groups that another team owns (they stay in the list, marked as left out, and can be
   brought back) and write one reason for all of them.
6. **Press Import.** Each row is now a feature with an owner and a requirement. Importing the same table again changes no row
   twice and keeps what people decided in the meantime. How the columns are read: [`inventory-import.md`](inventory-import.md).

## 2. Say what can move

A row starts as **Not known**: a table says what exists, not whether it can move. Open a row (click it) to get its card. The
buttons below are for a **domain expert** (in the local sign-in, tick *MIP Experts* in the menu; see [`local.md`](local.md)).

| You want to say | Use | Notes |
|---|---|---|
| who owns it | **Set owner** | say how sure you are: *confirmed*, or *probable* (a guess). A feature found in the code gets its owner from the `CODEOWNERS` file of its repository, and the card says so; what a person sets beats the file |
| whether it stops the old application from being switched off | **Answer sunset blocker** | *yes* or *no* needs the reason it rests on; *not known* is an answer too |
| it is not for this team, or a row should not be there | **Leave out of scope** | a reason is required; it can be brought back |
| the name, the group or the kind (view or process) is wrong | **Correct the feature** | for a feature added by hand or imported; one found in the code can only have its kind corrected. A correction stays when the table is imported again |
| how far the new application does the same | **Record an assessment** | with reasons; then **Approve requirement**; then it reads *Can move* |
| it differs by context (Transit, Home, Workplace) | **Add a variant** | judge each one; the feature can move only where **every** variant can |
| somebody has to answer first | **Ask a question** | put it to a person or a team; a question that holds the feature back shows who it waits for |
| it needs other work to be done first | **Add a prerequisite** | another requirement, or another team's work; mark that work done when it is |
| who uses it | **Add a group of users** | read or write, and how sure you are |

Everything is written to the history of the feature (*Decisions* at the bottom of the card), with who and when. Nothing is
overwritten: a later answer is added, and the earlier one stays.

## 3. Read the plan

The screen is built from what people said, and says so:

- **The sentence at the top**: "3 of 32 features can move, 20 need assessment, 1 is blocked and 8 are not known yet."
- **The verdicts**: *Can move*, *Needs assessment* (with who it waits for or what is missing), *Blocked*, *Not known*, *Out of scope*.
  *Not known* is an answer, not an error, and is never turned into *Can move*.
- **Threaten the deadline**: a feature that cannot move yet and is **not** said to be harmless for the switch-off. A sunset blocker
  nobody has answered counts as a threat: silence is not an answer. This is a reading, not a forecast of dates.
- **By domain**, **Waiting for** (who holds what back) and the list of features, which can be filtered and whose filters stay in the
  address.
- **Set deadline** gives the distance to the date the switch-off is aimed at ("100 days left").

A prerequisite or a user group says *how sure* its author was. A **stated or assumed** prerequisite that is still open holds a
feature back; an **unverified** one is a lead nobody has checked, so it is shown and holds nothing back until somebody confirms it.

Readiness for the switch-off (the *Readiness* screen) includes a criterion "Every feature in scope is classified": every one has a
verdict, a sunset blocker answer and, if it still needs work, an owner. That is what the question in EBO-17208 asks for.

## 4. Looking after the local database

The application brings its database up to date by itself when it starts. To do it on purpose, and to keep a copy:

1. Stop the application.
2. Copy `backend/mip-dev.db` **together with** `backend/mip-dev.db-wal` and `backend/mip-dev.db-shm` somewhere safe (the three
   belong together).
3. In `backend/`, with the database named: `MIP_DATABASE_URL=sqlite:///<path>/mip-dev.db python -m mip.migrate`, then
   `python -m mip.migrate check`, which must say nothing is wrong.

To go back, put the three files back. More: [`database-migrations.md`](database-migrations.md).

## 5. When something looks wrong

- *"Add the source application first"* when importing: step 2 above.
- *"No column holds the names"*: the header row has no column called name, feature, functionality, view or process. Name the column
  in the reading step.
- A row got the group of the row above: that is how a merged cell in the source of the table is read. Untick *A blank group takes
  the group of the row above* to turn it off.
- A button is greyed out: it is for a domain expert; the reason is in its tooltip.
- A feature reads *Not known* after you imported it: that is right until somebody records an assessment.
