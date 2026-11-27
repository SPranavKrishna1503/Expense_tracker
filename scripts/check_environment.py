import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path


def command_version(command):
    executable = shutil.which(command)
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return (result.stdout or result.stderr).strip().splitlines()[0]
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return "installed (version unavailable)"


def postgres_client():
    executable = shutil.which("psql")
    if not executable and platform.system() == "Windows":
        import glob

        candidates = glob.glob(r"C:\Program Files\PostgreSQL\*\bin\psql.exe")
        executable = candidates[-1] if candidates else None
    if not executable:
        return "not found"
    try:
        result = subprocess.run(
            [executable, "--version"], check=False, capture_output=True, text=True, timeout=10
        )
        return (result.stdout or result.stderr).strip().splitlines()[0]
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return "installed (version unavailable)"


def postgres_service_status():
    system = platform.system()
    if system == "Windows":
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue | "
                 "Where-Object Status -eq 'Running' | Select-Object -ExpandProperty Name"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.stdout.strip() or "No running PostgreSQL service found"
        except (OSError, subprocess.TimeoutExpired):
            return "Could not query Windows services; checking database connectivity during setup"
    if system == "Linux":
        for service in ("postgresql", "postgres"):
            try:
                result = subprocess.run(
                    ["systemctl", "is-active", service],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.stdout.strip() == "active":
                    return f"{service}: active"
            except (OSError, subprocess.TimeoutExpired):
                break
        return "No active PostgreSQL service detected; setup will test connectivity"
    return "Service status is platform-specific; setup will test connectivity"


def main():
    print(f"Operating system: {platform.system()} ({platform.release()})")
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10 or newer is required.")
    node_version = command_version("node")
    print(f"Node.js: {node_version or 'not found'}")
    print(f"npm: {command_version('npm') or 'not found'}")
    print(f"PostgreSQL client: {postgres_client()}")
    print(f"PostgreSQL service: {postgres_service_status()}")
    env_file = Path(__file__).resolve().parents[1] / ".env"
    groq_key_configured = bool(os.environ.get("GROQ_API_KEY", "").strip())
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("GROQ_API_KEY="):
                groq_key_configured = groq_key_configured or bool(
                    line.partition("=")[2].strip().strip("\"'")
                )
                break
    print(f"Groq AI key: {'configured' if groq_key_configured else 'optional; not configured'}")
    if not shutil.which("node") or not shutil.which("npm"):
        print("Install Node.js LTS (which includes npm) from https://nodejs.org/ before setup.")
    elif node_version:
        match = re.search(r"v?(\d+)\.(\d+)", node_version)
        if match and (int(match.group(1)), int(match.group(2))) < (20, 19):
            raise SystemExit("Node.js 20.19 or newer is required by the frontend build.")
    if platform.system() == "Windows" and postgres_client() == "not found":
        print("psql is unavailable; setup will still validate PostgreSQL using its Python driver.")
    if platform.system() not in {"Windows", "Linux", "Darwin"}:
        raise SystemExit("Unsupported operating system.")
    if importlib.util.find_spec("venv") is None:
        raise SystemExit("Python's venv module is missing; install Python with venv support.")


if __name__ == "__main__":
    main()
