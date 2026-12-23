# TaskHarbor merge review

## Merge decision
The Phase 5 archive is used as the integration base because it contains the Phase 4 Flask application plus the FR-11..FR-20 controllers, repositories, services, templates, tests, deployment files, and report. The earlier `Project.zip` contains the smaller Phase 4 implementation and local environment artifacts. Matching core modules were not blindly overlaid: Phase 5 versions contain integration changes needed by the new controllers. The original design/SRS documents remain under `files/`.

## Course-work alignment
- Backend: Flask; UI: Jinja templates, JavaScript, Bootstrap.
- MVC: controllers/blueprints, models + repositories, templates. Repository and Singleton patterns are present; the course brief makes MVC mandatory.
- Dockerfile, docker-compose, GitHub Actions workflow, pytest suite, README, and FinalReport are included.
- Do not submit `.env`, virtual environments, or credentials. Configure your own local `.env` from `.env.example`.

## Important compatibility findings
1. The earlier archive's `.env` points to `KanbanDB` and contains live mail credentials. It is intentionally excluded. Never commit or redistribute it. Set `DB_NAME` to the database you actually intend to use (the team has previously used `TaskHarbor_Claude`; verify the exact spelling on your SQL Server).
2. `database/schema.sql` is now non-destructive: it creates `TaskHarbor` only if absent. It is a fresh-database schema, not a conversion script for an arbitrary legacy database. Back up any existing DB before applying migrations.
3. Migration scripts now use SQLCMD variable `DatabaseName`; set it to the exact configured database name in SSMS SQLCMD Mode before execution. Phase 4 migration adds Priority/DueDate; Phase 5 migration adds Phase 5 tables/triggers. These scripts are not a universal schema-diff engine. If an existing DB has renamed/missing legacy columns, reconcile those deliberately before running.
4. Role vocabulary needs final alignment with the SRS. Current core code uses `Owner`, `Admin`, and `Member` in permission checks and UI, while the SRS names the four tiers Workspace Admin, Project Manager, Contributor, and Guest. Do not simply change the database CHECK constraint: update the authorization matrix, repository checks, seed data, and UI together, then test all four roles.
5. The SRS describes PostgreSQL 15+, OAuth2 SSO, cloud object storage, TLS 1.3/WSS, and high-scale performance targets. This implementation uses SQL Server, local encrypted file storage, session-based Flask auth, and Socket.IO. Treat these as documented implementation deviations unless the team implements and verifies the specified integrations.
6. The Phase 5 README's statement of full FR-01..FR-20 coverage must be backed by a requirement-by-requirement demo/test. In particular, FR-01 OAuth2/JWT/email verification, FR-02 invitations/archive/domain controls, exact four-role RBAC, cloud storage/signed URLs, 1,000-client scale, 200ms synchronization, and 80% measured coverage need explicit evidence.

## Verification performed during merge
- Python source compilation (`compileall`) succeeded.
- Pytest could not be collected in this environment because Flask is not installed here. No claim is made that the tests pass or that coverage reaches 80%.
- SQL Server integration, browser workflows, Docker build, email delivery, and multi-client load tests were not run in this environment.

## Safe next steps on the development machine
1. Keep a backup of the current database.
2. Create a fresh venv and install `requirements.txt` and `requirements-dev.txt`; do not reuse the archived Windows venv.
3. Copy `.env.example` to `.env`, set DB_SERVER and DB_NAME, secret keys, and mail settings.
4. Compare the live database schema with `database/schema.sql` and migrations before running anything. Do not run fresh-install `schema.sql` against a database containing data.
5. Run pytest, then exercise registration/login, workspace roles, board/columns/WIP, assignment, due dates/priority, subtasks, attachments, comments/mentions, concurrent moves, audit, search/labels, notifications, and reports in two browser sessions.
6. Align the four roles and close the SRS deviations above before claiming 100% coverage.
