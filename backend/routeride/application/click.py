"""Zwift Click as a second gear input next to the UI (ADR 0022).

Connects only on an explicit request and uses the same engine gear selection as the UI buttons.
While only one of the two parts is connected, it keeps looking for the missing part in the
background (ADR 0034): a lone part often sends no keys at all. A lost connection is never
re-established by itself. Addresses and serial numbers are never stored or reported.
"""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Literal, Protocol

from routeride.adapters.bleak_click import BleakClickTransport, ClickPart
from routeride.diagnostic_trace import DiagnosticTrace, TraceValue, bluetooth_failure_details
from routeride.domain.click_protocol import (
    BIT_SHIFT_UP,
    LOCKING_KIND,
    PART_KINDS,
    RIDE_ON,
    ClickProtocolError,
    ShiftDetector,
    decode_battery,
    decode_keypad,
)

ClickStatus = Literal[
    "not_integrated", "disconnected", "connecting", "connected", "incompatible", "lost"
]
RIDE_ON_TIMEOUT_S = 5.0
FULL_PARTS = 2
# #178: the search for a missing part scanned 8 s of every 13 s for 20 minutes, next to the
# trainer and other Bluetooth devices. Now it waits 10 s, doubling up to 60 s, and its scan stops
# at the first advertisement of the missing part (at most 8 s): about 20 minutes in all.
SEEK_INTERVAL_S = 10.0
SEEK_PAUSE_MAX_S = 60.0
SEEK_SCAN_S = 8.0
SEEK_ATTEMPTS = 22
# ADR 0035: both parts report every "+" press. A part that stays silent for this many presses
# reported by the other part has stopped sending although Windows still reports it connected.
STALL_PRESSES = 2
# ADR 0036: restart the locking part before its keys lock (45-65 s after connecting).
REFRESH_AFTER_S = 40.0
# ADR 0047: the periodic restart is off unless the rider switches it on. A ride on 20 Dec 2026
# lost the KICKR and both parts while part 0B was being connected again after its restart.
MINUS_REFRESH_DEFAULT = False
REFIND_S = 20.0
# #178: after the reset the part is connected again directly (no active scan); it advertises
# again 0.2-3.5 s after the reset (lab 18 Dec 2026). Only if that fails does the scan follow.
REJOIN_DELAY_S = 1.0
DIRECT_CONNECT_S = 8.0


class ClickTransport(Protocol):
    async def discover(self) -> tuple[ClickPart, ...]: ...

    async def connect(
        self,
        key: str,
        on_frame: Callable[[bytes], None],
        on_response: Callable[[bytes], None],
        on_lost: Callable[[], None],
    ) -> None: ...

    async def disconnect(self) -> None: ...

    async def disconnect_part(self, key: str) -> None: ...

    async def reset_part(self, key: str) -> None: ...

    async def find(self, kind: str, limit_s: float) -> ClickPart | None: ...

    def again(self, key: str, kind: str) -> ClickPart | None: ...


def seek_pauses(first_s: float, max_s: float, attempts: int) -> list[float]:
    """Pauses before each search scan (#178): doubling from first_s, never above max_s."""
    pauses, pause = [], first_s
    for _ in range(attempts):
        pauses.append(pause)
        pause = min(max(first_s, max_s), pause * 2)
    return pauses


