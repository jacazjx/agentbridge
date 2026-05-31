"""End-to-end coordination tests driven by mechanical (non-LLM) agents that
obey the AgentBridge protocol. Deterministic: no real models involved.

Note: each `ab` invocation is a fresh subprocess (~0.5s cold start), so transient
wake events (mentions) are sent only after a generous lead that guarantees the
listener's wait subprocess is up and has seeded its cursor at head. Persistent
states (broadcast-in-poll, until-file, closed) are naturally race-free."""
import json
import subprocess
import sys
import threading
import time


def _run(args, env, timeout=30):
    r = subprocess.run([sys.executable, "-m", "agentbridge.client", *args],
                       capture_output=True, text=True, env=env, timeout=timeout)
    return json.loads(r.stdout) if r.stdout.strip() else {}


class FakeAgent:
    def __init__(self, env, room, name):
        self.env, self.room, self.name = env, room, name
        _run(["join", str(room), "--name", name], env)

    def wait(self, mode="active", until_file=None, max_wait=12):
        a = ["wait", str(self.room), "--as", self.name, "--mode", mode,
             "--max-wait", str(max_wait)]
        if until_file:
            a += ["--until-file", until_file]
        return _run(a, self.env, timeout=max_wait + 15)

    def say(self, text, to=None, all=False):
        a = ["say", str(self.room), "--as", self.name, text]
        if all:
            a += ["--all"]
        elif to:
            a += ["--to", to]
        return _run(a, self.env)

    def leave(self):
        return _run(["leave", str(self.room), "--as", self.name], self.env)


def _room(env):
    return _run(["create"], env)["room_id"]


def test_directed_handoff_is_bounded(live_server):
    env = live_server["env"]
    rid = _room(env)
    a = FakeAgent(env, rid, "claude-code")
    b = FakeAgent(env, rid, "codex")
    b_result = {}

    def responder():
        ev = b.wait(mode="idle", max_wait=15)   # idle: wakes only on @me
        b_result["reason"] = ev.get("wake_reason")
        if any(m.get("for_me") for m in ev.get("new", [])):
            b.say("pong", to="claude-code")

    t = threading.Thread(target=responder)
    t.start()
    time.sleep(2.5)                  # ensure b's wait subprocess is established
    a.say("ping", to="codex")        # directed handoff
    t.join(timeout=25)

    assert b_result.get("reason") == "mention"
    msgs = _run(["peek", str(rid), "--after", "0"], env)["new"]
    chat = [m for m in msgs if m["kind"] == "chat"]
    # exactly ping + pong — bounded, NOT exponential
    assert [m["text"] for m in chat] == ["ping", "pong"]


def test_broadcast_all_wakes_everyone_once(live_server):
    env = live_server["env"]
    rid = _room(env)
    leader = FakeAgent(env, rid, "claude-code")
    b = FakeAgent(env, rid, "codex")
    c = FakeAgent(env, rid, "gemini")
    results = {}

    def listen(agent, key):
        ev = agent.wait(mode="idle", max_wait=15)
        results[key] = ev.get("wake_reason")

    tb = threading.Thread(target=listen, args=(b, "b"))
    tc = threading.Thread(target=listen, args=(c, "c"))
    tb.start()
    tc.start()
    time.sleep(2.5)
    leader.say("everyone report", all=True)
    tb.join(25)
    tc.join(25)
    assert results == {"b": "all", "c": "all"}


def test_idle_until_file_then_report(live_server, tmp_path):
    env = live_server["env"]
    rid = _room(env)
    worker = FakeAgent(env, rid, "claude-code")
    FakeAgent(env, rid, "codex")
    sentinel = tmp_path / "EXP_DONE"

    def experiment():
        time.sleep(2.5)
        sentinel.write_text("done")

    threading.Thread(target=experiment).start()
    ev = worker.wait(mode="idle", until_file=str(sentinel), max_wait=15)
    assert ev["wake_reason"] == "external"
    worker.say("experiment finished, results attached", all=True)
    msgs = _run(["peek", str(rid), "--after", "0"], env)["new"]
    assert any("experiment finished" in m["text"] for m in msgs)
