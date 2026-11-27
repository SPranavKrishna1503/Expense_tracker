import getpass
import json
import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"


def read_env() -> dict[str, str]:
    if not ENV_FILE.exists():
        raise SystemExit(".env is missing. Run the main setup script first.")
    return {
        key: value or ""
        for key, value in dotenv_values(ENV_FILE).items()
        if key is not None
    }


def write_env(values: dict[str, str]) -> None:
    old_text = ENV_FILE.read_text(encoding="utf-8")
    lines: list[str] = []
    written: set[str] = set()
    for line in old_text.splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key.startswith("OLLAMA_"):
            continue
        if key == "LLM_PROVIDER":
            lines.append("LLM_PROVIDER=groq")
        elif key == "GROQ_API_KEY" and key in values:
            lines.append(f"{key}={json.dumps(values[key])}")
        else:
            lines.append(line)
        written.add(key)

    for key, value in values.items():
        if key not in written:
            lines.append(f"{key}={json.dumps(value)}")

    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass


def main() -> None:
    existing = read_env()
    existing_key = existing.get("GROQ_API_KEY", "").strip()
    if existing_key.startswith("YOUR_"):
        existing_key = ""
    process_key = os.environ.get("GROQ_API_KEY", "").strip()

    selected_key = existing_key or process_key
    should_configure = bool(selected_key)
    if not selected_key:
        answer = input("Configure optional Groq AI now? (requires a Groq API key) [y/N]: ")
        should_configure = answer.strip().lower() == "y"
        if should_configure:
            selected_key = getpass.getpass("Groq API key (input hidden): ").strip()
            if not selected_key:
                print("No API key entered. AI remains disabled; the rest of the app can be used.")
                should_configure = False

    values = {"LLM_PROVIDER": "groq"}
    if should_configure and selected_key and not existing_key:
        values["GROQ_API_KEY"] = selected_key
    elif not existing_key and not process_key:
        values["GROQ_API_KEY"] = ""

    write_env(values)
    if should_configure and selected_key:
        print("Groq AI is configured. The API key was not displayed.")
    else:
        print("Groq AI is not configured; AI endpoints will report that a key is required.")


if __name__ == "__main__":
    main()
