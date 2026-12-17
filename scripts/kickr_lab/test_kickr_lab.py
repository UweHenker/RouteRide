"""Binärtestvektoren für das KICKR-Laborwerkzeug (ohne Bluetooth-Hardware)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from kickr_lab import (  # noqa: E402
    MAX_TARGET_POWER_W,
    BikeSample,
    Stage,
    encode_simulation,
    encode_target_power,
    parse_indoor_bike_data,
    parse_plan,
)


def test_target_power_100_w() -> None:
    assert encode_target_power(100) == bytes.fromhex("05 64 00")


def test_target_power_140_w() -> None:
    assert encode_target_power(140) == bytes.fromhex("05 8c 00")


@pytest.mark.parametrize("power_w", [-1, MAX_TARGET_POWER_W + 1])
def test_target_power_out_of_range(power_w: int) -> None:
    with pytest.raises(ValueError):
        encode_target_power(power_w)


def test_simulation_4_percent() -> None:
    # Wind 0, Steigung 400 (0,01 %), Crr 40, Cw 51
    assert encode_simulation(4.0) == bytes.fromhex("11 00 00 90 01 28 33")


def test_simulation_negative_grade() -> None:
    assert encode_simulation(-2.5) == bytes.fromhex("11 00 00 06 ff 28 33")


@pytest.mark.parametrize("grade_percent", [-5.1, 10.1])
def test_simulation_out_of_range(grade_percent: float) -> None:
    with pytest.raises(ValueError):
        encode_simulation(grade_percent)


def test_indoor_bike_data_speed_cadence_power() -> None:
    # Flags 0x0044: Tempo (More Data = 0), Kadenz, Leistung
    data = bytes.fromhex("44 00 d4 08 84 00 64 00")
    assert parse_indoor_bike_data(data) == BikeSample(22.6, 66.0, 100)


def test_indoor_bike_data_skips_optional_fields() -> None:
    # Flags 0x007e: Ø-Tempo, Kadenz, Ø-Kadenz, Distanz (uint24), Widerstand, Leistung
    data = bytes.fromhex("7e 00 d4 08 e8 03 84 00 80 00 10 27 00 05 00 8c 00")
    assert parse_indoor_bike_data(data) == BikeSample(22.6, 66.0, 140)


def test_indoor_bike_data_more_data_without_speed() -> None:
    data = bytes.fromhex("41 00 00 00")
    assert parse_indoor_bike_data(data) == BikeSample(None, None, 0)


def test_parse_plan_mixed() -> None:
    assert parse_plan("20:100,20:4%,30:-1.5%") == [
        Stage("erg", 100.0, 20),
        Stage("grade", 4.0, 20),
        Stage("grade", -1.5, 30),
    ]
