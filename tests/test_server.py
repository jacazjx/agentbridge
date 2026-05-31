import asyncio


async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200 and r.json()["ok"] is True


async def test_room_lifecycle(client):
    r = await client.post("/rooms", json={"topic": "A", "created_by": "claude-code"})
    rid = r.json()["room_id"]
    assert isinstance(rid, str) and rid
    assert [x["id"] for x in (await client.get("/rooms")).json()["rooms"]] == [rid]
    await client.post(f"/rooms/{rid}/join", json={"name": "claude-code"})
    detail = (await client.get(f"/rooms/{rid}")).json()
    assert [m["name"] for m in detail["members"]] == ["claude-code"]


async def test_duplicate_join_conflict(client):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]
    await client.post(f"/rooms/{rid}/join", json={"name": "codex"})
    dup = await client.post(f"/rooms/{rid}/join", json={"name": "codex"})
    assert dup.status_code == 409


async def test_post_message_routing_is_explicit(client):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]
    await client.post(f"/rooms/{rid}/join", json={"name": "claude-code"})
    await client.post(f"/rooms/{rid}/join", json={"name": "codex"})
    r = await client.post(f"/rooms/{rid}/messages",
                          json={"sender": "codex", "to": ["claude-code"],
                                "content": "@Claude please write X"})
    assert r.json()["seq"] >= 1
    msgs = (await client.get(
        f"/rooms/{rid}/messages?after=0&viewer=claude-code")).json()["new"]
    chat = [m for m in msgs if m["kind"] == "chat"][0]
    assert chat["for_me"] is True and chat["to"] == ["claude-code"]


async def test_wait_returns_immediately_when_new_exists(client):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]
    await client.post(f"/rooms/{rid}/join", json={"name": "a"})
    await client.post(f"/rooms/{rid}/messages",
                      json={"sender": "a", "to": ["all"], "content": "hi"})
    r = await client.get(f"/rooms/{rid}/wait?member=b&after=0&timeout=1")
    assert r.json()["wake_reason"] == "all" and len(r.json()["new"]) >= 1


async def test_wait_blocks_then_wakes(client):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]
    await client.post(f"/rooms/{rid}/join", json={"name": "b"})
    head = (await client.get(f"/rooms/{rid}/messages?after=0")).json()["cursor"]

    async def poster():
        await asyncio.sleep(0.1)
        await client.post(f"/rooms/{rid}/messages",
                          json={"sender": "a", "to": ["b"], "content": "ping"})

    task = asyncio.create_task(poster())
    r = await client.get(f"/rooms/{rid}/wait?member=b&after={head}&timeout=3")
    await task
    assert r.json()["wake_reason"] == "mention"


async def test_wait_timeout(client):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]
    r = await client.get(f"/rooms/{rid}/wait?member=b&after=0&timeout=0.3")
    assert r.json()["wake_reason"] == "timeout" and r.json()["new"] == []


async def test_wait_returns_closed(client):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]

    async def closer():
        await asyncio.sleep(0.1)
        await client.post(f"/rooms/{rid}/close")

    task = asyncio.create_task(closer())
    r = await client.get(f"/rooms/{rid}/wait?member=b&after=0&timeout=3")
    await task
    assert r.json()["wake_reason"] == "closed"


async def test_shutdown_broadcasts_then_flags(client):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]
    r = await client.post("/shutdown", json={"confirm": True})
    assert r.json()["ok"] is True
    assert (await client.get(f"/rooms/{rid}")).json()["room"]["status"] == "closed"


async def test_offline_sweep_marks_and_broadcasts(client, app):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]
    await client.post(f"/rooms/{rid}/join", json={"name": "ghost"})
    app.state.db.force_last_seen(rid, "ghost", "2000-01-01T00:00:00+00:00")
    app.state.db.sweep_offline(rid, max_age_seconds=60, broadcast=app.state._broadcast_test)
    members = (await client.get(f"/rooms/{rid}")).json()["members"]
    assert [m for m in members if m["name"] == "ghost"][0]["status"] == "offline"


async def test_concurrent_posts_and_waiters_no_loss(client):
    rid = (await client.post("/rooms", json={"created_by": "x"})).json()["room_id"]
    for n in ["a", "b", "c"]:
        await client.post(f"/rooms/{rid}/join", json={"name": n})
    waiters = [client.get(f"/rooms/{rid}/wait?member=c&after=0&timeout=3") for _ in range(5)]

    async def post_many():
        await asyncio.sleep(0.05)
        for i in range(20):
            await client.post(f"/rooms/{rid}/messages",
                              json={"sender": "a", "to": ["c"], "content": f"m{i}"})

    poster = asyncio.create_task(post_many())
    results = await asyncio.gather(*waiters)
    await poster
    for r in results:
        seqs = [m["seq"] for m in r.json()["new"]]
        assert seqs == sorted(seqs) and len(seqs) == len(set(seqs))
    final = (await client.get(f"/rooms/{rid}/messages?after=0")).json()["new"]
    chat_seqs = [m["seq"] for m in final if m["kind"] == "chat"]
    assert chat_seqs == sorted(chat_seqs) and len(chat_seqs) == 20
