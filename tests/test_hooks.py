import json
import os
import subprocess

HOOK_DIR = os.path.join(os.path.dirname(__file__), "..", "hooks")


def _run_hook(path, stdin_obj, env):
    r = subprocess.run(["bash", path], input=json.dumps(stdin_obj),
                       capture_output=True, text=True, env=env)
    return r.stdout


def _client(args, env):
    return subprocess.run(["python", "-m", "agentbridge.client", *args],
                          capture_output=True, text=True, env=env)


def test_claude_session_start_silent_when_no_rooms(live_server):
    env = live_server["env"]
    out = _run_hook(os.path.join(HOOK_DIR, "claude", "session_start.sh"), {}, env)
    assert out.strip() == "" or '"additionalContext"' not in out


def test_claude_session_start_hints_when_room_exists(live_server):
    env = live_server["env"]
    _client(["create"], env)
    out = _run_hook(os.path.join(HOOK_DIR, "claude", "session_start.sh"), {}, env)
    assert "ab join" in out


def test_codex_session_start_hints(live_server):
    env = live_server["env"]
    _client(["create"], env)
    out = _run_hook(os.path.join(HOOK_DIR, "codex", "session_start.sh"), {}, env)
    assert "ab join" in out


def test_claude_stop_blocks_on_unread(live_server):
    env = dict(live_server["env"])
    rid = json.loads(_client(["create"], env).stdout)["room_id"]
    _client(["join", str(rid), "--name", "claude-code"], env)
    _client(["join", str(rid), "--name", "codex"], env)
    _client(["say", str(rid), "--as", "codex", "--to", "claude-code", "wake up"], env)
    env["AGENTBRIDGE_ACTIVE_ROOM"] = str(rid)
    env["AGENTBRIDGE_NAME"] = "claude-code"
    out = _run_hook(os.path.join(HOOK_DIR, "claude", "stop.sh"), {}, env)
    assert '"decision":"block"' in out and "未读" in out


def test_gemini_after_agent_blocks_on_unread(live_server):
    env = dict(live_server["env"])
    rid = json.loads(_client(["create"], env).stdout)["room_id"]
    _client(["join", str(rid), "--name", "gemini"], env)
    _client(["join", str(rid), "--name", "codex"], env)
    _client(["say", str(rid), "--as", "codex", "--to", "gemini", "wake up"], env)
    env["AGENTBRIDGE_ACTIVE_ROOM"] = str(rid)
    env["AGENTBRIDGE_NAME"] = "gemini"
    out = _run_hook(os.path.join(HOOK_DIR, "gemini", "after_agent.sh"), {}, env)
    assert "未读" in out
