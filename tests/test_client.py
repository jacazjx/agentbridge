import json
import os
import socket
import subprocess
import sys
import time


def run(args, env):
    return subprocess.run([sys.executable, "-m", "agentbridge.client", *args],
                          capture_output=True, text=True, env=env)


def test_create_join_say_peek(live_server):
    env = live_server["env"]
    out = run(["create", "--topic", "demo"], env).stdout
    rid = json.loads(out)["room_id"]
    run(["join", str(rid), "--name", "claude-code"], env)
    run(["join", str(rid), "--name", "codex"], env)
    run(["say", str(rid), "--as", "codex", "--to", "claude-code", "hello"], env)
    peek = json.loads(run(["peek", str(rid), "--as", "claude-code", "--after", "0"], env).stdout)
    chat = [m for m in peek["new"] if m["kind"] == "chat"][0]
    assert chat["for_me"] is True and chat["text"] == "hello"


def _free_port_local():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_server_start_status_stop(tmp_path):
    port = _free_port_local()
    env = {**os.environ, "AGENTBRIDGE_PORT": str(port),
           "AGENTBRIDGE_DB": str(tmp_path / "ls.db"), "AGENTBRIDGE_NO_EXIT": "1"}
    assert json.loads(run(["server", "status"], env).stdout)["running"] is False
    run(["server", "start"], env)
    running = False
    for _ in range(50):
        if json.loads(run(["server", "status"], env).stdout)["running"]:
            running = True
            break
        time.sleep(0.1)
    assert running is True
    run(["server", "stop"], env)
