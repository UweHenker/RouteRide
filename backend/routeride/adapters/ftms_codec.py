"""Pure FTMS wire codecs; no Bluetooth access. Sources: docs/FTMS_SPIKE.md."""

import struct
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from routeride.diagnostic_trace import trace_event
from routeride.domain.trainer import SimulationParameters, TelemetryValues, TrainerError


class FTMSProtocolError(TrainerError):
    """A frame cannot be safely interpreted."""


@dataclass(frozen=True)
class FTMSFeatures:
    machine_bits: int
    target_bits: int

    @property
    def simulation(self) -> bool:
        return bool(self.target_bits & (1 << 13))


def decode_features(payload: bytes) -> FTMSFeatures:
    if len(payload) != 8:
        raise FTMSProtocolError("Fitness Machine Feature must contain exactly 8 bytes")
    return FTMSFeatures(*struct.unpack("<II", payload))


def _scaled(value: float, scale: int, low: int, high: int) -> int:
    scaled = Decimal(str(value)) * scale
    if not Decimal(low) <= scaled <= Decimal(high):
        raise ValueError("Simulation parameter exceeds the FTMS wire range")
    return int(scaled.to_integral_value(rounding=ROUND_HALF_UP))


def encode_simulation(parameters: SimulationParameters) -> bytes:
    return struct.pack(
        "<BhhBB",
        0x11,
        _scaled(parameters.wind_mps, 1000, -32768, 32767),
        _scaled(parameters.grade_pct, 100, -32768, 32767),
        _scaled(parameters.rolling_resistance, 10000, 0, 255),
        _scaled(parameters.wind_resistance_kg_per_m, 100, 0, 255),
    )


TARGET_POWER_OPCODE = 0x05
TARGET_POWER_MIN_W = -32768
TARGET_POWER_MAX_W = 32767


def encode_target_power(power_w: int) -> bytes:
    """Set Target Power (FTMS 4.16.2.6): opcode 0x05, sint16 little-endian, 1 W resolution."""
    if type(power_w) is not int or not TARGET_POWER_MIN_W <= power_w <= TARGET_POWER_MAX_W:
        raise ValueError("Target power must be an integer within the FTMS sint16 range")
    return struct.pack("<Bh", TARGET_POWER_OPCODE, power_w)


def decode_target_power(payload: bytes) -> int:
    """Inverse of encode_target_power; used for traces and wire tests."""
    if len(payload) != 3 or payload[0] != TARGET_POWER_OPCODE:
        raise FTMSProtocolError("Not a Set Target Power command")
    return int(struct.unpack("<h", payload[1:])[0])


def response_matches(payload: bytes, opcode: int | None) -> bool:
    return len(payload) == 3 and payload[0] == 0x80 and payload[1] == opcode


def decode_response(payload: bytes, expected_opcode: int) -> int:
    if not response_matches(payload, expected_opcode):
        raise FTMSProtocolError("Control Point indication does not match the pending command")
    if not 1 <= payload[2] <= 5:
        raise FTMSProtocolError("Unknown Control Point result")
    return payload[2]


def decode_indoor_bike_data(payload: bytes) -> TelemetryValues:
    if len(payload) < 2:
        raise FTMSProtocolError("Missing Indoor Bike Data flags")
    flags = int.from_bytes(payload[:2], "little")
    if flags & 0xE000:
        raise FTMSProtocolError("Unsupported Indoor Bike Data flags")
    # Resistance encoding differs in deployed legacy formats. Do not guess its width.
    if flags & (1 << 5):
        raise FTMSProtocolError("Resistance Level layout requires hardware-specific validation")
    offset = 2

    def take(size: int, signed: bool = False) -> int:
        nonlocal offset
        if offset + size > len(payload):
            raise FTMSProtocolError("Truncated Indoor Bike Data")
        value = int.from_bytes(payload[offset : offset + size], "little", signed=signed)
        offset += size
        return value

    speed = take(2) / 360 if not flags & 1 else None  # 0.01 km/h -> m/s
    if flags & (1 << 1):
        take(2)  # Average speed
    cadence = take(2) / 2 if flags & (1 << 2) else None
    if flags & (1 << 3):
        take(2)  # Average cadence
    if flags & (1 << 4):
        take(3)  # Distance
    power = take(2, signed=True) if flags & (1 << 6) else None
    if flags & (1 << 7):
        take(2, signed=True)
    if flags & (1 << 8):
        take(5)  # Energy: uint16 + uint16 + uint8
    heart_rate = take(1) if flags & (1 << 9) else None
    if heart_rate in {0, 255}:
        heart_rate = None
    for bit, size in ((10, 1), (11, 2), (12, 2)):
        if flags & (1 << bit):
            take(size)
    if offset != len(payload):
        raise FTMSProtocolError("Unexpected trailing Indoor Bike Data")
    if power is not None and power < 0:
        # ADR 0021: some trainers report small negative values while coasting.
        trace_event("negative_power_clamped", reported_power_w=power)
        power = 0
    return TelemetryValues(
        power_w=power, speed_mps=speed, cadence_rpm=cadence, heart_rate_bpm=heart_rate
    )
