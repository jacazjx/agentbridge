import pytest

from agentbridge.db import DuplicateActiveMember, MessageTooLarge


def test_create_room_returns_unique_string_codes(db):
    a = db.create_room(name=None, topic="task A", created_by="claude-code")
    b = db.create_room(name="x", topic=None, created_by="codex")
    assert isinstance(a, str) and isinstance(b, str)
    assert a and b and a != b          # unique, non-empty
    assert a not in ("1", "2") and b not in ("1", "2")  # not sequential integers
    assert db.get_room(a)["id"] == a


def test_list_rooms_only_open_and_get_room(db):
    rid = db.create_room(None, None, "claude-code")
    assert [r["id"] for r in db.list_rooms()] == [rid]
    assert db.get_room(rid)["status"] == "open"
    db.close_room(rid)
    assert db.list_rooms() == []
    assert db.get_room(rid)["status"] == "closed"


def test_join_and_roster(db):
    rid = db.create_room(None, None, "claude-code")
    m = db.join(rid, "claude-code", role="coder", model="opus")
    assert m["cursor"] == 0 and m["status"] == "active"
    assert [x["name"] for x in db.list_members(rid)] == ["claude-code"]


def test_duplicate_active_name_rejected_but_rejoin_after_leave(db):
    rid = db.create_room(None, None, "x")
    db.join(rid, "codex")
    with pytest.raises(DuplicateActiveMember):
        db.join(rid, "codex")
    db.leave(rid, "codex")
    again = db.join(rid, "codex")
    assert again["status"] == "active"


def test_cursor_and_touch(db):
    rid = db.create_room(None, None, "x")
    db.join(rid, "codex")
    db.set_cursor(rid, "codex", 5)
    db.touch(rid, "codex", status="idle")
    row = [m for m in db.list_members(rid) if m["name"] == "codex"][0]
    assert row["cursor"] == 5 and row["status"] == "idle"


def test_add_message_seq_monotonic_and_get_after(db):
    rid = db.create_room(None, None, "x")
    s1 = db.add_message(rid, "codex", ["claude-code"], "chat", "hi @claude-code")
    s2 = db.add_message(rid, "claude-code", ["all"], "chat", "hello all")
    assert (s1, s2) == (1, 2)
    rows = db.get_messages(rid, after=0)
    assert [r["seq"] for r in rows] == [1, 2]
    assert db.get_messages(rid, after=1)[0]["seq"] == 2


def test_for_me_computed(db):
    rid = db.create_room(None, None, "x")
    db.add_message(rid, "codex", ["claude-code"], "chat", "x")
    db.add_message(rid, "codex", ["all"], "chat", "y")
    db.add_message(rid, "codex", ["gemini"], "chat", "z")
    rows = db.get_messages(rid, after=0, viewer="claude-code")
    assert [r["for_me"] for r in rows] == [True, True, False]
    assert all(not r["for_me"] for r in db.get_messages(rid, after=0, viewer="codex"))


def test_message_size_cap(db):
    rid = db.create_room(None, None, "x")
    with pytest.raises(MessageTooLarge):
        db.add_message(rid, "codex", [], "chat", "z" * 70000)
