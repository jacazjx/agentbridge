import asyncio
from typing import Callable, Optional


class Waiters:
    """Per-room asyncio.Condition registry. Lost-wakeup-safe: callers pass a
    predicate that is re-checked after every wake (CHECK then WAIT)."""

    def __init__(self):
        self._conds: dict[int, asyncio.Condition] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop):
        """Capture the server's event loop so notify() works from sync routes
        (FastAPI runs sync routes in a threadpool with no running loop)."""
        self._loop = loop

    def _cond(self, room_id: int) -> asyncio.Condition:
        if room_id not in self._conds:
            self._conds[room_id] = asyncio.Condition()
        return self._conds[room_id]

    def notify(self, room_id: int):
        cond = self._conds.get(room_id)
        if cond is None:
            return

        async def _wake():
            async with cond:
                cond.notify_all()

        loop = self._loop
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(_wake(), loop)
        else:
            asyncio.create_task(_wake())

    async def wait(self, room_id: int, predicate: Callable[[], Optional[object]],
                   timeout: float):
        """Return predicate() as soon as it is truthy, or None after `timeout`."""
        cond = self._cond(room_id)
        loop = asyncio.get_event_loop()
        deadline = loop.time() + timeout
        async with cond:
            while True:
                result = predicate()              # CHECK first (lost-wakeup safe)
                if result:
                    return result
                remaining = deadline - loop.time()
                if remaining <= 0:
                    return None
                try:
                    await asyncio.wait_for(cond.wait(), timeout=remaining)
                except asyncio.TimeoutError:
                    return predicate() or None
