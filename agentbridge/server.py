import os
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from agentbridge.db import Database, DuplicateActiveMember
from agentbridge.waiters import Waiters


class CreateRoom(BaseModel):
    name: str | None = None
    topic: str | None = None
    created_by: str


class JoinRoom(BaseModel):
    name: str
    role: str | None = None
    model: str | None = None


class LeaveRoom(BaseModel):
    name: str


class PostMessage(BaseModel):
    sender: str
    content: str
    to: list[str] | None = None   # explicit routing; ["all"] for broadcast


def build_app(db_path: Path) -> FastAPI:
    app = FastAPI()
    db = Database(db_path)
    db.init()
    waiters = Waiters()
    app.state.db = db
    app.state.waiters = waiters

    def _broadcast(rid, content, kind="control"):
        seq = db.add_message(rid, "system", ["all"], kind, content)
        waiters.notify(rid)
        return seq

    app.state._broadcast_test = _broadcast

    def sweep_offline(rid, max_age_seconds, broadcast):
        for name in db.stale_active_members(rid, max_age_seconds):
            db.mark_offline(rid, name)
            broadcast(rid, f"agent_offline {name}", kind="system")

    db.sweep_offline = lambda rid, max_age_seconds, broadcast: sweep_offline(
        rid, max_age_seconds, broadcast)

    @app.get("/health")
    def health():
        return {"ok": True, "service": "agentbridge"}

    @app.post("/rooms")
    def create_room(body: CreateRoom):
        rid = db.create_room(body.name, body.topic, body.created_by)
        return {"room_id": rid}

    @app.get("/rooms")
    def list_rooms():
        return {"rooms": db.list_rooms()}

    @app.get("/rooms/{rid}")
    def get_room(rid: str):
        room = db.get_room(rid)
        if not room:
            raise HTTPException(404, "no such room")
        return {"room": room, "members": db.list_members(rid)}

    @app.post("/rooms/{rid}/join")
    def join(rid: str, body: JoinRoom):
        if not db.get_room(rid):
            raise HTTPException(404, "no such room")
        try:
            m = db.join(rid, body.name, body.role, body.model)
        except DuplicateActiveMember:
            raise HTTPException(409, f"name '{body.name}' already active in room")
        _broadcast(rid, f"{body.name} joined")
        return {"member": m, "cursor": m["cursor"]}

    @app.post("/rooms/{rid}/leave")
    def leave(rid: str, body: LeaveRoom):
        db.leave(rid, body.name)
        _broadcast(rid, f"{body.name} left")
        return {"ok": True}

    @app.post("/rooms/{rid}/close")
    def close(rid: str):
        _broadcast(rid, "room closed")
        db.close_room(rid)
        return {"ok": True}

    @app.post("/rooms/{rid}/messages")
    def post_message(rid: str, body: PostMessage):
        room = db.get_room(rid)
        if not room or room["status"] != "open":
            raise HTTPException(409, "room not open")
        seq = db.add_message(rid, body.sender, body.to or [], "chat", body.content)
        db.touch(rid, body.sender, status="active")
        waiters.notify(rid)
        return {"seq": seq}

    @app.get("/rooms/{rid}/messages")
    def get_messages(rid: str, after: int = 0, limit: int = 500, viewer: str | None = None):
        return {"new": db.get_messages(rid, after, limit, viewer),
                "cursor": db.max_seq(rid)}

    @app.get("/rooms/{rid}/wait")
    async def wait(rid: str, member: str, after: int = 0, timeout: float = 25.0):
        import asyncio
        waiters.set_loop(asyncio.get_running_loop())  # ensure cross-thread notify works

        def predicate():
            room = db.get_room(rid)
            if not room:
                return {"closed": True, "new": []}
            if room["status"] == "closed":
                return {"closed": True, "new": db.get_messages(rid, after, viewer=member)}
            new = db.get_messages(rid, after, viewer=member)
            return {"closed": False, "new": new} if new else None

        db.touch(rid, member)  # refresh presence for offline detection
        result = await waiters.wait(rid, predicate, timeout=timeout)
        cursor = db.max_seq(rid)
        if result is None:
            return {"room": rid, "new": [], "wake_reason": "timeout", "cursor": cursor}
        new = result["new"]
        if result["closed"]:
            reason = "closed"
        elif any(m["for_me"] and "all" in m["to"] for m in new):
            reason = "all"
        elif any(m["for_me"] for m in new):
            reason = "mention"
        elif new:
            reason = "message"
        else:
            reason = "timeout"
        return {"room": rid, "new": new, "wake_reason": reason, "cursor": cursor}

    @app.post("/shutdown")
    def shutdown(body: dict):
        for room in db.list_rooms():
            _broadcast(room["id"], "server-shutdown")
            db.close_room(room["id"])
        if os.environ.get("AGENTBRIDGE_NO_EXIT") != "1":
            threading.Timer(0.2, lambda: os._exit(0)).start()
        return {"ok": True}

    return app
