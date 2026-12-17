"""Laborwerkzeug: Wahoo KICKR CORE direkt über Bluetooth-FTMS lesen und steuern.

Steht außerhalb der RouteRide-App und nutzt keinen RouteRide-Code. Es dient dazu, das
Trainerverhalten mit einem minimalen FTMS-Client zu prüfen. Achtung: Die Befehle erg,
steigung und plan steuern reale Hardware. Erst aufsitzen und treten, dann starten.

Aufrufe (aus dem Repository-Wurzelverzeichnis):
    python scripts/kickr_lab/kickr_lab.py lesen 30          30 s nur lesen, keine Steuerbefehle
    python scripts/kickr_lab/kickr_lab.py info              Fähigkeiten, keine Steuerbefehle
    python scripts/kickr_lab/kickr_lab.py erg 150 60        60 s lang 150 W (ERG)
    python scripts/kickr_lab/kickr_lab.py steigung 4 120    120 s lang 4 % Steigung
    python scripts/kickr_lab/kickr_lab.py plan 120:100,60:4%,60:200
                                                            Stufen "Sekunden:Watt" oder
                                                            "Sekunden:Prozent%"

Am Ende (auch bei Fehlern oder Strg+C) wird Steigung 0 % gesetzt und FTMS Reset gesendet.
Details und Hardwareergebnisse: docs/KICKR_FTMS_PYTHON_LAB.md
"""

import asyncio
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice

# Unter Windows/Linux die MAC-Adresse; macOS kennt nur geräteeigene UUIDs, dort greift der Name.
TRAINER_ADDRESS = "C8:33:5D:85:B9:B7"
TRAINER_NAME = "KICKR CORE 809F"
SCAN_TIMEOUT_S = 15.0
COMMAND_TIMEOUT_S = 5.0
POLL_INTERVAL_S = 0.5

MAX_TARGET_POWER_W = 300
MIN_GRADE_PERCENT = -5.0
MAX_GRADE_PERCENT = 10.0

# Fahrsimulation: feste Standardwerte, Gewicht verwaltet der Trainer selbst.
SIM_WIND_SPEED_MM_PER_S = 0
SIM_CRR_E4 = 40  # 0,0040
SIM_CW_E2 = 51  # 0,51 kg/m


def uuid16(short_uuid: int) -> str:
    return f"0000{short_uuid:04x}-0000-1000-8000-00805f9b34fb"


FEATURE_UUID = uuid16(0x2ACC)
INDOOR_BIKE_DATA_UUID = uuid16(0x2AD2)
POWER_RANGE_UUID = uuid16(0x2AD8)
CONTROL_POINT_UUID = uuid16(0x2AD9)
MANUFACTURER_UUID = uuid16(0x2A29)
FIRMWARE_UUID = uuid16(0x2A26)

OP_REQUEST_CONTROL = 0x00
OP_RESET = 0x01
OP_SET_TARGET_POWER = 0x05
OP_START_RESUME = 0x07
OP_SET_SIMULATION = 0x11
OP_RESPONSE = 0x80
RESULT_SUCCESS = 0x01

RESULT_TEXT = {
    0x01: "Success",
    0x02: "Op Code not supported",
    0x03: "Invalid Parameter",
    0x04: "Operation Failed",
    0x05: "Control Not Permitted",
}

TARGET_FEATURE_BITS = {
    0: "Geschwindigkeit",
    2: "Widerstandsstufe",
    3: "Leistung (ERG)",
    13: "Fahrsimulation (Steigung/Wind)",
    16: "Raddurchmesser",
}


@dataclass(frozen=True)
class BikeSample:
    speed_kmh: float | None
    cadence_rpm: float | None
    power_w: int | None


@dataclass(frozen=True)
class Stage:
    kind: str  # "erg" oder "grade"
    value: float
    duration_s: int


