"""Laborwerkzeug für den Zwift Click (ohne RouteRide-Code).

Befund und Protokoll: docs/ZWIFT_CLICK_LAB.md.

Befehle:
  info              Click suchen, Dienste und lesbare Werte anzeigen (sendet nichts).
  listen SEKUNDEN   Nur zuhören; ohne Anmeldung kommen keine Tasten (sendet nichts).
  keys SEKUNDEN     Einmal "RideOn" senden, danach Tastenwechsel dekodiert anzeigen.

Seriennummern und Adressen werden nicht ausgegeben.
"""

from __future__ import annotations

import asyncio
import sys
import time
from dataclasses import dataclass

ZWIFT_COMPANY_ID = 0x094A
ZWIFT_SERVICE = "0000fc82-0000-1000-8000-00805f9b34fb"
CH_EVENTS = "00000002-19ca-4651-86e5-fa29dcdd09d1"
CH_COMMAND = "00000003-19ca-4651-86e5-fa29dcdd09d1"
CH_RESPONSE = "00000004-19ca-4651-86e5-fa29dcdd09d1"
RIDE_ON = b"RideOn"

MSG_KEYPAD = 0x23
MSG_BATTERY = 0x19
BIT_SHIFT_UP = 12
BIT_SHIFT_DOWN = 8
KEY_NAMES = {BIT_SHIFT_UP: "+", BIT_SHIFT_DOWN: "-"}
HIDDEN_DEVICE_INFO = {"00002a25-0000-1000-8000-00805f9b34fb"}  # Seriennummer


def decode_varint(data: bytes, offset: int = 0) -> tuple[int, int]:
    """Protobuf-Varint ab offset; liefert (Wert, Position nach dem Varint)."""
    value = 0
    shift = 0
    for pos in range(offset, len(data)):
        byte = data[pos]
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos + 1
        shift += 7
        if shift > 63:
            break
    raise ValueError("Varint unvollständig")


def decode_keypad(data: bytes) -> frozenset[int] | None:
    """Gedrückte Bits einer Tastenmeldung (0x23, Feld 1); None für andere Meldungen.

    Die Bits sind aktiv-niedrig: 0xFFFFFFFF heißt keine Taste gedrückt.
    """
    if len(data) < 3 or data[0] != MSG_KEYPAD:
        return None
    if data[1] != 0x08:
        raise ValueError("Tastenmeldung ohne Feld 1")
    value, _end = decode_varint(data, 2)
    return frozenset(bit for bit in range(32) if not value >> bit & 1)


def decode_battery(data: bytes) -> int | None:
    """Batterie in Prozent aus Meldung 0x19 (Feld 2); None für andere Meldungen."""
    if len(data) < 3 or data[0] != MSG_BATTERY or data[1] != 0x10:
        return None
    value, _end = decode_varint(data, 2)
    if value > 100:
        raise ValueError("Batteriewert außerhalb 0-100")
    return value


@dataclass
class KeyTracker:
    """Meldet nur Änderungen; der Click sendet etwa zehnmal pro Sekunde denselben Zustand."""

    pressed: frozenset[int] = frozenset()

    def update(self, pressed: frozenset[int]) -> tuple[frozenset[int], frozenset[int]]:
        down = pressed - self.pressed
        up = self.pressed - pressed
        self.pressed = pressed
        return down, up


def key_label(bits: frozenset[int]) -> str:
    return ",".join(KEY_NAMES.get(bit, f"bit{bit}") for bit in sorted(bits))


async def find_clicks(timeout_s: float = 10.0):
    from bleak import BleakScanner

    found = {}

    def on_adv(dev, adv) -> None:
        data = adv.manufacturer_data.get(ZWIFT_COMPANY_ID)
        if data:
            found[dev.address] = (dev, data[:1].hex())

    async with BleakScanner(on_adv):
        await asyncio.sleep(timeout_s)
    if not found:
        raise SystemExit("Kein Zwift Click gefunden. Taste drücken, damit er aufwacht.")
    return sorted(found.values(), key=lambda item: item[1])


async def show_info() -> None:
    from bleak import BleakClient

    for dev, kind in await find_clicks():
        print(f"== Click Kennung {kind}")
        async with BleakClient(dev, timeout=20.0) as client:
            for svc in client.services:
                print(f"SERVICE {svc.uuid}")
                for ch in svc.characteristics:
                    line = f"  {ch.uuid} [{','.join(ch.properties)}]"
                    if "read" in ch.properties and ch.uuid not in HIDDEN_DEVICE_INFO:
                        raw = bytes(await client.read_gatt_char(ch))
                        line += f" = {raw.hex(' ')}"
                    print(line)


async def capture(duration_s: float, ride_on: bool) -> None:
    from bleak import BleakClient

    start = time.monotonic()

    async def one(dev, kind: str) -> None:
        tracker = KeyTracker()

        def on_event(_sender, data: bytearray) -> None:
            raw = bytes(data)
            t = time.monotonic() - start
            pressed = decode_keypad(raw)
            if pressed is not None:
                down, up = tracker.update(pressed)
                if down:
                    print(f"[{kind}] {t:6.2f}s gedrückt {key_label(down)}")
                if up:
                    print(f"[{kind}] {t:6.2f}s losgelassen {key_label(up)}")
                return
            battery = decode_battery(raw)
            if battery is not None:
                return
            print(f"[{kind}] {t:6.2f}s Meldung 0x{raw[0]:02x} ({len(raw)} Byte)")

        def on_response(_sender, data: bytearray) -> None:
            print(f"[{kind}] Antwort {bytes(data)!r}")

        async with BleakClient(dev, timeout=20.0) as client:
            await client.start_notify(CH_EVENTS, on_event)
            await client.start_notify(CH_RESPONSE, on_response)
            if ride_on:
                await client.write_gatt_char(CH_COMMAND, RIDE_ON, response=False)
                print(f"[{kind}] RideOn gesendet")
            await asyncio.sleep(duration_s)

    clicks = await find_clicks()
    results = await asyncio.gather(*(one(d, k) for d, k in clicks), return_exceptions=True)
    for (_dev, kind), result in zip(clicks, results, strict=True):
        if isinstance(result, Exception):
            print(f"[{kind}] Fehler {type(result).__name__}: {result}")


def main(argv: list[str]) -> None:
    if len(argv) < 2 or argv[1] not in {"info", "listen", "keys"}:
        raise SystemExit(__doc__)
    if argv[1] == "info":
        asyncio.run(show_info())
        return
    duration_s = float(argv[2]) if len(argv) > 2 else 30.0
    if not 1 <= duration_s <= 300:
        raise SystemExit("Dauer 1-300 s")
    asyncio.run(capture(duration_s, ride_on=argv[1] == "keys"))


if __name__ == "__main__":
    main(sys.argv)
