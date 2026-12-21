import asyncio
from collections.abc import Callable
from contextlib import suppress
from time import monotonic

from routeride.domain.simulation import validate_speed


class RealtimeClock:
    def now_s(self) -> float:
        return monotonic()

    async def wait(self, interval_s: float) -> None:
        await asyncio.sleep(interval_s)


class ScaledClock:
    """Virtual time running `speed` times faster than real time (#216, ADR 0052).

    Only simulation sessions use it; their MockTrainer and TrainingEngine share one instance, so
    elapsed time, physics and timeouts stay consistent in virtual seconds. Changing the speed keeps
    the virtual time continuous: it never jumps and never runs backwards.
    """

    def __init__(self, speed: int = 1, *, real_s: Callable[[], float] = monotonic) -> None:
        self._real_s = real_s
        self._speed = validate_speed(speed)
        self._anchor_real_s = real_s()
        self._anchor_virtual_s = self._anchor_real_s
        self._changed = asyncio.Event()

    @property
    def speed(self) -> int:
        return self._speed

    def now_s(self) -> float:
        return self._anchor_virtual_s + (self._real_s() - self._anchor_real_s) * self._speed

    def set_speed(self, speed: int) -> None:
        validated = validate_speed(speed)
        virtual_s = self.now_s()
        self._anchor_real_s = self._real_s()
        self._anchor_virtual_s = virtual_s
        self._speed = validated
        self._changed.set()

    async def wait(self, interval_s: float) -> None:
        """Waits `interval_s` virtual seconds; a speed change applies to the rest of the wait."""
        target_s = self.now_s() + interval_s
        while (remaining_s := target_s - self.now_s()) > 0:
            self._changed.clear()
            with suppress(TimeoutError):
                await asyncio.wait_for(self._changed.wait(), remaining_s / self._speed)
