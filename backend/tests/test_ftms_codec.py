import pytest

from routeride.adapters.ftms_codec import (
    FTMSProtocolError,
    decode_features,
    decode_indoor_bike_data,
    decode_response,
    encode_simulation,
)
from routeride.domain.trainer import SimulationParameters, TelemetryValues


def test_simulation_fixed_golden_vector() -> None:
    assert encode_simulation(SimulationParameters(5)) == bytes.fromhex("11 00 00 F4 01 28 1E")


def test_negative_grade_wind_and_decimal_rounding() -> None:
    assert encode_simulation(
        SimulationParameters(-5, wind_mps=-1.5)
    ) == bytes.fromhex("11 24 FA 0C FE 28 1E")
    assert encode_simulation(
        SimulationParameters(0.005, wind_mps=-0.0005)
    ) == bytes.fromhex("11 FF FF 01 00 28 1E")


@pytest.mark.parametrize("parameters", [
    SimulationParameters(327.68),
    SimulationParameters(-327.69),
    SimulationParameters(0, wind_mps=32.768),
    SimulationParameters(0, wind_mps=-32.769),
    SimulationParameters(0, rolling_resistance=0.0256),
    SimulationParameters(0, wind_resistance_kg_per_m=2.56),
])
def test_wire_ranges_are_checked_before_packing(parameters: SimulationParameters) -> None:
    with pytest.raises(ValueError):
        encode_simulation(parameters)


def test_simulation_wire_boundaries() -> None:
    assert encode_simulation(SimulationParameters(
        -327.68, wind_mps=32.767, rolling_resistance=0.0255, wind_resistance_kg_per_m=2.55
    )) == bytes.fromhex("11 FF 7F 00 80 FF FF")


def test_feature_bit_is_in_second_little_endian_word() -> None:
    assert decode_features(bytes.fromhex("00 00 00 00 00 20 00 00")).simulation
    assert not decode_features(bytes.fromhex("00 20 00 00 00 00 00 00")).simulation


@pytest.mark.parametrize("payload", [b"", b"\x00" * 7, b"\x00" * 9])
def test_feature_length(payload: bytes) -> None:
    with pytest.raises(FTMSProtocolError):
        decode_features(payload)


@pytest.mark.parametrize("result", [1, 2, 3, 4, 5])
def test_response_preserves_result(result: int) -> None:
    assert decode_response(bytes((0x80, 0x11, result)), 0x11) == result


@pytest.mark.parametrize("payload", [
    b"", bytes.fromhex("80 11"), bytes.fromhex("80 11 01 00"),
    bytes.fromhex("81 11 01"), bytes.fromhex("80 08 01"),
    bytes.fromhex("80 11 00"), bytes.fromhex("80 11 06"),
])
def test_bad_response(payload: bytes) -> None:
    with pytest.raises(FTMSProtocolError):
        decode_response(payload, 0x11)


def test_golden_indoor_bike_data_converts_to_si() -> None:
    assert decode_indoor_bike_data(
        bytes.fromhex("44 00 08 07 A0 00 96 00")
    ) == TelemetryValues(power_w=150, speed_mps=5, cadence_rpm=80)


def test_more_data_bit_omits_speed_without_reusing_previous_values() -> None:
    decode_indoor_bike_data(bytes.fromhex("44 00 08 07 A0 00 96 00"))
    assert decode_indoor_bike_data(
        bytes.fromhex("45 00 A0 00 96 00")
    ) == TelemetryValues(power_w=150, speed_mps=None, cadence_rpm=80)
    assert decode_indoor_bike_data(b"\x01\x00") == TelemetryValues(None, None, None)
    assert decode_indoor_bike_data(b"\x00\x00\x00\x00") == TelemetryValues(None, 0, None)


def test_skips_supported_optional_fields_without_shifting_instantaneous_values() -> None:
    frame = bytes.fromhex(
        "DE 1F 08 07 10 0E A0 00 B4 00 03 02 01 96 00 A0 00"
        " 01 00 02 00 03 40 2A 05 00 06 00"
    )
    assert decode_indoor_bike_data(frame) == TelemetryValues(150, 5, 80, 64)


@pytest.mark.parametrize("length", range(8))
def test_truncated_instantaneous_frame_is_rejected(length: int) -> None:
    frame = bytes.fromhex("44 00 08 07 A0 00 96 00")
    with pytest.raises(FTMSProtocolError):
        decode_indoor_bike_data(frame[:length])


@pytest.mark.parametrize("payload", [
    bytes.fromhex("00 80 00 00"),  # Reserved flags.
    bytes.fromhex("20 00 00 00 01"),  # Ambiguous legacy Resistance Level layout.
    bytes.fromhex("00 00 00 00 00"),  # Trailing bytes.
])
def test_unsupported_or_invalid_frame_is_rejected(payload: bytes) -> None:
    with pytest.raises(FTMSProtocolError):
        decode_indoor_bike_data(payload)


def test_negative_power_counts_as_zero_with_a_trace_warning() -> None:
    from routeride.diagnostic_trace import DiagnosticTrace, active_trace
    trace = DiagnosticTrace()
    token = active_trace.set(trace)
    try:
        values = decode_indoor_bike_data(bytes.fromhex("40 00 08 07 FF FF"))
    finally:
        active_trace.reset(token)
    assert values.power_w == 0
    events = [e for e in trace.snapshot()["events"] if e["event"] == "negative_power_clamped"]
    assert events and events[0]["reported_power_w"] == -1
