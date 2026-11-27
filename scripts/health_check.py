import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
API_URL = "http://127.0.0.1:8000"
GROQ_CONFIGURED = bool(
    os.environ.get("GROQ_API_KEY")
    or (dotenv_values(ROOT / ".env").get("GROQ_API_KEY") or "").strip()
)


def main():
    try:
        with urllib.request.urlopen(API_URL + "/health", timeout=5) as response:
            health = json.load(response)
            if health.get("status") != "ok" or health.get("database") != "connected":
                raise SystemExit("Backend health check failed.")
        print("Backend and PostgreSQL health check passed.")
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Backend health check failed: {exc}") from None

    print(
        "Groq AI is configured."
        if GROQ_CONFIGURED
        else "Groq AI is optional and not configured; other application features are ready."
    )
