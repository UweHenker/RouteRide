import asyncio
from time import monotonic


class RealtimeClock:
    def now_s(self) -> float:
        return monotonic()

    async def wait(self, interval_s: float) -> None:
        await asyncio.sleep(interval_s)
