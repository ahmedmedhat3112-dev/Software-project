# TaskHarbor – Team Task & Kanban Management Board (CSAI 203)

Flask + Flask-SocketIO + SQL Server. **Final delivery: FR-01 to FR-20 of the SRS.**
The submitted source, schema, tests, and report are included. Review `docs/MERGE_REVIEW.md` for compatibility notes and requirements that still need verification.

## Project structure (MVC)

```
app.py                  Flask entry point, registers controllers, hooks, Socket.IO
config.py               Settings from environment / .env
controller/             C - Blueprints: Auth, Work, Board (Phase 4) + Subtask, Attachment,
                        Comment, Move, Activity, Search, Label, Notification, Report,
                        Realtime, TaskPage, System (/health)
models/                 M - User, Workspace, Board, Task, Phase5Models
repositories/           M - data access (Repository + Factory pattern, parameterised SQL)
services/               business logic: audit ledger, encrypted files, metrics/charts, export,
                        filters, notifications, reminders, realtime, security headers/hooks
core/                   Singleton SQL Server connection
templates/, static/     V - Jinja2 pages, CSS, JS (Socket.IO client vendored)
database/               schema.sql, seed.sql, migrations
tests/                  18 pytest scripts + fixtures (no SQL Server needed)
deploy/nginx.conf       TLS 1.3 reverse proxy (NFR-03)
Dockerfile, docker-compose.yml, .github/workflows/ci.yml
```

## Run with Docker (SQL Server + app, one command)

```
docker compose up --build
```
Open http://localhost:5000 and log in with `ahmed@taskharbor.test` / `Password123`.
Set `SECRET_KEY`, `FILE_ENCRYPTION_KEY` and `MSSQL_SA_PASSWORD` in your shell or a `.env` file for anything beyond a demo.

## Run locally

1. Install Python 3.10+ , SQL Server and "ODBC Driver 18 for SQL Server".
2. Create the database: run `database/schema.sql`, then `database/seed.sql` in SSMS or
   `sqlcmd -S localhost\SQLEXPRESS -E -i database/schema.sql`.
   Already have a Phase 4 database? First back it up. Run `migration_phase4_priority_due_date.sql` if Priority/DueDate are missing, then `migration_phase5_fr11_fr20.sql`. In SSMS, enable SQLCMD Mode and set `DatabaseName` in each migration to the exact database in your `.env`. These scripts add Phase 5 objects; they do not reconcile every legacy column/role difference automatically.
3. `python -m venv venv`, activate it, `pip install -r requirements.txt`.
4. Copy `.env.example` to `.env` and fill it in (never commit `.env`).
5. `python test.py` checks the DB connection, then `python app.py` -> http://127.0.0.1:5000

## Tests (NFR-05)

```
pip install -r requirements-dev.txt
pytest --cov --cov-fail-under=80
```
CI (`.github/workflows/ci.yml`) runs this on every push and pull request, then builds the Docker
image and probes `/health`.

## Demo accounts (seed.sql)

Password `Password123`: `ahmed@`, `zeyad@`, `hossam@`, `omar@` `taskharbor.test`.

## Roles (FR-03)

| Role (stored as) | Can do |
|---|---|
| Workspace Admin (`Owner`, `Admin`) | Everything, including members and roles. Only the Owner renames or deletes the workspace |
| Project Manager (`Manager`) | Boards, columns, WIP, labels, assignment, delete tasks, audit, reports |
| Contributor (`Contributor`) | Create, edit and move tasks, comments, subtasks, attachments |
| Guest (`Guest`) | Read only |

**Existing database:** back it up, then run `database/migration_phase5_roles.sql` once (SQLCMD mode).

## Requirements covered

FR-01..FR-10 (Phase 4) and FR-11 subtasks/progress, FR-12 encrypted attachments with malware scan,
FR-13 comments and @mentions, FR-14 drag-and-drop with optimistic locking and manager WIP override,
FR-15 hash-chained immutable audit log, FR-16 filter/search, FR-17 labels, FR-18 real-time sync,
FR-19 in-app + e-mail notifications and due-date reminders, FR-20 JSON/CSV export and velocity reports.