def parse_indoor_bike_data(data: bytes) -> BikeSample:
    """FTMS Indoor Bike Data (0x2AD2): Tempo, Kadenz und Leistung auswerten."""
    flags = int.from_bytes(data[0:2], "little")
    offset = 2
    speed_kmh = cadence_rpm = None
    power_w = None
    if not flags & 0x0001:  # More Data = 0 -> Momentangeschwindigkeit vorhanden
        speed_kmh = int.from_bytes(data[offset : offset + 2], "little") / 100
        offset += 2
    if flags & 0x0002:  # Durchschnittsgeschwindigkeit
        offset += 2
    if flags & 0x0004:
        cadence_rpm = int.from_bytes(data[offset : offset + 2], "little") / 2
        offset += 2
    if flags & 0x0008:  # Durchschnittskadenz
        offset += 2
    if flags & 0x0010:  # Gesamtdistanz, uint24
        offset += 3
    if flags & 0x0020:  # Widerstandsstufe
        offset += 2
    if flags & 0x0040:
        power_w = int.from_bytes(data[offset : offset + 2], "little", signed=True)
    return BikeSample(speed_kmh, cadence_rpm, power_w)


def encode_target_power(power_w: int) -> bytes:
    if not 0 <= power_w <= MAX_TARGET_POWER_W:
        raise ValueError(f"Sollleistung {power_w} W außerhalb 0–{MAX_TARGET_POWER_W} W")
    return bytes([OP_SET_TARGET_POWER]) + power_w.to_bytes(2, "little", signed=True)


def encode_simulation(grade_percent: float) -> bytes:
    if not MIN_GRADE_PERCENT <= grade_percent <= MAX_GRADE_PERCENT:
        raise ValueError(
            f"Steigung {grade_percent} % außerhalb {MIN_GRADE_PERCENT}–{MAX_GRADE_PERCENT} %"
        )
    grade_e2 = round(grade_percent * 100)
    return (
        bytes([OP_SET_SIMULATION])
        + SIM_WIND_SPEED_MM_PER_S.to_bytes(2, "little", signed=True)
        + grade_e2.to_bytes(2, "little", signed=True)
        + bytes([SIM_CRR_E4, SIM_CW_E2])
    )


def parse_plan(text: str) -> list[Stage]:
    stages = []
    for part in text.split(","):
        seconds, value = part.split(":")
        if value.endswith("%"):
            stages.append(Stage("grade", float(value[:-1].replace(",", ".")), int(seconds)))
        else:
            stages.append(Stage("erg", float(value), int(seconds)))
    return stages


def format_sample(target: str, sample: BikeSample) -> str:
    def show(value: float | int | None) -> str:
        return "-" if value is None else str(value)

    return (
        f"  Vorgabe {target:>8} | Leistung {show(sample.power_w):>4} W | "
        f"Kadenz {show(sample.cadence_rpm):>5} rpm | Tempo {show(sample.speed_kmh):>6} km/h"
    )


class KickrSession:
    def __init__(self, client: BleakClient) -> None:
        self.client = client
        self.target = "-"
        self.samples: list[BikeSample] = []
        self._pending: asyncio.Future[tuple[int, int]] | None = None

    def _on_control_point(self, _: object, data: bytearray) -> None:
        if len(data) >= 3 and data[0] == OP_RESPONSE and self._pending:
            if not self._pending.done():
                self._pending.set_result((data[1], data[2]))

    def _on_bike_data(self, _: object, data: bytearray) -> None:
        sample = parse_indoor_bike_data(bytes(data))
        self.samples.append(sample)
        print(format_sample(self.target, sample))

    async def subscribe_data(self) -> None:
        await self.client.start_notify(INDOOR_BIKE_DATA_UUID, self._on_bike_data)

    async def command(self, payload: bytes) -> None:
        self._pending = asyncio.get_running_loop().create_future()
        await self.client.write_gatt_char(CONTROL_POINT_UUID, payload, response=True)
        op_code, result = await asyncio.wait_for(self._pending, timeout=COMMAND_TIMEOUT_S)
        if result != RESULT_SUCCESS:
            raise RuntimeError(f"Befehl 0x{op_code:02X}: {RESULT_TEXT.get(result, hex(result))}")

    async def take_control(self) -> None:
        await self.client.start_notify(CONTROL_POINT_UUID, self._on_control_point)
        await self.command(bytes([OP_REQUEST_CONTROL]))
        await self.command(bytes([OP_START_RESUME]))

    async def set_power(self, power_w: int) -> None:
        await self.command(encode_target_power(power_w))
        self.target = f"{power_w} W"

    async def set_grade(self, grade_percent: float) -> None:
        await self.command(encode_simulation(grade_percent))
        self.target = f"{grade_percent:+.1f} %"

    async def release(self) -> None:
        for label, payload in (
            ("Steigung 0 %", encode_simulation(0.0)),
            ("Reset", bytes([OP_RESET])),
        ):
            try:
                await self.command(payload)
            except (RuntimeError, TimeoutError) as error:
                print(f"WARNUNG: {label} nicht bestätigt: {error}")


