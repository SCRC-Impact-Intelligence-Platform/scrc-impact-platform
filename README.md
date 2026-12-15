# SCRC Impact Intelligence Platform

A UCI Stem Cell Research Center capstone platform for discovering research publications, verifying SCRC resource usage through Google Forms, and reporting confirmed publication–resource attributions.

## Documentation

- [Deploying to a server (and the AWS stakeholder demo)](deploy/README.md)
- [Backend setup, PubMed discovery, and Google OAuth](backend/README.md)
- [Three-question verification, Criticality, Other, and Unsure](backend/FORM_CRITICALITY.md)
- [SMTP email invitations and local testing](backend/EMAIL_WORKFLOW.md)
- [Frontend development](frontend/README.md)

## Local development

Use two terminals after completing the backend and frontend setup instructions:

```bash
# From backend/ with the Python environment activated
python -m uvicorn app.main:app --reload

# From frontend/ in a separate terminal
npm run dev
```

Open the frontend at <http://127.0.0.1:5173> and the API docs at <http://127.0.0.1:8000/docs>.

### Signing in

Admins sign in with the **Sign in with Google** button, using their uci.edu account
(which goes through UCI's sign-on). Only emails on the admin list get in.

1. In the Google Cloud project already used for Google Forms, open **Google Auth
   Platform → Clients → Create client → Web application** and add the Authorized
   JavaScript origins. Google matches them exactly, port included:
   - `npm run dev`: `http://localhost`, `http://localhost:5173`, `http://127.0.0.1:5173`
   - the Docker stack: `http://localhost:18080`, `http://127.0.0.1:18080` (or your `FRONTEND_PORT`)
   - a server: `https://<host>`
2. Put the client ID and a secret key in `backend/.env`, and the client ID in `frontend/.env`:

   ```bash
   # backend/.env
   GOOGLE_CLIENT_ID=<id>.apps.googleusercontent.com
   SECRET_KEY=<python3 -c "import secrets; print(secrets.token_urlsafe(48))">
   # frontend/.env
   VITE_GOOGLE_CLIENT_ID=<id>.apps.googleusercontent.com
   ```

3. Add yourself to the admin list (from `backend/`, with the environment activated):

   ```bash
   python -m app.admin_cli add you@uci.edu      # also: remove, list
   ```

   With the Docker stack, set `GOOGLE_CLIENT_ID` and `SECRET_KEY` in the root `.env`, then
   `docker compose exec backend python -m app.admin_cli add you@uci.edu`.

   After that, admins can add and remove other admins on the **Settings** page.

## Database

The backend reads `DATABASE_URL` (environment variable, or `backend/.env`):

- **SQLite (default):** with no `DATABASE_URL`, data is stored in `backend/local.db`.
  Used for quick local development; the unit tests use in-memory SQLite.
- **Microsoft SQL Server:** the target database for deployment. Use the local
  Docker instance below for development and integration testing.

### Schema

There are no migrations. On startup, the API and the discovery CLI call
`init_db()`, which runs SQLAlchemy `create_all()` for every model registered in
`app/models/__init__.py`. This creates missing tables but never changes or drops
existing ones. After a model change, an existing development database has to be
recreated. Never do that to a database holding real data.

### Local SQL Server (Docker)

Requires Docker Desktop. SQL Server only ships `linux/amd64` images, so on Apple
Silicon Docker Desktop runs it under Rosetta emulation (Settings → General →
"Use Rosetta for x86_64/amd64 emulation on Apple Silicon").

```bash
cp .env.example .env                  # then set MSSQL_SA_PASSWORD (letters and digits)
docker compose up -d mssql            # SQL Server on 127.0.0.1:14333, database scrc_impact
docker compose up -d --build backend  # API on http://127.0.0.1:18000 (docs: /docs)
docker compose up -d --build          # also the UI on http://127.0.0.1:18080
curl http://127.0.0.1:18000/health/db # 200 when the database is reachable, else 503
docker compose exec backend python -m app.cli    # run publication discovery
docker compose stop                   # stop; data is kept
```

The Compose project is `scrc-impact`. Its data lives in the Docker volume
`scrc-impact_mssql-data`, and all ports are bound to `127.0.0.1` (override them in
`.env`). `docker compose down -v` **deletes that volume and all its data**; only
use it on a disposable development database.

To run the backend natively against this server instead, install Microsoft's ODBC
Driver 18 for SQL Server (macOS: `brew tap microsoft/mssql-release
https://github.com/Microsoft/homebrew-mssql-release && HOMEBREW_ACCEPT_EULA=Y brew
install msodbcsql18`), then `pip install -e ".[mssql]"`, and set in `backend/.env`:

```bash
DATABASE_URL=mssql+pyodbc://sa:<password>@127.0.0.1:14333/scrc_impact?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
```

`TrustServerCertificate=yes` is only for the local self-signed certificate. A
deployed server should use a trusted certificate and a dedicated least-privilege
login, not `sa`.

### Reports

`GET /reports` and `GET /reports/export?format=xlsx|pdf` build publication reports
from the stored `publication_year`, `publication_month` and `publication_day`
columns, which are parsed from PubMed dates when publications are saved. These
columns were added with the Report Builder, so a development database created
before it must be recreated (see "Schema").

PDF export uses WeasyPrint, which needs the Pango libraries. The backend Docker
image includes them; to run the backend natively on macOS, `brew install pango`.

### SQL Server integration tests

`backend/tests/test_mssql_integration.py` and `backend/tests/test_mssql_reports.py`
run against a real SQL Server through pyodbc and are skipped unless `TEST_MSSQL_URL`
is set. Each run creates its own `scrc_it_<random>` database and drops only that database. Google APIs are mocked.
The easiest way is inside the backend image, which already has the ODBC driver:

```bash
docker compose up -d mssql
docker compose build backend
docker compose run --rm --no-deps -v "$PWD/backend:/srv/backend:ro" backend sh -c \
  'pip install -q httpx && TEST_MSSQL_URL="$DATABASE_URL" python -m unittest discover -s tests -v'
```
