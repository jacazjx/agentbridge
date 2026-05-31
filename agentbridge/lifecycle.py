import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

from agentbridge import config


def serve():
    import uvicorn
    from agentbridge.server import build_app
    app = build_app(db_path=config.db_path())
    uvicorn.run(app, host=config.get_host(), port=config.get_port(), log_level="warning")


def is_running() -> bool:
    try:
        return httpx.get(config.base_url() + "/health", timeout=0.5).json().get("ok") is True
    except Exception:
        return False


def _pidfile() -> Path:
    return config.home_dir() / f"server-{config.get_port()}.pid"


def start() -> dict:
    if is_running():
        return {"running": True, "note": "already running"}
    proc = subprocess.Popen([sys.executable, "-m", "agentbridge.lifecycle", "serve"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    try:
        _pidfile().write_text(str(proc.pid))
    except Exception:
        pass
    for _ in range(50):
        if is_running():
            return {"running": True, "pid": proc.pid}
        time.sleep(0.1)
    return {"running": False, "error": "server did not become healthy"}


def stop() -> dict:
    try:
        httpx.post(config.base_url() + "/shutdown", json={"confirm": True}, timeout=2)
    except Exception:
        pass
    # also terminate by pid so it stops even when AGENTBRIDGE_NO_EXIT=1
    pf = _pidfile()
    try:
        pid = int(pf.read_text().strip())
        os.kill(pid, signal.SIGTERM)
    except Exception:
        pass
    try:
        pf.unlink(missing_ok=True)
    except Exception:
        pass
    return {"stopped": True}


def status() -> dict:
    return {"running": is_running(), "url": config.base_url()}


def ensure() -> dict:
    """Best-effort auto-start used by `ab create`."""
    return {"running": True} if is_running() else start()


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "serve":
        serve()
