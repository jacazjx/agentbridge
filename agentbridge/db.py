import json
import random
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms(
  id TEXT PRIMARY KEY,
  name TEXT, topic TEXT, status TEXT NOT NULL DEFAULT 'open',
  created_by TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS members(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id TEXT NOT NULL, name TEXT NOT NULL, role TEXT, model TEXT,
  status TEXT NOT NULL DEFAULT 'active', cursor INTEGER NOT NULL DEFAULT 0,
  joined_at TEXT NOT NULL, last_seen_at TEXT NOT NULL,
  UNIQUE(room_id, name));
CREATE TABLE IF NOT EXISTS messages(
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id TEXT NOT NULL, sender TEXT NOT NULL, mentions TEXT NOT NULL DEFAULT '[]',
  kind TEXT NOT NULL DEFAULT 'chat', content TEXT NOT NULL, created_at TEXT NOT NULL);
"""

MAX_MESSAGE_BYTES = 64 * 1024

_B36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def _b36(n: int) -> str:
    if n == 0:
        return "0"
    s = ""
    while n:
        n, r = divmod(n, 36)
        s = _B36[r] + s
    return s


def gen_room_id() -> str:
    """Compact, time-ordered, collision-resistant room code:
    base36(epoch_ms) + 2 random base36 chars (e.g. 'mq3k7f1g')."""
    ms = int(time.time() * 1000)
    suffix = _B36[random.randrange(36)] + _B36[random.randrange(36)]
    return _b36(ms) + suffix


class DuplicateActiveMember(Exception):
    ...


class MessageTooLarge(Exception):
    ...


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """SQLite wrapper. All access is serialized through a single connection
    guarded by a lock (WAL + busy_timeout). Simple and correct for a localhost
    few-agent chat; reads are quick so long-poll never holds the DB while idle."""

    def __init__(self, path: Path):
        self.path = str(path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")

    def init(self):
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def close(self):
        self._conn.close()

    # ---- rooms ----
    def create_room(self, name, topic, created_by) -> str:
        with self._lock:
            for _ in range(10):  # retry on the (rare) same-ms id collision
                rid = gen_room_id()
                try:
                    self._conn.execute(
                        "INSERT INTO rooms(id,name,topic,created_by,created_at)"
                        " VALUES(?,?,?,?,?)", (rid, name, topic, created_by, _now()))
                    self._conn.commit()
                    return rid
                except sqlite3.IntegrityError:
                    continue
            raise RuntimeError("could not generate a unique room id")

    def list_rooms(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM rooms WHERE status='open' ORDER BY id").fetchall()
            return [dict(r) for r in rows]

    def get_room(self, rid) -> dict | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM rooms WHERE id=?", (rid,)).fetchone()
            return dict(r) if r else None

    def close_room(self, rid):
        with self._lock:
            self._conn.execute("UPDATE rooms SET status='closed' WHERE id=?", (rid,))
            self._conn.commit()

    # ---- members ----
    def join(self, rid, name, role=None, model=None) -> dict:
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM members WHERE room_id=? AND name=?", (rid, name)).fetchone()
            now = _now()
            if existing:
                if existing["status"] not in ("left", "offline"):
                    raise DuplicateActiveMember(name)
                self._conn.execute(
                    "UPDATE members SET status='active', last_seen_at=?, role=?, model=? "
                    "WHERE id=?", (now, role, model, existing["id"]))
                self._conn.commit()
                return dict(self._conn.execute(
                    "SELECT * FROM members WHERE id=?", (existing["id"],)).fetchone())
            cur = self._conn.execute(
                "INSERT INTO members(room_id,name,role,model,status,cursor,joined_at,last_seen_at)"
                " VALUES(?,?,?,?, 'active', 0, ?, ?)", (rid, name, role, model, now, now))
            self._conn.commit()
            return dict(self._conn.execute(
                "SELECT * FROM members WHERE id=?", (cur.lastrowid,)).fetchone())

    def leave(self, rid, name):
        with self._lock:
            self._conn.execute(
                "UPDATE members SET status='left', last_seen_at=? WHERE room_id=? AND name=?",
                (_now(), rid, name))
            self._conn.commit()

    def list_members(self, rid) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(
                "SELECT * FROM members WHERE room_id=? ORDER BY id", (rid,)).fetchall()]

    def set_cursor(self, rid, name, seq):
        with self._lock:
            self._conn.execute(
                "UPDATE members SET cursor=MAX(cursor,?) WHERE room_id=? AND name=?",
                (seq, rid, name))
            self._conn.commit()

    def touch(self, rid, name, status=None):
        with self._lock:
            if status:
                self._conn.execute(
                    "UPDATE members SET last_seen_at=?, status=? WHERE room_id=? AND name=?",
                    (_now(), status, rid, name))
            else:
                self._conn.execute(
                    "UPDATE members SET last_seen_at=? WHERE room_id=? AND name=?",
                    (_now(), rid, name))
            self._conn.commit()

    def force_last_seen(self, rid, name, iso):
        with self._lock:
            self._conn.execute(
                "UPDATE members SET last_seen_at=? WHERE room_id=? AND name=?", (iso, rid, name))
            self._conn.commit()

    def stale_active_members(self, rid, max_age_seconds) -> list[str]:
        now = datetime.now(timezone.utc)
        out = []
        for m in self.list_members(rid):
            if m["status"] not in ("active", "idle"):
                continue
            seen = datetime.fromisoformat(m["last_seen_at"])
            if (now - seen).total_seconds() > max_age_seconds:
                out.append(m["name"])
        return out

    def mark_offline(self, rid, name):
        with self._lock:
            self._conn.execute(
                "UPDATE members SET status='offline' WHERE room_id=? AND name=?", (rid, name))
            self._conn.commit()

    # ---- messages ----
    def add_message(self, rid, sender, mentions, kind, content) -> int:
        if len(content.encode("utf-8")) > MAX_MESSAGE_BYTES:
            raise MessageTooLarge()
        mentions = [m for m in (mentions or []) if m != sender]  # drop self-mention
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO messages(room_id,sender,mentions,kind,content,created_at)"
                " VALUES(?,?,?,?,?,?)",
                (rid, sender, json.dumps(mentions), kind, content, _now()))
            self._conn.commit()
            return cur.lastrowid

    def get_messages(self, rid, after=0, limit=500, viewer=None) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages WHERE room_id=? AND seq>? ORDER BY seq LIMIT ?",
                (rid, after, limit)).fetchall()
        out = []
        for r in rows:
            mentions = json.loads(r["mentions"])
            for_me = (bool(viewer) and r["kind"] == "chat" and r["sender"] != viewer
                      and ("all" in mentions or viewer in mentions))
            out.append({
                "seq": r["seq"], "from": r["sender"], "to": mentions,
                "for_me": for_me, "kind": r["kind"],
                "at": r["created_at"][11:19], "text": r["content"]})
        return out

    def max_seq(self, rid) -> int:
        with self._lock:
            r = self._conn.execute(
                "SELECT COALESCE(MAX(seq),0) s FROM messages WHERE room_id=?", (rid,)).fetchone()
            return r["s"]
