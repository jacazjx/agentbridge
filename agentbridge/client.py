import argparse
import json
import sys

import httpx

from agentbridge import config, lifecycle
from agentbridge.waitloop import wait_loop


def _url(path):
    return config.base_url() + path


def _print(obj):
    print(json.dumps(obj, ensure_ascii=False))


def cmd_server(a):
    _print({"start": lifecycle.start, "stop": lifecycle.stop,
            "status": lifecycle.status}[a.action]())


def cmd_create(a):
    lifecycle.ensure()  # best-effort auto-start
    r = httpx.post(_url("/rooms"),
                   json={"name": a.name, "topic": a.topic, "created_by": a.as_ or "unknown"})
    _print(r.json())


def cmd_rooms(a):
    _print(httpx.get(_url("/rooms")).json())


def cmd_join(a):
    payload = {"name": a.name, "role": a.role, "model": a.model}
    r = httpx.post(_url(f"/rooms/{a.room}/join"), json=payload)
    if r.status_code == 409:
        a.name = a.name + "-2"
        payload["name"] = a.name
        r = httpx.post(_url(f"/rooms/{a.room}/join"), json=payload)
    hist = httpx.get(_url(f"/rooms/{a.room}/messages?after=0&viewer={a.name}")).json()
    _print({"joined_as": a.name, **r.json(), "history": hist["new"][-20:]})


def cmd_say(a):
    to = ["all"] if a.all else (a.to.split(",") if a.to else [])
    r = httpx.post(_url(f"/rooms/{a.room}/messages"),
                   json={"sender": a.as_, "to": to, "content": a.text})
    _print(r.json())


def cmd_peek(a):
    _print(httpx.get(
        _url(f"/rooms/{a.room}/messages?after={a.after}&viewer={a.as_ or ''}")).json())


def cmd_wait(a):
    ev = wait_loop(a.room, a.as_, mode=a.mode, until_file=a.until_file,
                   max_wait=a.max_wait, poll_external=a.poll_external)
    _print(ev)


def _cursor_file(room, name):
    return config.home_dir() / f"cursor-{room}-{name}"


def _emit_continuation(fmt, room, name, msgs):
    """Print a tool-specific hook payload that injects unread @me messages and
    asks the agent to respond. The exit hook re-fires afterward, re-parking."""
    lines = [f"[{m['from']} -> {m['to']}] {m['text']}" for m in msgs]
    body = ("AgentBridge 房间 #%s 有新消息给你（%s）：\n%s\n"
            "请用 `ab say %s --as %s --to <对方> \"...\"` 回复；回复后本插件会自动继续为你监听。"
            % (room, name, "\n".join(lines), room, name))
    if fmt == "gemini":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "AfterAgent", "additionalContext": body}},
            ensure_ascii=False))
    else:  # claude / codex share the Stop block+reason contract
        print(json.dumps({"decision": "block", "reason": body}, ensure_ascii=False))


def cmd_hookwait(a):
    """Called by a Stop/AfterAgent hook. Blocks (≈0 token) until an @me/@all
    message arrives, then emits a continuation payload; allows the agent to stop
    when the room is closed or it has left. Re-fires automatically each turn."""
    # Decide whether to stay parked at all.
    try:
        detail = httpx.get(_url(f"/rooms/{a.room}"), timeout=3).json()
    except Exception:
        return  # server unreachable -> allow stop (print nothing)
    room = detail.get("room") if isinstance(detail, dict) else None
    if not room or room.get("status") != "open":
        return  # closed/missing -> allow stop
    members = {m["name"]: m for m in detail.get("members", [])}
    me = members.get(a.as_)
    if not me or me["status"] == "left":
        return  # not an active member -> allow stop

    cf = _cursor_file(a.room, a.as_)
    if cf.exists():
        try:
            after = int(cf.read_text() or 0)
        except Exception:
            after = me.get("cursor", 0)
    else:
        # first attach: start at head so we don't replay old history
        after = httpx.get(
            _url(f"/rooms/{a.room}/messages?after=0"), timeout=3).json()["cursor"]
        cf.write_text(str(after))

    # Loop: ignore timeouts (keep parking, no LLM turn); return on @me/@all or close.
    while True:
        ev = wait_loop(a.room, a.as_, mode="idle", after=after, max_wait=a.max_wait)
        after = ev.get("cursor", after)
        try:
            cf.write_text(str(after))
        except Exception:
            pass
        reason = ev.get("wake_reason")
        if reason in ("mention", "all"):
            for_me = [m for m in ev.get("new", []) if m.get("for_me")]
            _emit_continuation(a.format, a.room, a.as_, for_me)
            return
        if reason == "closed":
            return  # allow stop