class ClickUnavailable(RuntimeError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ClickSnapshot:
    status: ClickStatus
    parts: int
    battery_pct: int | None
    shifts: int
    minus_refresh: bool = MINUS_REFRESH_DEFAULT


ShiftHandler = Callable[[int], Awaitable[None]]


class ClickService:
    def __init__(
        self,
        *,
        bluetooth_enabled: bool,
        transport_factory: Callable[[], ClickTransport] = BleakClickTransport,
        trace: DiagnosticTrace | None = None,
        ride_on_timeout_s: float = RIDE_ON_TIMEOUT_S,
        seek_interval_s: float = SEEK_INTERVAL_S,
        seek_attempts: int = SEEK_ATTEMPTS,
        refresh_after_s: float = REFRESH_AFTER_S,
        refind_s: float = REFIND_S,
        seek_pause_max_s: float = SEEK_PAUSE_MAX_S,
        seek_scan_s: float = SEEK_SCAN_S,
        rejoin_delay_s: float = REJOIN_DELAY_S,
        direct_connect_s: float = DIRECT_CONNECT_S,
        minus_refresh: bool = MINUS_REFRESH_DEFAULT,
    ) -> None:
        self._enabled = bluetooth_enabled
        self._factory = transport_factory
        self._trace = trace
        self._timeout_s = ride_on_timeout_s
        self._seek_interval_s = seek_interval_s
        self._seek_attempts = seek_attempts
        self._seek_task: asyncio.Task[None] | None = None
        self._refresh_after_s = refresh_after_s
        self._refind_s = refind_s
        self._seek_pause_max_s = seek_pause_max_s
        self._seek_scan_s = seek_scan_s
        self._rejoin_delay_s = rejoin_delay_s
        self._direct_connect_s = direct_connect_s
        self._refresh_task: asyncio.Task[None] | None = None
        self._refreshing = False
        self._minus_refresh = minus_refresh
        self._kinds: dict[str, str] = {}
        self._missed: dict[str, int] = {}
        self._transport: ClickTransport | None = None
        self._status: ClickStatus = "disconnected" if bluetooth_enabled else "not_integrated"
        self._parts: set[str] = set()
        self._answered: set[str] = set()
        self._answer = asyncio.Event()
        self._detector = ShiftDetector()
        self._battery: int | None = None
        self._shifts = 0
        self._generation = 0
        self._lock = asyncio.Lock()
        self._shift_lock = asyncio.Lock()
        self._pending: set[asyncio.Task[None]] = set()
        self.shift_handler: ShiftHandler | None = None

    @property
    def status(self) -> ClickStatus:
        return self._status

    def snapshot(self) -> ClickSnapshot:
        # A part restarting for a few seconds (ADR 0036) still counts as connected.
        parts = len(self._parts) + (1 if self._refreshing else 0)
        return ClickSnapshot(self._status, parts, self._battery, self._shifts,
                             self._minus_refresh)

    async def set_minus_refresh(self, enabled: bool) -> ClickSnapshot:
        """Switches the periodic restart of part 0B on or off (ADR 0036, ADR 0047).

        Switching off never interrupts a restart that is already running; the loop ends at its
        next turn. Switching on starts the loop for a connected part 0B.

        #211: only flags and tasks change here, without awaiting anything, so the switch does not
        wait for the connection lock that a scan or restart holds for many seconds. A restart
        loop started here takes the lock itself before it touches Bluetooth.
        """
        if enabled != self._minus_refresh:
            self._minus_refresh = enabled
            self._record("click_minus_refresh_changed", enabled=enabled)
        if enabled and self._status == "connected":
            running = self._refresh_task is not None and not self._refresh_task.done()
            if not running:
                for key in self._parts:
                    self._start_refresh(self._generation, key)
        return self.snapshot()

    def _record(self, event: str, **details: TraceValue) -> None:
        if self._trace is not None:
            self._trace.record(event, **details)

    def _log(self, event: str, **details: TraceValue) -> None:
        """Every Click frame goes to the log file only (ADR 0032); no addresses, no payload."""
        if self._trace is not None:
            self._trace.log_only(event, **details)

    async def connect(self) -> ClickSnapshot:
        if not self._enabled:
            raise ClickUnavailable("bluetooth_disabled")
        # #211: answer at once instead of waiting for a scan or restart that holds the lock.
        if self._status in {"connecting", "connected"}:
            raise ClickUnavailable("already_connected")
        # Search and restart of an earlier, lost connection end before the new one starts.
        self._generation += 1
        await self._stop_seek()
        await self._stop_refresh()
        async with self._lock:
            if self._status in {"connecting", "connected"}:
                raise ClickUnavailable("already_connected")
            await self._release()
            self._generation += 1
            generation = self._generation
            self._status = "connecting"
            self._record("click_connect_started")
            transport = self._factory()
            self._transport = transport
            try:
                started = asyncio.get_running_loop().time()
                parts = await transport.discover()
                self._log_scan("connect", "discover", started, len(parts))
                if not parts:
                    self._status = "disconnected"
                    self._record("click_not_found")
                    raise ClickUnavailable("not_found")
                for part in parts:
                    await self._connect_part(transport, generation, part)
                with suppress(TimeoutError):
                    async with asyncio.timeout(self._timeout_s):
                        while self._answered != self._parts:
                            self._answer.clear()
                            await self._answer.wait()
            except ClickUnavailable:
                await self._release()
                raise
            except Exception as error:
                self._record("click_connect_failed", **bluetooth_failure_details(error))
                await self._release()
                self._status = "disconnected"
                raise ClickUnavailable("connect_failed") from error
            if not self._answered:
                self._record("click_incompatible", parts=len(parts))
                await self._release()
                self._status = "incompatible"
                raise ClickUnavailable("incompatible")
            self._parts &= self._answered
            self._status = "connected"
            self._record("click_connected", parts=len(self._parts),
                         kinds=",".join(sorted(p.kind for p in parts)))
            self._start_seek(generation)
            for key in self._parts:
                self._start_refresh(generation, key)
            return self.snapshot()

    async def _connect_part(self, transport: ClickTransport, generation: int,
                            part: ClickPart) -> None:
        self._kinds[part.key] = part.kind
        await transport.connect(
            part.key,
            lambda data, key=part.key: self._on_frame(generation, key, data),
            lambda data, key=part.key: self._on_response(generation, key, data),
            lambda key=part.key: self._on_lost(generation, key),
        )
        self._parts.add(part.key)

    def _start_seek(self, generation: int) -> None:
        """Look for the missing part while only one is connected (ADR 0034)."""
        if len(self._parts) >= FULL_PARTS or self._status != "connected":
            return
        if self._seek_task is not None and not self._seek_task.done():
            return
        self._record("click_seek_started", parts=len(self._parts))
        self._seek_task = asyncio.get_running_loop().create_task(self._seek(generation))

    def _seeking(self, generation: int) -> bool:
        return (generation == self._generation and self._status == "connected"
                and len(self._parts) < FULL_PARTS)

    async def _seek(self, generation: int) -> None:
        for pause in seek_pauses(self._seek_interval_s, self._seek_pause_max_s,
                                 self._seek_attempts):
            await asyncio.sleep(pause)
            async with self._lock:
                if not self._seeking(generation) or self._transport is None:
                    return
                transport = self._transport
                try:
                    found = await self._scan_missing(transport)
                    tried = set(self._kinds.values())
                    for part in found:
                        if part.kind in tried or not self._seeking(generation):
                            continue
                        tried.add(part.kind)
                        await self._connect_part(transport, generation, part)
                        with suppress(TimeoutError):
                            async with asyncio.timeout(self._timeout_s):
                                while part.key not in self._answered:
                                    self._answer.clear()
                                    await self._answer.wait()
                        if part.key in self._answered:
                            self._record("click_part_added", kind=part.kind,
                                         parts=len(self._parts))
                            self._start_refresh(generation, part.key)
                        else:
                            self._parts.discard(part.key)
                            self._record("click_part_unanswered", kind=part.kind)
                except Exception as error:
                    self._record("click_seek_failed", **bluetooth_failure_details(error))
                if not self._seeking(generation):
                    return
        self._record("click_seek_gave_up", parts=len(self._parts))

    async def _scan_missing(self, transport: ClickTransport) -> tuple[ClickPart, ...]:
        """Scans for the missing part; a known kind ends the scan at its first advertisement."""
        started = asyncio.get_running_loop().time()
        missing = [kind for kind in PART_KINDS if kind not in self._kinds.values()]
        if len(missing) == 1:
            part = await transport.find(missing[0], self._seek_scan_s)
            found: tuple[ClickPart, ...] = () if part is None else (part,)
            self._log_scan("seek", "find", started, len(found))
            return found
        found = await transport.discover()
        self._log_scan("seek", "discover", started, len(found))
        return found

    def _log_scan(self, purpose: str, method: str, started: float, found: int) -> None:
        """#178: every active Bluetooth scan of the Click, to match drop-outs to radio load."""
        self._log("click_scan", purpose=purpose, method=method, found=found,
                  duration_ms=round((asyncio.get_running_loop().time() - started) * 1000))

    def _start_refresh(self, generation: int, key: str) -> None:
        if not self._minus_refresh or self._kinds.get(key) != LOCKING_KIND:
            return
        old = self._refresh_task
        if old is not None and not old.done() and old is not asyncio.current_task():
            old.cancel()  # its part was replaced, e.g. after the search of ADR 0034/0035
        self._refresh_task = asyncio.get_running_loop().create_task(
            self._refresh(generation, key))

    async def _refresh(self, generation: int, key: str) -> None:
        """Restarts the locking part every refresh_after_s and connects it again (ADR 0036)."""
        while True:
            await asyncio.sleep(self._refresh_after_s)
            async with self._lock:
                transport = self._transport
                if generation != self._generation or key not in self._parts \
                        or transport is None or not self._minus_refresh:
                    return
                kind = self._kinds[key]
                self._parts.discard(key)
                self._answered.discard(key)
                self._kinds.pop(key, None)
                self._missed.pop(key, None)
                self._detector.forget(key)
                self._refreshing = True
                loop = asyncio.get_running_loop()
                started = loop.time()
                try:
                    await transport.reset_part(key)
                    part, method = await self._rejoin(transport, generation, key, kind)
                    if part is None:
                        self._record("click_refresh_not_found", kind=kind)
                        break
                    # #169: the part is in _parts again; counting the placeholder as well would
                    # report three parts while it waits for its RideOn answer.
                    self._refreshing = False
                    with suppress(TimeoutError):
                        async with asyncio.timeout(self._timeout_s):
                            while part.key not in self._answered:
                                self._answer.clear()
                                await self._answer.wait()
                    if part.key not in self._answered:
                        self._parts.discard(part.key)
                        self._record("click_part_unanswered", kind=kind)
                        break
                    key = part.key
                    self._record("click_part_refreshed", kind=kind, method=method,
                                 gap_ms=round((loop.time() - started) * 1000))
                except Exception as error:
                    self._record("click_refresh_failed", **bluetooth_failure_details(error))
                    break
                finally:
                    self._refreshing = False
        # The part did not come back: fall back to the search of ADR 0034.
        if generation != self._generation:
            return
        if not self._parts and self._status == "connected":
            self._status = "lost"
            return
        self._start_seek(generation)

    async def _rejoin(self, transport: ClickTransport, generation: int, key: str,
                      kind: str) -> tuple[ClickPart | None, str]:
        """Connects the restarted part again: directly first, a scan only as fallback (#178)."""
        await asyncio.sleep(self._rejoin_delay_s)
        part = transport.again(key, kind)
        if part is not None:
            try:
                async with asyncio.timeout(self._direct_connect_s):
                    await self._connect_part(transport, generation, part)
                return part, "direct"
            except Exception as error:
                self._kinds.pop(part.key, None)
                self._log("click_direct_failed", kind=kind, **bluetooth_failure_details(error))
        loop = asyncio.get_running_loop()
        started = loop.time()
        part = await transport.find(kind, self._refind_s)
        self._log_scan("refresh", "find", started, 0 if part is None else 1)
        if part is None:
            return None, "scan"
        await self._connect_part(transport, generation, part)
        return part, "scan"

    async def _stop_refresh(self) -> None:
        task, self._refresh_task = self._refresh_task, None
        if task is None or task is asyncio.current_task():
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def _stop_seek(self) -> None:
        task, self._seek_task = self._seek_task, None
        if task is None or task is asyncio.current_task():
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def disconnect(self) -> ClickSnapshot:
        self._generation += 1
        await self._stop_seek()
        await self._stop_refresh()
        async with self._lock:
            self._generation += 1
            await self._release()
            if self._enabled:
                self._status = "disconnected"
            self._record("click_disconnected")
            return self.snapshot()

    async def close(self) -> None:
        self._generation += 1
        await self._stop_seek()
        await self._stop_refresh()
        async with self._lock:
            self._generation += 1
            await self._release()
            for task in list(self._pending):
                task.cancel()
            if self._pending:
                await asyncio.gather(*self._pending, return_exceptions=True)

    async def _release(self) -> None:
        transport, self._transport = self._transport, None
        self._parts.clear()
        self._kinds.clear()
        self._missed.clear()
        self._answered.clear()
        self._detector = ShiftDetector()
        self._battery = None
        if transport is not None:
            try:
                await transport.disconnect()
            except Exception as error:
                self._record("click_disconnect_failed", **bluetooth_failure_details(error))

    def _on_response(self, generation: int, key: str, data: bytes) -> None:
        if generation != self._generation:
            return
        if data.startswith(RIDE_ON):
            self._answered.add(key)
            self._answer.set()
        else:
            self._record("click_unexpected_response", length=len(data))

    def _on_lost(self, generation: int, key: str) -> None:
        if generation != self._generation or key not in self._parts:
            return
        self._parts.discard(key)
        self._kinds.pop(key, None)  # may be found and connected again (ADR 0034)
        self._missed.pop(key, None)
        self._detector.forget(key)
        self._record("click_part_lost", remaining=len(self._parts))
        if not self._parts and self._status == "connected":
            self._status = "lost"
        else:
            self._start_seek(generation)

    def _on_frame(self, generation: int, key: str, data: bytes) -> None:
        msg_type = f"{data[0]:02x}" if data else None
        if generation != self._generation or key not in self._answered \
                or key not in self._parts:
            self._log("click_frame_dropped", part=key, msg_type=msg_type, length=len(data),
                      reason="old_connection" if generation != self._generation
                      else "part_not_ready")
            return
        try:
            battery = decode_battery(data)
            if battery is not None:
                self._battery = battery if self._battery is None else min(self._battery, battery)
                return
            bits = decode_keypad(data)
        except ClickProtocolError as error:
            self._record("click_frame_invalid", reason=str(error), length=len(data))
            return
        if bits is None:
            self._log("click_frame", part=key, msg_type=msg_type, length=len(data), keys=None)
            return
        before = self._detector.pressed()
        directions = self._detector.update(key, bits)
        self._watch_stall(key, pressed_now=BIT_SHIFT_UP in self._detector.pressed() - before)
        self._log("click_frame", part=key, msg_type=msg_type, length=len(data),
                  keys=",".join(str(b) for b in sorted(bits)) or "-",
                  shifts=",".join(str(d) for d in directions) or None)
        for direction in directions:
            task = asyncio.get_running_loop().create_task(self._shift(direction))
            self._pending.add(task)
            task.add_done_callback(self._pending.discard)

    def _watch_stall(self, key: str, *, pressed_now: bool) -> None:
        """A part silent while the other reports "+" presses has stalled (ADR 0035).

        Both parts report "+"; "-" comes from part 0B only, so it never counts against 0A.
        """
        self._missed[key] = 0
        if not pressed_now:
            return
        for other in list(self._parts):
            if other == key:
                continue
            self._missed[other] = self._missed.get(other, 0) + 1
            if self._missed[other] >= STALL_PRESSES:
                self._drop_stalled(other)

    def _drop_stalled(self, key: str) -> None:
        generation = self._generation
        self._record("click_part_stalled", kind=self._kinds.get(key, "?"),
                     missed=self._missed.get(key, 0))
        self._on_lost(generation, key)
        transport = self._transport
        if transport is None:
            return

        async def close_part() -> None:
            try:
                await transport.disconnect_part(key)
            except Exception as error:
                self._record("click_disconnect_failed", **bluetooth_failure_details(error))

        task = asyncio.get_running_loop().create_task(close_part())
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def _shift(self, direction: int) -> None:
        async with self._shift_lock:
            handler = self.shift_handler
            if handler is None:
                self._record("click_shift_ignored", direction=direction, reason="no_handler")
                return
            try:
                await handler(direction)
            except LookupError:
                self._record("click_shift_ignored", direction=direction, reason="no_session")
                return
            except Exception as error:
                self._record("click_shift_ignored", direction=direction,
                             reason=type(error).__name__)
                return
            self._shifts += 1
            self._record("click_shift", direction=direction)
