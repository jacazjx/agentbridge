import json
import subprocess
import sys
import threading
import time

import httpx


def run(args, env, timeout=25):
    return subprocess.run([sys.executable, "-m", "agentbridge.client", *args],
                          capture_output=True, text=True, env=env, timeout=timeout)


def _setup(live_server):
    env, base = live_server["env"], live_server["base"]
    rid = json.loads(run(["create"], env).stdout)["room_id"]
    run(["join", rid, "--name", "claude-code"], env)
    run(["join", rid, "--name", "codex"], env)
    return env, base, rid


def test_hookwait_emits_block_on_mention(live_server):
    env, base, rid = _setup(live_server)

    def poster():
        time.sleep(2.0)  # arrive after hookwait has seeded at head
        httpx.post(f"{base}/rooms/{rid}/messages",
                   json={"sender": "codex", "to": ["claude-code"], "content": "请实现模块A"})

    threading.Thread(target=poster).start()
    out = run(["hookwait", rid, "--as", "claude-code", "--format", "codex",
               "--max-wait", "6"], env, timeout=30).stdout
    payload = json.loads(out)
    assert payload["decision"] == "block"
    assert "请实现模块A" in payload["reason"]


def test_hookwait_gemini_format(live_server):
    env, base, rid = _setup(live_server)

    def poster():
        time.sleep(2.0)
        httpx.post(f"{base}/rooms/{rid}/messages",
                   json={"sender": "codex", "to": ["all"], "content": "全员同步"})

    threading.Thread(target=poster).start()
    out = run(["hookwait", rid, "--as", "claude-code", "--format", "gemini",
               "--max-wait", "6"], env, timeout=30).stdout
    payload = json.loads(out)
    assert payload["hookSpecificOutput"]["hookEventName"] == "AfterAgent"
    assert "全员同步" in payload["hookSpecificOutput"]["additionalContext"]


def test_hookwait_allows_stop_when_room_closed(live_server):
    env, base, rid = _setup(live_server)
    httpx.post(f"{base}/rooms/{rid}/close")
    out = run(["hookwait", rid, "--as", "claude-code", "--format", "claude"],
              env, timeout=15).stdout
    assert out.strip() == ""  # no continuation -> agent allowed to stop


def test_hookwait_allows_stop_when_not_member(live_server):
    env, base, rid = _setup(live_server)
    out = run(["hookwait", rid, "--as", "ghost", "--format", "claude"],
              env, timeout=15).stdout
    assert out.strip() == ""