async def find_trainer() -> BLEDevice:
    print(f"Suche {TRAINER_NAME} ...")
    device = await BleakScanner.find_device_by_address(TRAINER_ADDRESS, timeout=SCAN_TIMEOUT_S)
    if device is None:
        device = await BleakScanner.find_device_by_name(TRAINER_NAME, timeout=SCAN_TIMEOUT_S)
    if device is None:
        raise SystemExit(
            "Trainer nicht gefunden. Eingeschaltet und nicht mit Zwift, Wahoo-App "
            "oder RouteRide verbunden?"
        )
    return device


async def with_trainer(action: Callable[[BleakClient], Awaitable[None]]) -> None:
    device = await find_trainer()
    async with BleakClient(device) as client:
        print("Verbunden.")
        await action(client)
    print("Verbindung getrennt.")


async def read_text(client: BleakClient, uuid: str) -> str:
    return (await client.read_gatt_char(uuid)).decode(errors="replace").strip()


async def show_info(client: BleakClient) -> None:
    print(f"Hersteller: {await read_text(client, MANUFACTURER_UUID)}")
    print(f"Firmware:   {await read_text(client, FIRMWARE_UUID)}")
    feature = await client.read_gatt_char(FEATURE_UUID)
    target_bits = int.from_bytes(feature[4:8], "little")
    supported = [name for bit, name in TARGET_FEATURE_BITS.items() if target_bits & (1 << bit)]
    print("Steuerbar:  " + (", ".join(supported) or "nichts gemeldet"))
    power_range = await client.read_gatt_char(POWER_RANGE_UUID)
    min_w = int.from_bytes(power_range[0:2], "little", signed=True)
    max_w = int.from_bytes(power_range[2:4], "little", signed=True)
    step_w = int.from_bytes(power_range[4:6], "little")
    print(f"ERG-Bereich: {min_w} bis {max_w} W (Schritt {step_w} W)")


async def read_only(client: BleakClient, duration_s: int) -> None:
    session = KickrSession(client)
    await session.subscribe_data()
    print(f"Lese {duration_s} s lang, keine Steuerbefehle ...")
    await asyncio.sleep(duration_s)
    print_summary(session.samples)


async def run_stages(client: BleakClient, stages: list[Stage]) -> None:
    session = KickrSession(client)
    await session.subscribe_data()
    try:
        await session.take_control()
        for stage in stages:
            if stage.kind == "erg":
                await session.set_power(int(stage.value))
            else:
                await session.set_grade(stage.value)
            print(f"-> {session.target} für {stage.duration_s} s")
            end = time.monotonic() + stage.duration_s
            while time.monotonic() < end:
                await asyncio.sleep(POLL_INTERVAL_S)
    finally:
        await session.release()
        print_summary(session.samples)


def print_summary(samples: list[BikeSample]) -> None:
    powers_w = [s.power_w for s in samples if s.power_w is not None]
    if powers_w:
        mean_w = sum(powers_w) / len(powers_w)
        print(f"Zusammenfassung: Ø {mean_w:.0f} W, max {max(powers_w)} W, {len(samples)} Werte")


def main(argv: list[str]) -> None:
    if not argv:
        raise SystemExit(__doc__)
    command, args = argv[0].lower(), argv[1:]
    if command == "lesen":
        duration_s = int(args[0]) if args else 15
        asyncio.run(with_trainer(lambda c: read_only(c, duration_s)))
    elif command == "info":
        asyncio.run(with_trainer(show_info))
    elif command in ("erg", "steigung"):
        kind = "erg" if command == "erg" else "grade"
        stage = Stage(kind, float(args[0].replace(",", ".")), int(args[1]) if len(args) > 1 else 60)
        asyncio.run(with_trainer(lambda c: run_stages(c, [stage])))
    elif command == "plan":
        stages = parse_plan(args[0])
        asyncio.run(with_trainer(lambda c: run_stages(c, stages)))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        print("Abgebrochen.")
