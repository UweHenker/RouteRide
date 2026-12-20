"""Lokale Logdatei je App-Start (ADR 0031): Fahrt-Ticks, Schaltvorgänge und Fehler."""

import asyncio
import json

from test_ftms_gears import sample
from test_real_ride_load import climb

from routeride.diagnostic_trace import (
    DiagnosticTrace,
    LogFile,
    active_trace,
    error_details,
    set_app_trace,
)


def read(log: LogFile) -> list[dict]:
    return [json.loads(line) for line in log.path.read_text(encoding="utf-8").splitlines()]


def test_ride_ticks_shifts_and_errors_are_written_to_the_log_file(tmp_path):
    log = LogFile(tmp_path / "logs")
    trace = DiagnosticTrace(log)
    set_app_trace(trace)

    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for _ in range(3):
                await sample(engine, clock, cadence=85)
            await engine.change_gear(direction=-1, source="click")
            await sample(engine, clock, cadence=85)
        finally:
            await engine.close()

    try:
        asyncio.run(scenario())
    finally:
        set_app_trace(None)
    entries = read(log)
    ticks = [e for e in entries if e["event"] == "ride_tick"]
    assert len(ticks) >= 4
    assert {"cadence_rpm", "power_w", "speed_kmh", "grade_pct", "gear", "shift_mode",
            "target_power_w", "requested_power_w", "time"} <= set(ticks[-1])
    assert ticks[-1]["shift_mode"] == "manual" and ticks[-1]["gear"] == 9
    # ADR 0046: the look-ahead is logged every tick, also without a shift (even climb: 0).
    assert ticks[0]["grade_change_ahead_pct"] == 0.0
    shift = next(e for e in entries if e["event"] == "manual_shift")
    assert (shift["source"], shift["gear_before"], shift["gear_after"], shift["changed"]) == (
        "click", 10, 9, True)
    # Ticks stay out of the bounded in-memory timeline.
    assert all(e["event"] != "ride_tick" for e in trace.snapshot()["events"])
    assert trace.snapshot()["log_file"] == log.path.name


def test_without_log_dir_nothing_is_written(tmp_path):
    trace = DiagnosticTrace()
    trace.record("x")
    trace.log_only("y")
    assert trace.snapshot()["log_file"] is None
    assert not any(tmp_path.iterdir())


def test_old_log_files_are_removed(tmp_path):
    for _ in range(5):
        LogFile(tmp_path, keep=3)
    assert len(list(tmp_path.glob("routeride-*.jsonl"))) == 3


def test_write_failure_is_reported_not_raised(tmp_path):
    log = LogFile(tmp_path)
    log.path.unlink()
    log.path.mkdir()  # a folder in the way: open() fails
    trace = DiagnosticTrace(log)
    trace.record("event")
    assert trace.snapshot()["log_file_error"] in {"IsADirectoryError", "PermissionError"}


def test_error_details_keep_origin_but_not_transport_messages():
    try:
        raise OSError("device AA:BB:CC:DD:EE:FF unreachable")
    except OSError as error:
        details = error_details(error)
    assert details["error_type"] == "OSError" and details["message"] is None
    try:
        from routeride.domain.gearbox import DEFAULT_GEARBOX, GearboxState
        GearboxState.start(DEFAULT_GEARBOX).shift(2)
    except ValueError as error:
        details = error_details(error)
    assert details["origin"].startswith("gearbox.py:")
    assert details["message"] == "Shift direction must be -1 or +1"
    assert active_trace.get() is None
