# Database migrations

The schema of the database is described by the models in `backend/mip/models.py`. The steps that take a database from one schema to the next are migrations (Alembic) in `backend/mip/migrations/versions/`.

## What happens when the application starts

| The database is | What happens |
|---|---|
| empty | all migrations run |
| from before migrations existed (made by `create_all`, even by a much older version) | the tables and columns that are missing are put in, as every start used to do, which makes it the schema of the models, and the database is adopted at the newest revision (so no migration runs on it). Its data is kept |
| under migrations | the migrations it lacks run |

Several servers can start together (a rolling deploy starts a new task while the old one runs). On PostgreSQL the whole step runs under an advisory lock: one migrates, the others wait and then find nothing to do.

`MIP_MIGRATE_ON_START=false` makes the application only **check** that the database is at the newest schema, and refuse to start if it is not. Use it when the deployment migrates in a step of its own.

## Changing the schema

1. Change the model in `models.py`.
2. Write the migration: `python -m mip.migrate new "what changed"` (run it in `backend/`). It compares the models with a database at the newest schema and writes `versions/NNNN_what_changed.py`.
3. **Read it.** Autogenerate does not see everything (a renamed column looks like a drop and an add; a data change is never written). Add what is missing by hand.
4. Run the tests. One of them checks that the migrations lead to exactly the schema of the models, on SQLite and, in CI, on PostgreSQL 18; a model changed without a migration fails it.

Keep every migration **backwards compatible with the previous version of the application** (add a column as nullable, drop a column only one release after the code stopped using it). A rollback of a deployment replaces the image, not the database, so the old code has to work on the new schema for a while.

## The command line

Run in `backend/`, against the database of `MIP_DATABASE_URL` (or the platform's `DB_URL`, `DB_USERNAME`, `DB_PASSWORD`):

```
python -m mip.migrate               # bring the database to the newest schema
python -m mip.migrate current       # the revision of the database and the newest one
python -m mip.migrate check         # exit 1 if it is not at the newest schema or differs from the models
python -m mip.migrate new "message" # write a migration for what the models changed
```