def cmd_leave(a):
    _print(httpx.post(_url(f"/rooms/{a.room}/leave"), json={"name": a.as_}).json())


def cmd_close(a):
    _print(httpx.post(_url(f"/rooms/{a.room}/close")).json())


def cmd_kill(a):
    try:
        _print(httpx.post(_url("/shutdown"), json={"confirm": True}, timeout=2).json())
    except Exception:
        _print({"ok": True, "note": "server already down"})


def build_parser():
    p = argparse.ArgumentParser(prog="ab")
    sub = p.add_subparsers(dest="cmd", required=True)

    def room_arg(sp):
        sp.add_argument("room")  # room id is now a compact string code, not an int

    sv = sub.add_parser("server")
    sv.add_argument("action", choices=["start", "stop", "status"])
    sv.set_defaults(fn=cmd_server)

    c = sub.add_parser("create")
    c.add_argument("--name")
    c.add_argument("--topic")
    c.add_argument("--as", dest="as_")
    c.set_defaults(fn=cmd_create)

    sub.add_parser("rooms").set_defaults(fn=cmd_rooms)

    j = sub.add_parser("join")
    room_arg(j)
    j.add_argument("--name", required=True)
    j.add_argument("--role")
    j.add_argument("--model")
    j.set_defaults(fn=cmd_join)

    s = sub.add_parser("say")
    room_arg(s)
    s.add_argument("--as", dest="as_", required=True)
    s.add_argument("--to")
    s.add_argument("--all", action="store_true")
    s.add_argument("text")
    s.set_defaults(fn=cmd_say)

    pk = sub.add_parser("peek")
    room_arg(pk)
    pk.add_argument("--as", dest="as_")
    pk.add_argument("--after", type=int, default=0)
    pk.set_defaults(fn=cmd_peek)

    w = sub.add_parser("wait")
    room_arg(w)
    w.add_argument("--as", dest="as_", required=True)
    w.add_argument("--mode", choices=["active", "idle"], default="active")
    w.add_argument("--until-file", dest="until_file")
    w.add_argument("--max-wait", dest="max_wait", type=float, default=540.0)
    w.add_argument("--poll-external", dest="poll_external", type=float)
    w.set_defaults(fn=cmd_wait)

    hw = sub.add_parser("hookwait")
    room_arg(hw)
    hw.add_argument("--as", dest="as_", required=True)
    hw.add_argument("--format", choices=["claude", "codex", "gemini"], default="claude")
    hw.add_argument("--max-wait", dest="max_wait", type=float, default=25.0)
    hw.set_defaults(fn=cmd_hookwait)

    lv = sub.add_parser("leave")
    room_arg(lv)
    lv.add_argument("--as", dest="as_", required=True)
    lv.set_defaults(fn=cmd_leave)

    cl = sub.add_parser("close")
    room_arg(cl)
    cl.add_argument("--as", dest="as_")
    cl.set_defaults(fn=cmd_close)

    sub.add_parser("kill").set_defaults(fn=cmd_kill)
    return p


def main(argv=None):
    from agentbridge.depcheck import advise
    msg = advise()
    if msg:
        print(msg, file=sys.stderr)
        sys.exit(2)
    args = build_parser().parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
