"""Testvektoren aus dem Click-Mitschnitt vom 18. Dezember 2026 (ohne Hardware)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from click_lab import (  # noqa: E402
    BIT_SHIFT_DOWN,
    BIT_SHIFT_UP,
    KeyTracker,
    decode_battery,
    decode_keypad,
    decode_varint,
    key_label,
)

IDLE = bytes.fromhex("23 08 ff ff ff ff 0f")
PLUS = bytes.fromhex("23 08 ff df ff ff 0f")
MINUS = bytes.fromhex("23 08 ff fd ff ff 0f")


def test_idle_has_no_key() -> None:
    assert decode_keypad(IDLE) == frozenset()


def test_plus_is_bit_12() -> None:
    assert decode_keypad(PLUS) == {BIT_SHIFT_UP}
    assert key_label(frozenset({BIT_SHIFT_UP})) == "+"


def test_minus_is_bit_8() -> None:
    assert decode_keypad(MINUS) == {BIT_SHIFT_DOWN}
    assert key_label(frozenset({BIT_SHIFT_DOWN})) == "-"


def test_other_messages_are_not_keys() -> None:
    assert decode_keypad(bytes.fromhex("19 10 64")) is None
    assert decode_keypad(b"RideOn") is None


def test_battery_100_percent() -> None:
    assert decode_battery(bytes.fromhex("19 10 64")) == 100
    assert decode_battery(IDLE) is None


def test_battery_out_of_range_is_error() -> None:
    with pytest.raises(ValueError):
        decode_battery(bytes.fromhex("19 10 65"))


def test_truncated_varint_is_error() -> None:
    with pytest.raises(ValueError):
        decode_varint(bytes.fromhex("ff ff"))


def test_keypad_without_field_1_is_error() -> None:
    with pytest.raises(ValueError):
        decode_keypad(bytes.fromhex("23 10 ff"))


def test_tracker_reports_one_press_for_repeated_status() -> None:
    tracker = KeyTracker()
    frames = (IDLE, PLUS, PLUS, PLUS, IDLE, IDLE)
    events = [tracker.update(decode_keypad(frame)) for frame in frames]
    downs = [down for down, _up in events if down]
    ups = [up for _down, up in events if up]
    assert downs == [frozenset({BIT_SHIFT_UP})]
    assert ups == [frozenset({BIT_SHIFT_UP})]
