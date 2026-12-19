"""Zwift Click protocol as observed on firmware 1.2.0 (docs/ZWIFT_CLICK_LAB.md, ADR 0022)."""

from dataclasses import dataclass, field

ZWIFT_COMPANY_ID = 0x094A
ZWIFT_SERVICE = "0000fc82-0000-1000-8000-00805f9b34fb"
CH_EVENTS = "00000002-19ca-4651-86e5-fa29dcdd09d1"
CH_COMMAND = "00000003-19ca-4651-86e5-fa29dcdd09d1"
CH_RESPONSE = "00000004-19ca-4651-86e5-fa29dcdd09d1"
RIDE_ON = b"RideOn"
# ADR 0036: the left part (0B, "-") locks its keys about a minute after connecting unless the
# Zwift app unlocked it within the last day. Reset (opcode 0x18) restarts it for another minute.
RESET = bytes([0x18])
LOCKING_KIND = "0b"
# The right part (0A, "+"); together with 0B the two parts of one Click (ADR 0034).
PART_KINDS = ("0a", LOCKING_KIND)

MSG_KEYPAD = 0x23
MSG_BATTERY = 0x19
BIT_SHIFT_UP = 12
BIT_SHIFT_DOWN = 8
SHIFT_BITS = {BIT_SHIFT_UP: 1, BIT_SHIFT_DOWN: -1}


class ClickProtocolError(ValueError):
    """A frame claims a known type but cannot be decoded."""


def decode_varint(data: bytes, offset: int = 0) -> tuple[int, int]:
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
    raise ClickProtocolError("truncated_varint")


def decode_keypad(data: bytes) -> frozenset[int] | None:
    """Pressed bits of a key frame (type 0x23, field 1, active low); None for other frames."""
    if not data or data[0] != MSG_KEYPAD:
        return None
    if len(data) < 3 or data[1] != 0x08:
        raise ClickProtocolError("keypad_without_field_1")
    value, _end = decode_varint(data, 2)
    return frozenset(bit for bit in range(32) if not value >> bit & 1)


def decode_battery(data: bytes) -> int | None:
    """Battery percent from frame type 0x19 (field 2); None for other frames."""
    if not data or data[0] != MSG_BATTERY:
        return None
    if len(data) < 3 or data[1] != 0x10:
        raise ClickProtocolError("battery_without_field_2")
    value, _end = decode_varint(data, 2)
    if value > 100:
        raise ClickProtocolError("battery_out_of_range")
    return value


@dataclass
class ShiftDetector:
    """Turns repeated key states of one or more Click parts into single shift steps.

    Part 0B also reports the "+" key of part 0A, so the states of all parts are merged and only
    the merged rising edge counts. The first state of each part is a baseline and never shifts.
    """

    _parts: dict[str, frozenset[int]] = field(default_factory=dict)

    def pressed(self) -> frozenset[int]:
        merged: frozenset[int] = frozenset()
        for bits in self._parts.values():
            merged |= bits
        return merged

    def update(self, part: str, bits: frozenset[int]) -> tuple[int, ...]:
        baseline = part not in self._parts
        before = self.pressed()
        self._parts[part] = bits
        if baseline:
            return ()
        rising = self.pressed() - before
        return tuple(SHIFT_BITS[bit] for bit in sorted(rising, reverse=True) if bit in SHIFT_BITS)

    def forget(self, part: str) -> None:
        self._parts.pop(part, None)
