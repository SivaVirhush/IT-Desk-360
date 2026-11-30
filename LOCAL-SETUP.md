# Local development

Prerequisites are Python 3.13, Node.js 22.12+ within the 22.x line or a compatible newer LTS, npm, and Docker with Compose. The commands below use PowerShell and run from the repository root unless noted.

## 1. Get the code and start its dependencies

Use the repository's **Code** menu to get its clone URL, clone it with your existing GitHub access, and open the checkout. If you already have the checkout, use that directory.

```powershell
.\setup-local.ps1
docker compose up -d --wait
```

The script generates a database password and JWT signing key on the first run and writes them to the ignored root `.env`. It preserves an existing file. PostgreSQL is published at `127.0.0.1:55432`, and Redis at `127.0.0.1:56379`. Compose keeps database and Redis data in named volumes.

For a manual setup, copy `.env.example` to `.env` and fill in these values before running the API or Compose.

| Variable | Purpose |
| --- | --- |
| `POSTGRES_USER`, `POSTGRES_DB`, `POSTGRES_PASSWORD` | PostgreSQL Compose initialization |
| `JWT_SECRET` | Random signing key of at least 32 characters |
| `DATABASE_URL` | SQLAlchemy URL using the `postgresql+psycopg` driver and the development database |
| `TEST_DATABASE_URL` | PostgreSQL URL for a separate database whose name ends in `_test` |
| `REDIS_URL`, `TEST_REDIS_URL` | Redis connection URLs using separate logical databases |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_STARTTLS` | Optional SMTP server and transport settings |
| `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | Optional SMTP credentials and sender |

You can also run PostgreSQL and Redis separately and configure their connection URLs in `.env`. Create the configured development and test databases before running Alembic or pytest.

## 2. Migrate, seed, and start the API

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed --domain example.com
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The seed command requires an empty users table. Choose a local-only password at the prompt and use it with any of the accounts below. The repository does not ship a shared default password. Skip seeding on subsequent starts against an initialized database.

| Role | Demo login after seeding with `example.com` |
| --- | --- |
| Administrator | `admin@example.com` |
| Support agent | `maya@example.com` |
| Employee | `employee@example.com` |

## 3. Start the notification worker

In a separate terminal opened at the repository root:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m app.worker
```

The worker polls about every 10 seconds. With SMTP disabled, attempts appear as **Logged** in **Administration → Email delivery**. Use an SMTP account you control if you enable delivery. Demo users use synthetic recipient addresses.

## 4. Start the frontend

In a third terminal opened at the repository root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open the [local workspace](http://127.0.0.1:5173). Vite proxies `/api` to FastAPI on port 8000. The API also exposes [Swagger UI](http://127.0.0.1:8000/docs).

## 5. Run checks

Create the separate test database once, then run the checks. These commands assume the defaults set by `setup-local.ps1`.

```powershell
docker compose exec -T postgres createdb -U itdesk itdesk_test
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic check
Set-Location ..\frontend
npm.cmd run build
```

Skip `createdb` if the test database already exists. Tests apply migrations and reset records in the test database between cases. Stop the API, frontend, and worker with Ctrl+C in their terminals. Use `docker compose stop` to stop the dependencies while keeping their data.
