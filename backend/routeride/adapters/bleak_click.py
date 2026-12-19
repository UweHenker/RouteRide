"""Optional OS boundary for the Zwift Click (ADR 0022).

Writes only RideOn once per connection and the one-byte reset for the locking part (ADR 0036).
"""

import asyncio
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from routeride.domain.click_protocol import (
    CH_COMMAND,
    CH_EVENTS,
    CH_RESPONSE,
    RESET,
    RIDE_ON,
    ZWIFT_COMPANY_ID,
    ZWIFT_SERVICE,
)

SCAN_S = 8
CONNECT_TIMEOUT_S = 20
MAX_PARTS = 2
RESET_DISCONNECT_S = 5.0


@dataclass(frozen=True)
class ClickPart:
    """A found Click part. `key` is an opaque per-scan id; the address stays in the adapter."""

    key: str
    kind: str


class BleakClickTransport:
    def __init__(self, *, scanner: Any = None, client_factory: Any = None) -> None:
        self._scanner = scanner
        self._client_factory = client_factory
        self._devices: dict[str, Any] = {}
        self._clients: dict[str, Any] = {}
        self._scans = 0

    def _load(self) -> None:
        if self._scanner is None or self._client_factory is None:
            from bleak import BleakClient, BleakScanner

            self._scanner = BleakScanner
            self._client_factory = BleakClient

    async def discover(self) -> tuple[ClickPart, ...]:
        self._load()
        # Connected parts keep their device; keys stay unique across scans (ADR 0034).
        self._devices = {k: d for k, d in self._devices.items() if k in self._clients}
        self._scans += 1
        async with asyncio.timeout(SCAN_S + 4):
            found = await self._scanner.discover(timeout=SCAN_S, return_adv=True)
        parts = []
        for device, advert in found.values():
            data = advert.manufacturer_data.get(ZWIFT_COMPANY_ID)
            services = {s.lower() for s in advert.service_uuids}
            if not data or ZWIFT_SERVICE not in services:
                continue
            key = f"part{len(parts) + 1}" if self._scans == 1 \
                else f"part{len(parts) + 1}s{self._scans}"
            self._devices[key] = device
            parts.append(ClickPart(key, data[:1].hex()))
            if len(parts) >= MAX_PARTS:
                break
        return tuple(sorted(parts, key=lambda p: p.kind))

    async def connect(
        self,
        key: str,
        on_frame: Callable[[bytes], None],
        on_response: Callable[[bytes], None],
        on_lost: Callable[[], None],
    ) -> None:
        if key not in self._devices or key in self._clients:
            raise OSError("Select a Click part from the latest scan")
        loop = asyncio.get_running_loop()

        def lost(_client: Any) -> None:
            loop.call_soon_threadsafe(on_lost)

        def frame(_sender: Any, payload: bytearray) -> None:
            data = bytes(payload)
            loop.call_soon_threadsafe(on_frame, data)

        def response(_sender: Any, payload: bytearray) -> None:
            data = bytes(payload)
            loop.call_soon_threadsafe(on_response, data)

        client = self._client_factory(self._devices[key], disconnected_callback=lost)
        self._clients[key] = client
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT_S):
                await client.connect()
                await client.start_notify(CH_EVENTS, frame)
                await client.start_notify(CH_RESPONSE, response)
                await client.write_gatt_char(CH_COMMAND, RIDE_ON, response=False)
        except BaseException:
            self._clients.pop(key, None)
            with suppress(Exception):
                await client.disconnect()
            raise

    def again(self, key: str, kind: str) -> ClickPart | None:
        """The device of an earlier part under a new key, to connect it again without a scan.

        #178: after a reset the part keeps its device; connecting to it directly lets Windows
        wait for its advertisement instead of an active scan of every device around.
        """
        device = self._devices.get(key)
        if device is None:
            return None
        self._scans += 1
        new_key = f"{kind}d{self._scans}"
        self._devices[new_key] = device
        return ClickPart(new_key, kind)

    async def find(self, kind: str, limit_s: float) -> ClickPart | None:
        """Scans until a part of this kind advertises (it does so right after a reset)."""
        self._load()
        loop = asyncio.get_running_loop()
        found: asyncio.Future[Any] = loop.create_future()

        def on_advert(device: Any, advert: Any) -> None:
            data = advert.manufacturer_data.get(ZWIFT_COMPANY_ID)
            services = {s.lower() for s in advert.service_uuids}
            if data and data[:1].hex() == kind and ZWIFT_SERVICE in services \
                    and not found.done():
                found.set_result(device)

        self._scans += 1
        async with self._scanner(on_advert):
            try:
                device = await asyncio.wait_for(found, limit_s)
            except TimeoutError:
                return None
        key = f"{kind}r{self._scans}"
        self._devices[key] = device
        return ClickPart(key, kind)

    async def reset_part(self, key: str) -> None:
        """Restarts one part with the reset byte; the part drops the connection itself."""
        client = self._clients.pop(key, None)
        if client is None:
            return
        try:
            await client.write_gatt_char(CH_COMMAND, RESET, response=False)
            for _ in range(int(RESET_DISCONNECT_S / 0.1)):
                if not client.is_connected:
                    return
                await asyncio.sleep(0.1)
        finally:
            if client.is_connected:
                await client.disconnect()

    async def disconnect_part(self, key: str) -> None:
        """Closes one part, e.g. one that stopped sending (ADR 0035)."""
        client = self._clients.pop(key, None)
        if client is not None:
            await client.disconnect()

    async def disconnect(self) -> None:
        clients = list(self._clients.values())
        self._clients.clear()
        errors = []
        for client in clients:
            try:
                await client.disconnect()
            except Exception as error:  # collected and re-raised below
                errors.append(error)
        if errors:
            raise OSError("click_disconnect_failed") from errors[0]
