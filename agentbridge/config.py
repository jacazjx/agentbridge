import os
from pathlib import Path

DEFAULT_PORT = 7777


def get_port() -> int:
    return int(os.environ.get("AGENTBRIDGE_PORT", DEFAULT_PORT))


def get_host() -> str:
    return "127.0.0.1"


def base_url() -> str:
    return f"http://{get_host()}:{get_port()}"


def home_dir() -> Path:
    d = Path(os.environ.get("AGENTBRIDGE_HOME", Path.home() / ".agentbridge"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return Path(os.environ.get("AGENTBRIDGE_DB", home_dir() / "agentbridge.db"))


def token() -> str | None:
    return os.environ.get("AGENTBRIDGE_TOKEN") or None
