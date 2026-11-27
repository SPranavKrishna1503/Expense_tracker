# Expense Tracker

A local-first expense tracker with a FastAPI backend, React frontend, PostgreSQL storage, and optional Groq-hosted AI. It does not install or start PostgreSQL, does not use SQLite, and does not send database records or calculated financial summaries to an LLM.

## Requirements

- Python 3.10 or newer
- Node.js 20.19 or newer and npm
- An existing PostgreSQL server that you are authorized to use
- A Groq API key only if you want to enable the optional AI assistant

The setup checks the operating system, Python, Node/npm, and PostgreSQL service/client availability. PostgreSQL connectivity and version are verified during database setup. On Windows, `psql` does not need to be on `PATH`; the app uses Psycopg 3. No model runtime, model downloads, GPU checks, or extra AI infrastructure are required.

## Setup and start

Run commands from this project directory.

### Windows

```powershell
.\setup.ps1
.\start.ps1
```

Open <http://127.0.0.1:5173>. Stop the backend and frontend with:

```powershell
.\stop.ps1
```

If PowerShell blocks local scripts, run `Set-ExecutionPolicy -Scope Process Bypass` in that terminal, then rerun the script.

### Linux or macOS

```sh
bash ./setup.sh
bash ./start.sh
```

Open <http://127.0.0.1:5173>. Stop the backend and frontend with:

```sh
bash ./stop.sh
```

The scripts create `backend/venv`, install backend packages only into that environment, install frontend packages locally, apply Alembic migrations, seed built-in categories, and build the frontend. Startup reuses installed dependencies and leaves PostgreSQL under your control.

## PostgreSQL and secrets

The first setup copies `.env.example` to `.env` only if `.env` does not exist. Setup asks for missing PostgreSQL connection details; the password prompt is hidden. It tests the existing server and prints its PostgreSQL version. If `expense_tracker` is missing, it asks before creating it. Creation uses the configured database user and fails clearly if that user is not permitted. It never creates or alters a PostgreSQL user, drops a database, changes server configuration, or starts a PostgreSQL server.

Existing `.env` values are preserved. Template placeholders are replaced with the values you provide. `.env` is ignored by Git and restricted to the current user where the operating system supports file permissions. If authentication fails, correct the credentials in `.env` and rerun setup. If PostgreSQL is stopped, setup displays a service-start instruction for your OS; it does not start or reconfigure PostgreSQL for you.

The application uses `DATABASE_URL` in the `postgresql+psycopg://` format via centralized Pydantic Settings. Alembic is the only mechanism used to create/upgrade application tables. Re-running migrations and category seeding is safe; setup never drops existing data.

## Optional Groq AI

The assistant uses Groq's hosted OpenAI-compatible chat-completions API over HTTPS through the existing `httpx` dependency. During setup, you can optionally enter a Groq API key; input is hidden, the key is stored in the project-root `.env` read by the backend, and setup never prints it. You can also configure `GROQ_API_KEY` in that file yourself. If you skip configuration, the rest of the app still works and AI endpoints return a clear `503` message. No key is placed in frontend source or sent to the browser. The model is configurable with `GROQ_MODEL`; the default is `openai/gpt-oss-20b`.

The LLM only classifies the user's question into a supported intent and can choose a category from a user-scoped allowlist. It has no database access and receives no calculated financial figures. The backend independently calculates the authenticated user's verified totals and formats the answer; the model cannot execute SQL or provide financial figures. Supported calculations include income, expenses, net balance, savings rate, average daily spending, category totals, month-over-month expense changes, account balances, budget utilization and remaining budget, plus a deterministic large-expense flag (at least three times the current month's median, with three or more transactions). For classification, only the question text is sent; category suggestions send the entered description and allowed category names. Never include credentials in a question or transaction description. Chat prompts and responses remain stored against the authenticated user.

Rate limits, invalid API keys, connectivity errors, and timeouts are handled with actionable service-unavailable responses. The backend never falls back to another provider. The API key remains server-side and must not be added to any `VITE_*` setting.

## Accounts and data

Register an account from the app. Passwords are stored as salted scrypt hashes; API access uses a signed, expiring bearer token. Expense and AI history queries are scoped to the signed-in user. Built-in categories are shared reference data; transaction records are never shared between accounts.

## Features

- Manage income and expenses across accounts, with transfers, editable transactions, filtering, search, pagination, and category suggestions.
- Set category budgets and review deterministic budget utilization and alerts.
- Review date-range analytics, daily spending trends, category and weekday breakdowns, and comparison with the immediately preceding period. Totals are shown per currency; the app does not convert currencies.
- Schedule recurring transactions, then post or skip their due occurrences. The scheduler runs with the FastAPI application; it does not require a separate worker process.
- View activity streaks, achievements, and notifications, plus export transaction reports as CSV or Excel.
- Manage profile preferences and ask the optional Groq-powered assistant for explanations of backend-calculated financial results.

Database changes use additive Alembic migrations. The current migration chain creates the finance feature tables and backfills activity days from existing transaction dates; it does not drop or recreate the database or existing transaction records. Setup applies pending migrations automatically. To apply them manually, change to `backend` and run `venv\Scripts\python.exe -m alembic upgrade head` on Windows or `venv/bin/python -m alembic upgrade head` on Linux/macOS.

Backend API docs are available at <http://127.0.0.1:8000/docs> while running. The backend health endpoint is <http://127.0.0.1:8000/health>.

## Manual development commands

```sh
# Backend, from the project root (after setup)
backend/venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Frontend, in another terminal
cd frontend
npm run dev -- --host 127.0.0.1
```

On Windows, use `backend\venv\Scripts\python.exe` instead of `backend/venv/bin/python`.
