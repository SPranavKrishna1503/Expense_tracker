import getpass
import json
import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import URL, make_url

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
sys.path.insert(0, str(ROOT / "backend"))


def read_env():
    from dotenv import dotenv_values

    return {key: value or "" for key, value in dotenv_values(ENV_FILE).items() if key}


def write_env_values(values):
    existing_text = ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.exists() else ""
    current = read_env()
    output = []
    written = set()
    for line in existing_text.splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            output.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in values and (
            not current.get(key)
            or "YOUR_POSTGRES_" in current[key]
            or current[key].startswith("REPLACE_")
        ):
            output.append(f"{key}={json.dumps(str(values[key]))}")
            written.add(key)
        else:
            output.append(line)
            written.add(key)
    for key, value in values.items():
        if key not in written:
            output.append(f"{key}={json.dumps(str(value))}")
    ENV_FILE.write_text("\n".join(output) + "\n", encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass


def prompt_database_settings():
    values = read_env()
    database_url = values.get("DATABASE_URL", "")
    if database_url and "YOUR_POSTGRES_" not in database_url:
        url = make_url(database_url)
        if url.drivername != "postgresql+psycopg":
            raise SystemExit("DATABASE_URL must use postgresql+psycopg://.")
        values.update(
            DATABASE_HOST=url.host or "localhost",
            DATABASE_PORT=str(url.port or 5432),
            DATABASE_NAME=url.database or "expense_tracker",
            DATABASE_USER=url.username or "",
            DATABASE_PASSWORD=url.password or "",
        )
    else:
        for key, default in (
            ("DATABASE_HOST", "localhost"),
            ("DATABASE_PORT", "5432"),
            ("DATABASE_NAME", "expense_tracker"),
            ("DATABASE_USER", ""),
        ):
            if not values.get(key) or values[key].startswith("YOUR_POSTGRES_"):
                values[key] = input(f"{key} [{default}]: ").strip() or default
        if not values.get("DATABASE_PASSWORD") or values["DATABASE_PASSWORD"].startswith("YOUR_POSTGRES_"):
            values["DATABASE_PASSWORD"] = getpass.getpass("PostgreSQL password (input hidden): ")
        values["DATABASE_URL"] = URL.create(
            "postgresql+psycopg",
            username=values["DATABASE_USER"],
            password=values["DATABASE_PASSWORD"],
            host=values["DATABASE_HOST"],
            port=int(values["DATABASE_PORT"]),
            database=values["DATABASE_NAME"],
        )
        values["DATABASE_URL"] = values["DATABASE_URL"].render_as_string(hide_password=False)
    if not values.get("APP_SECRET") or values["APP_SECRET"].startswith("REPLACE_"):
        import secrets

        values["APP_SECRET"] = secrets.token_urlsafe(48)
    if not values.get("LLM_PROVIDER"):
        values["LLM_PROVIDER"] = "groq"
    write_env_values(values)
    return values


def create_database_if_needed(values):
    host = values["DATABASE_HOST"]
    try:
        port = int(values["DATABASE_PORT"])
    except (TypeError, ValueError):
        raise SystemExit("DATABASE_PORT must be a number between 1 and 65535.") from None
    database = values["DATABASE_NAME"]
    user = values["DATABASE_USER"]
    password = values["DATABASE_PASSWORD"]
    if not user.strip():
        raise SystemExit("DATABASE_USER cannot be empty.")
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit("DATABASE_HOST must point to this computer (localhost or a loopback address).")
    if not database.strip() or database.lower() in {"postgres", "template0", "template1"}:
        raise SystemExit("Choose an application database name (for example, expense_tracker), not a system database.")
    if not 1 <= port <= 65535:
        raise SystemExit("DATABASE_PORT must be between 1 and 65535.")
    connection = psycopg.connect(
        host=host,
        port=port,
        dbname="postgres",
        user=user,
        password=password,
        connect_timeout=5,
        autocommit=True,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT version()")
            print("Connected to PostgreSQL:", cursor.fetchone()[0].split(",")[0])
            cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
            if cursor.fetchone():
                print(f"Database '{database}' already exists; leaving it unchanged.")
                return
            confirmation = input(
                f"Create the missing database '{database}' on this PostgreSQL server? [y/N]: "
            ).strip().lower()
            if confirmation != "y":
                raise SystemExit("Database creation was not approved; no database was changed.")
            try:
                cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            except psycopg.errors.InsufficientPrivilege:
                raise SystemExit(
                    "The configured PostgreSQL user cannot create databases. Ask an administrator "
                    "to create the application database, then rerun setup."
                ) from None
            except psycopg.errors.DuplicateDatabase:
                print(f"Database '{database}' was created by another process; leaving it unchanged.")
                return
            print(f"Created database '{database}'.")
    finally:
        connection.close()


def seed_categories():
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from app.models import Category

    url = make_url(read_env()["DATABASE_URL"])
    engine = create_engine(url)
    predefined = [
        ("Food", "expense"),
        ("Transport", "expense"),
        ("Housing", "expense"),
        ("Utilities", "expense"),
        ("Healthcare", "expense"),
        ("Shopping", "expense"),
        ("Entertainment", "expense"),
        ("Other", "expense"),
        ("Salary", "income"),
        ("Investments", "income"),
        ("Other income", "income"),
    ]
    try:
        with Session(engine) as session:
            for name, kind in predefined:
                existing = session.scalar(
                    select(Category.id).where(
                        Category.user_id.is_(None),
                        Category.name == name,
                        Category.kind == kind,
                    )
                )
                if existing is None:
                    session.add(Category(user_id=None, name=name, kind=kind))
            session.commit()
        print("Predefined categories are initialized.")
    finally:
        engine.dispose()


def main():
    if not os.environ.get("VIRTUAL_ENV"):
        print("Warning: run this script from the project's Python virtual environment.", file=sys.stderr)
    values = prompt_database_settings()
    try:
        create_database_if_needed(values)
    except psycopg.OperationalError as exc:
        message = str(exc).splitlines()[0]
        if "password authentication failed" in message.lower():
            raise SystemExit(
                "PostgreSQL authentication failed. Re-enter valid credentials in .env and run setup again."
            ) from None
        if "connection refused" in message.lower() or "could not connect" in message.lower():
            import platform

            if platform.system() == "Windows":
                instruction = "Start the PostgreSQL Windows service from Services or run Start-Service postgresql-x64-<version> in an elevated PowerShell."
            elif platform.system() == "Darwin":
                instruction = "Start your existing service with brew services start postgresql (or its installed versioned service name)."
            else:
                instruction = "Start your existing service with sudo systemctl start postgresql."
            raise SystemExit(
                f"Could not connect to PostgreSQL at {values['DATABASE_HOST']}:{values['DATABASE_PORT']}. "
                f"{instruction}"
            ) from None
        raise SystemExit(f"PostgreSQL connection failed: {message}") from None
    if "--seed" in sys.argv:
        seed_categories()


if __name__ == "__main__":
    main()
