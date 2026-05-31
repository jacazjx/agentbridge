import os
import socket
import subprocess
import sys
import time

import httpx
import pytest

os.environ["AGENTBRIDGE_NO_EXIT"] = "1"

from agentbridge.db import Database  # noqa: E402


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "t.db")
    d.init()
    yield d
    d.close()


@pytest.fixture
def app(tmp_path):
    from agentbridge.server import build_app
    return build_app(db_path=tmp_path / "srv.db")


@pytest.fixture
async def client(app):
    from httpx import ASGITransport, AsyncClient
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def live_server(tmp_path):
    port = _free_port()
    env = {**os.environ, "AGENTBRIDGE_PORT": str(port),
           "AGENTBRIDGE_DB": str(tmp_path / "live.db"), "AGENTBRIDGE_NO_EXIT": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "agentbridge.lifecycle", "serve"], env=env)
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            if httpx.get(base + "/health", timeout=0.2).status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    yield {"base": base, "port": port, "env": env}
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
