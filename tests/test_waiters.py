import asyncio

from agentbridge.waiters import Waiters


async def test_returns_immediately_when_predicate_true():
    w = Waiters()
    got = await w.wait(room_id=1, predicate=lambda: ["msg"], timeout=1.0)
    assert got == ["msg"]


async def test_blocks_then_wakes_on_notify():
    w = Waiters()
    box = {"ready": False}

    async def producer():
        await asyncio.sleep(0.05)
        box["ready"] = True
        w.notify(1)

    asyncio.create_task(producer())
    got = await w.wait(1, predicate=lambda: ["X"] if box["ready"] else None, timeout=2.0)
    assert got == ["X"]


async def test_timeout_returns_none():
    w = Waiters()
    got = await w.wait(1, predicate=lambda: None, timeout=0.1)
    assert got is None
