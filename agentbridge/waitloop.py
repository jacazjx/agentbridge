import os
import time

import httpx

from agentbridge import config

HEARTBEAT = ("SYSTEM: 任务仍在进行，未收到完成信号。这是防连接超时的心跳返回，"
             "你必须且只能立即原样重发 `ab wait`（相同参数），"
             "禁止任何其他推理、假设或结论。")


def _server_down() -> bool:
    try:
        return httpx.get(config.base_url() + "/health", timeout=0.5).status_code != 200
    except Exception:
        return True


def wait_loop(room, member, mode="active", until_file=None,
              max_wait=540.0, poll_external=None, per_poll=25.0, after=None):
    """Block until a relevant event, returning ONE event dict for the agent.

    active: return on ANY new message.
    idle:   return only on for_me message / until_file appears / room closed.
    Silent internal re-arm until max_wait, then return wake_reason=timeout with
    a hardened heartbeat instruction (never a bare timeout the LLM can misread).

    after: explicit start cursor. If None, seed at the current head so we ignore
    pre-existing history (entering fresh). Pass a saved cursor to avoid missing
    messages that arrived while the caller was busy."""
    base = config.base_url()
    if after is not None:
        cursor = after
    else:
        cursor = 0
        try:
            cursor = httpx.get(
                f"{base}/rooms/{room}/messages?after=0", timeout=5).json()["cursor"]
        except Exception:
            pass
    start = time.monotonic()
    while True:
        if until_file and os.path.exists(until_file):
            return {"room": room, "new": [], "wake_reason": "external", "cursor": cursor}
        remaining = max_wait - (time.monotonic() - start)
        if remaining <= 0:
            return {"room": room, "new": [], "wake_reason": "timeout",
                    "cursor": cursor, "instruction": HEARTBEAT}
        # cap each server long-poll at the remaining budget and the external-check cadence
        poll_t = per_poll
        if poll_external:
            poll_t = min(poll_t, poll_external)
        poll_t = min(poll_t, max(0.5, remaining))
        try:
            r = httpx.get(f"{base}/rooms/{room}/wait",
                          params={"member": member, "after": cursor, "timeout": poll_t},
                          timeout=poll_t + 10)
            ev = r.json()
        except Exception:
            if _server_down():
                return {"room": room, "new": [], "wake_reason": "closed", "cursor": cursor}
            time.sleep(0.5)
            continue
        cursor = ev.get("cursor", cursor)
        new = ev.get("new", [])
        reason = ev.get("wake_reason")
        if reason == "closed":
            return ev
        if mode == "active" and new:
            return ev
        if mode == "idle" and any(m.get("for_me") for m in new):
            return ev
        # idle + ambient-only, or active + timeout poll: swallow and re-arm silently
