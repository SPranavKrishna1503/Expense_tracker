# Expense Tracker

A local-first personal finance application built with React, FastAPI, PostgreSQL, and optional Groq-hosted AI. Financial records remain in PostgreSQL on the user's computer; Groq receives only an intent question or an entered description plus a category allowlist, never transaction totals or database records.

## Implemented features

- Account registration and bearer-token authentication
- Protected, user-scoped transactions, accounts, categories, budgets, recurring entries, reports, notifications, and AI history
- Income, expenses, and transfer transactions
- Dashboard period metrics:
  - **Income**: money received in the selected period, excluding transfers
  - **Expenses**: money spent in the selected period, excluding transfers
  - **Net Cash Flow**: income minus expenses
  - **Account Balance**: account opening balance plus account activity
- Analytics, category breakdowns, daily trends, and preceding-period comparison
- Budgets and recurring transaction scheduling
- Activity streaks, achievements, and notifications
- CSV and Excel exports
- Persistent profile preferences, currency, timezone, theme, and reminders
- Optional Groq assistant for deterministic backend-calculated financial answers

Ollama is not used. The application never falls back to a cloud provider other than Groq.

## Technology and prerequisites

- Python 3.10 or newer
- Node.js 20.19 or newer and npm
- PostgreSQL 12 or newer on the existing local installation
- Git
- Groq API key only for optional AI features

Setup scripts support Windows PowerShell and Linux/macOS. They do not install PostgreSQL or start a second database server.

## Windows setup

Run from the project root:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\setup.ps1
.\start.ps1
```

Open:

- Frontend: http://127.0.0.1:5173
- Backend: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

Stop both services:

```powershell
.\stop.ps1
```

## Linux/macOS setup

```sh
bash ./setup.sh
bash ./start.sh
```

Open the same frontend, backend, Swagger, and health URLs. Stop with:

```sh
bash ./stop.sh
```

## Database setup

Use the existing PostgreSQL service and application user. Setup can create only the `expense_tracker` database after confirmation; it does not create users, drop databases, or alter PostgreSQL server configuration. Alembic migrations are reversible in normal development and preserve existing records.

Manual migration commands:

```powershell
backend\venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
```

```sh
backend/venv/bin/python -m alembic -c backend/alembic.ini upgrade head
```

If PostgreSQL authentication fails, correct `DATABASE_URL` or `DATABASE_USER`/`DATABASE_PASSWORD` in `.env` and rerun setup.

## Environment variables

Copy `.env.example` to `.env`; setup may also create it automatically. `.env` is Git-ignored.

| Variable | Purpose | Required |
|---|---|---|
| `DATABASE_URL` | PostgreSQL URL using `postgresql+psycopg://` | Recommended |
| `DATABASE_HOST` | Local PostgreSQL host | If no URL |
| `DATABASE_PORT` | PostgreSQL port | If no URL |
| `DATABASE_NAME` | Existing application database | If no URL |
| `DATABASE_USER` | PostgreSQL application user | If no URL |
| `DATABASE_PASSWORD` | PostgreSQL password | If no URL |
| `APP_SECRET` | Backend JWT signing secret, at least 32 random characters | Yes |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime | No; 1440 |
| `JWT_ISSUER` | Expected JWT issuer | No |
| `JWT_AUDIENCE` | Expected JWT audience | No |
| `CORS_ORIGINS` | Comma-separated trusted frontend origins | No |
| `DEFAULT_TIMEZONE` | Default profile timezone | No |
| `DEFAULT_CURRENCY` | Default profile currency | No |
| `FRONTEND_API_BASE_URL` | Backend URL documented for deployment | No |
| `GROQ_API_KEY` | Optional Groq API key; backend only | Optional |
| `GROQ_MODEL` | Groq chat model | No |
| `LLM_TEMPERATURE` | Model temperature | No |
| `LLM_TIMEOUT` | Groq request timeout in seconds | No |

Frontend configuration belongs in `frontend/.env` or build environment:

| Variable | Purpose |
|---|---|
| `VITE_API_BASE_URL` | Browser-visible backend URL, no secrets |

Never place `APP_SECRET`, database passwords, or `GROQ_API_KEY` in `VITE_*` variables or frontend source.

## Manual development commands

Backend:

```powershell
backend\venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

Frontend:

```powershell
cd frontend
npm run dev -- --host 127.0.0.1
```

Build and type-check frontend:

```powershell
cd frontend
npm run build
```

Backend tests:

```powershell
backend\venv\Scripts\python.exe -m pytest -q backend/tests
```

Frontend has no configured Vitest suite. Lint and test scripts are not currently defined.

## Project structure

```text
backend/
  app/
    core/config.py       Environment settings
    routers/             FastAPI API routes
    services/            Finance, activity, recurring, AI logic
    models.py            SQLAlchemy models
    schemas.py           Pydantic request/response models
    security.py          Password hashing and JWT validation
    main.py              Application and CORS setup
  migrations/versions/   Alembic migrations
  tests/                 Pytest-compatible unittest suites
frontend/
  src/App.tsx            Main application UI
  src/style.css          Responsive application styles
scripts/                 Setup and environment helpers
.env.example             Safe backend environment template
frontend/.env.example    Safe frontend environment template
README.md
```

## Security and data safety

- Passwords use salted scrypt with constant-time comparison.
- Access tokens are HS256-signed JWTs with `sub`, `iat`, `exp`, `iss`, `aud`, and `jti` claims.
- Protected resources derive ownership from the authenticated token subject, not client-supplied user IDs.
- Logout clears browser state; access tokens should remain short-lived.
- CORS accepts only configured origins.
- Secrets are read from backend environment configuration and must never be committed.
- Back up PostgreSQL before major upgrades or migrations.
- Local AI processing uses Groq; no local Ollama runtime is required.

## Troubleshooting

- **PostgreSQL connection failure:** verify PostgreSQL is running and `DATABASE_URL` credentials and database name.
- **Database missing:** rerun setup and accept the database creation prompt, or create the database in an existing PostgreSQL installation.
- **Migration failure:** inspect the migration error; do not recreate or drop the database. Check database permissions.
- **Port conflict:** stop the process using 8000 or 5173 and rerun `start.ps1` or `start.sh`.
- **CORS error:** add the exact frontend origin to `CORS_ORIGINS` and restart the backend.
- **Invalid or expired JWT:** sign in again; access tokens expire according to `ACCESS_TOKEN_EXPIRE_MINUTES`.
- **Frontend cannot reach backend:** set `VITE_API_BASE_URL` and keep frontend and backend origins separate.
- **Groq unavailable:** configure a valid `GROQ_API_KEY` in backend `.env`; the rest of the app remains usable.
- **Missing virtual environment:** rerun setup.
- **Missing environment variables:** compare `.env` against `.env.example`.

## Contribution and license

Contributions should preserve PostgreSQL data, add focused tests, and avoid adding cloud or database fallbacks. A license file is not currently included, so no license is claimed.
