import json
import subprocess
import sys
import threading
import time

import httpx


def run(args, env, timeout=20):
    return subprocess.run([sys.executable, "-m", "agentbridge.client", *args],
                          capture_output=True, text=True, env=env, timeout=timeout)


def _setup(live_server):
    env, base = live_server["env"], live_server["base"]
    rid = json.loads(run(["create"], env).stdout)["room_id"]
    run(["join", str(rid), "--name", "claude-code"], env)
    run(["join", str(rid), "--name", "codex"], env)
    return env, base, rid


def test_active_returns_on_any_message(live_server):
    env, base, rid = _setup(live_server)

    def poster():
        # sleep long enough that the wait subprocess is up and has seeded its
        # cursor at head (seeding-at-head intentionally ignores prior messages)
        time.sleep(2.0)
        httpx.post(f"{base}/rooms/{rid}/messages",
                   json={"sender": "codex", "to": [], "content": "ambient"})

    threading.Thread(target=poster).start()
    out = run(["wait", str(rid), "--as", "claude-code", "--mode", "active",
               "--max-wait", "10"], env, timeout=20).stdout
    ev = json.loads(out)
    assert ev["new"][0]["text"] == "ambient"


def test_idle_ignores_ambient_but_wakes_on_mention(live_server):
    env, base, rid = _setup(live_server)

    def traffic():
        time.sleep(2.0)  # let the wait subprocess establish + seed cursor at head
        httpx.post(f"{base}/rooms/{rid}/messages",
                   json={"sender": "codex", "to": [], "content": "ambient1"})
        time.sleep(0.4)
        httpx.post(f"{base}/rooms/{rid}/messages",
                   json={"sender": "codex", "to": ["claude-code"], "content": "@you wake"})

    threading.Thread(target=traffic).start()
    ev = json.loads(run(["wait", str(rid), "--as", "claude-code", "--mode", "idle",
                         "--max-wait", "12"], env, timeout=20).stdout)
    assert ev["wake_reason"] == "mention"
    assert any(m["text"] == "@you wake" for m in ev["new"])


def test_idle_wakes_on_until_file(live_server, tmp_path):
    env, base, rid = _setup(live_server)
    sentinel = tmp_path / "DONE"

    def producer():
        time.sleep(0.5)
        sentinel.write_text("ok")

    threading.Thread(target=producer).start()
    ev = json.loads(run(["wait", str(rid), "--as", "claude-code", "--mode", "idle",
                         "--until-file", str(sentinel), "--poll-external", "0.2",
                         "--max-wait", "8"], env).stdout)
    assert ev["wake_reason"] == "external"


def test_idle_wakes_on_close(live_server):
    env, base, rid = _setup(live_server)

    def closer():
        time.sleep(0.4)
        httpx.post(f"{base}/rooms/{rid}/close")

    threading.Thread(target=closer).start()
    ev = json.loads(run(["wait", str(rid), "--as", "claude-code", "--mode", "idle",
                         "--max-wait", "8"], env).stdout)
    assert ev["wake_reason"] == "closed"


def test_max_wait_returns_heartbeat_instruction(live_server):
    env, base, rid = _setup(live_server)
    ev = json.loads(run(["wait", str(rid), "--as", "claude-code", "--mode", "idle",
                         "--max-wait", "1"], env, timeout=10).stdout)
    assert ev["wake_reason"] == "timeout"
    assert "立即原样重发" in ev["instruction"]
    assert "禁止" in ev["instruction"]
