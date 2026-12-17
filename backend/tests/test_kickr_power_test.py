"""Standalone four-stage KICKR power test (#139) with simulated trainer and fake GATT."""

import asyncio
import json
import struct
import zipfile

import pytest

from routeride import kickr_power_test as app
from routeride.adapters.bleak_transport import BleakStagePowerTransport
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    POWER_RANGE,
    Advertisement,
    FakeGattTransport,
    FTMSLinkError,
    GattProfile,
)
from routeride.diagnostic_trace import DiagnosticTrace, active_trace
from routeride.domain import stage_power_check as check

FRAME_85_RPM_150_W = bytes.fromhex("44 00 08 07 aa 00 96 00")


class VirtualClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def now(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.t += seconds
        await asyncio.sleep(0)


class RecordingTrainer(app.SimulatedStageTrainer):
    """Records when every target was requested and acknowledged on the virtual clock."""

    def __init__(self, clock: VirtualClock, **kwargs: object) -> None:
        super().__init__(clock, **kwargs)  # type: ignore[arg-type]
        self.timeline: list[tuple[str, int, float]] = []

    async def set_target_power(self, power_w: int) -> int:
        self.timeline.append(("request", power_w, self._clock.now()))
        confirmed = await super().set_target_power(power_w)
        self.timeline.append(("ack", power_w, self._clock.now()))
        return confirmed


def programme(trainer: app.SimulatedStageTrainer, clock: VirtualClock,
              stop_at_s: float | None = None) -> tuple[str, app.StageRunner]:
    trace = DiagnosticTrace()

    async def scenario() -> tuple[str, app.StageRunner]:
        active_trace.set(trace)
        stop = asyncio.Event()
        start = clock.now()

        def status(_status: app.Status) -> None:
            if stop_at_s is not None and clock.now() - start >= stop_at_s:
                stop.set()

        runner = app.StageRunner(trainer, clock, trace, on_status=status)
        outcome = await app.run_programme(runner, stop)
        return outcome, runner

    return asyncio.run(scenario())


def test_programme_ramps_in_confirmed_five_watt_steps_to_four_plateaus():
    plateaus = [step for step in check.STEPS if step.plateau]
    assert [step.target_w for step in plateaus] == [100, 150, 200, 150]
    assert all(step.hold_s == 15 for step in plateaus)
    ramps = [step for step in check.STEPS if not step.plateau]
    assert len(ramps) == 19 + 9 + 9 + 9
    assert all(step.hold_s == 1 and step.target_w % 5 == 0 for step in ramps)
    targets = [step.target_w for step in check.STEPS]
    assert targets[:3] == [5, 10, 15] and max(targets) == 200
    assert all(abs(b - a) == 5 for a, b in zip([0, *targets], targets, strict=False))
    assert check.NOMINAL_S == 60 + 46 and check.NOMINAL_S < check.MAX_S


def test_programme_rejects_targets_above_the_limit_or_off_the_ramp_grid():
    with pytest.raises(ValueError):
        check.build_steps((100, 250))
    with pytest.raises(ValueError):
        check.build_steps((102,))


def test_each_plateau_lasts_fifteen_seconds_from_its_acknowledgement():
    clock = VirtualClock()
    trainer = RecordingTrainer(clock, ack_delay_s=0.4)
    outcome, runner = programme(trainer, clock)
    assert outcome == "completed"
    requests = [power for kind, power, _ in trainer.timeline if kind == "request"]
    assert requests == [step.target_w for step in check.STEPS]
    acks = {i: t for i, (kind, _, t) in enumerate(trainer.timeline) if kind == "ack"}
    for index, step in enumerate(check.STEPS[:-1]):
        acked = acks[2 * index + 1]
        next_request = trainer.timeline[2 * index + 2][2]
        # Hold time begins after the ACK; transitions and ACK latency are additional.
        assert step.hold_s <= next_request - acked < step.hold_s + app.TICK_S + 1e-6
    assert [result.target_w for result in runner.results] == [100, 150, 200, 150]
    reports = [result.report() for result in runner.results]
    assert all(item["within_tolerance"] and item["samples"] > 0 for item in reports)


def test_wire_sequence_requests_control_sets_power_and_starts_once():
    clock = VirtualClock()
    trainer = app.SimulatedStageTrainer(clock)
    assert programme(trainer, clock)[0] == "completed"
    assert trainer.commands[:4] == [b"\x00", bytes.fromhex("05 05 00"), b"\x07",
                                    bytes.fromhex("05 0a 00")]
    assert trainer.commands.count(b"\x07") == 1
    assert bytes.fromhex("05 c8 00") in trainer.commands  # 200 W
    assert all(int.from_bytes(c[1:], "little") <= 200 for c in trainer.commands if c[0] == 5)


def test_stop_ends_the_programme_without_further_targets():
    clock = VirtualClock()
    trainer = app.SimulatedStageTrainer(clock)
    outcome, runner = programme(trainer, clock, stop_at_s=40)
    assert outcome == "stopped_by_user"
    sent = len(trainer.commands)
    stop_confirmed, disconnected = asyncio.run(app.finish(trainer, runner.trace))
    assert (stop_confirmed, disconnected) == (True, True)
    assert trainer.commands[sent:] == [b"\x08\x01"]
    events = [event["event"] for event in runner.trace.snapshot()["events"]]
    assert "stop_requested" in events and "stop_confirmed" in events


def test_stop_wins_while_an_acknowledgement_is_pending():
    clock = VirtualClock()
    trainer = app.SimulatedStageTrainer(clock, ack_missing_at_w=100)

    async def scenario() -> str:
        stop = asyncio.Event()
        runner = app.StageRunner(trainer, clock, DiagnosticTrace())
        asyncio.get_running_loop().call_soon(stop.set)
        return await app.run_programme(runner, stop)

    assert asyncio.run(scenario()) == "stopped_by_user"


@pytest.mark.parametrize(("options", "reason"), [
    ({"ack_missing_at_w": 150}, "ftms_not_confirmed"),
    ({"rejected_at_w": 200}, "ftms_rejected"),
    ({"telemetry_stops_at_s": 30}, "telemetry_stale"),
    ({"link_lost_at_s": 30}, "connection_lost"),
    ({"cadence_rpm": lambda t: 85 if t < 30 else 50}, "cadence_hard_limit"),
    ({"cadence_rpm": lambda t: 85 if t < 30 else 62}, "cadence_soft_limit"),
    ({"cadence_rpm": lambda t: 85 if t < 30 else None}, "telemetry_missing"),
    ({"power_offset_w": 300}, "power_hard_limit"),
    ({"power_offset_w": 40}, "power_soft_limit"),
])
def test_faults_abort_with_a_specific_reason(options, reason):
    clock = VirtualClock()
    trainer = app.SimulatedStageTrainer(clock, **options)
    outcome, runner = programme(trainer, clock)
    assert outcome == reason
    assert app.message(reason)[1]  # Concrete next step for every abort reason.


def test_lost_link_reports_an_unconfirmed_stop():
    clock = VirtualClock()
    trainer = app.SimulatedStageTrainer(clock, link_lost_at_s=30)
    outcome, runner = programme(trainer, clock)
    assert outcome == "connection_lost"
    stop_confirmed, _ = asyncio.run(app.finish(trainer, runner.trace))
    assert stop_confirmed is False
    assert any(e["event"] == "stop_not_confirmed" for e in runner.trace.snapshot()["events"])


def test_watchdog_bounds_the_wall_clock_duration():
    clock = VirtualClock()
    trainer = app.SimulatedStageTrainer(clock)
    runner = app.StageRunner(trainer, clock, DiagnosticTrace(), max_s=20)
    assert asyncio.run(app.run_programme(runner, asyncio.Event())) == "watchdog"


def test_safety_monitor_holds_back_on_soft_limits_and_torque():
    monitor = check.SafetyMonitor(0.0)
    fine = check.Measurement(10.0, 150, 85.0)
    assert monitor.check(fine, 10.0, 200) == check.SafetyVerdict()
    slow = check.Measurement(11.0, 150, 63.0)
    assert monitor.check(slow, 11.0, 200).hold_back
    assert monitor.check(check.Measurement(14.5, 150, 63.0), 14.5).abort_reason == \
        "cadence_soft_limit"
    torque = check.SafetyMonitor(0.0)
    # 200 W at 66 rpm is 28.9 Nm; at the 65 rpm soft limit the guard still allows 200 W.
    assert not torque.check(check.Measurement(1.0, 150, 66.0), 1.0, 200).hold_back
    assert check.crank_torque_nm(200, 60) > check.MAX_TORQUE_NM


def test_start_requires_fresh_steady_cadence():
    assert check.start_problem(None, 5.0) == "telemetry_stale"
    assert check.start_problem(check.Measurement(0.0, 40, 85.0), 5.0) == "telemetry_stale"
    assert check.start_problem(check.Measurement(5.0, 40, None), 5.0) == "telemetry_missing"
    assert check.start_problem(check.Measurement(5.0, 40, 60.0), 5.0) == "start_cadence"
    assert check.start_problem(check.Measurement(5.0, 40, 85.0), 5.0) is None


@pytest.mark.parametrize(("power_range", "problem"), [
    ({"minimum_w": 0, "maximum_w": 2000, "increment_w": 1}, None),
    ({"minimum_w": 0, "maximum_w": 200, "increment_w": 5}, None),
    ({"minimum_w": 0, "maximum_w": 150, "increment_w": 1}, "power_range_maximum_too_low"),
    ({"minimum_w": 0, "maximum_w": 2000, "increment_w": 10}, "power_range_increment_unsuitable"),
    ({"minimum_w": 10, "maximum_w": 2000, "increment_w": 1}, "power_range_minimum_too_high"),
    (None, "power_range_missing"),
])
def test_power_range_must_represent_every_target(power_range, problem):
    assert check.power_range_problem(power_range) == problem


class PowerRangeTransport(FakeGattTransport):
    def __init__(self, power_range: tuple[int, int, int] = (0, 2000, 1), **kwargs):
        super().__init__(
            feature_bytes=struct.pack("<II", 0x4002, 1 << 3),
            profile=GattProfile(frozenset({FTMS_SERVICE}), {
                FEATURE: frozenset({"read"}), POWER_RANGE: frozenset({"read"}),
                BIKE_DATA: frozenset({"notify"}),
                CONTROL_POINT: frozenset({"write", "indicate"}),
            }),
            advertisements=(Advertisement("private-address", "KICKR CORE 809F",
                                          frozenset({FTMS_SERVICE})),),
            **kwargs,
        )
        self.range_bytes = struct.pack("<hhH", *power_range)

    async def read(self, characteristic: str) -> bytes:
        if characteristic == POWER_RANGE and self.connected:
            return self.range_bytes
        return await super().read(characteristic)


def test_bluetooth_trainer_uses_confirmed_ftms_target_power_and_live_data():
    async def scenario():
        transport = PowerRangeTransport()
        trainer = app.BluetoothStageTrainer(transport, "KICKR CORE 809F")
        await trainer.connect("private-address")
        assert transport.sent_commands == []  # No control write while preparing.
        assert trainer.power_range == {"minimum_w": 0, "maximum_w": 2000, "increment_w": 1}
        transport.emit_data(FRAME_85_RPM_150_W)
        await asyncio.sleep(0)
        assert trainer.latest().power_w == 150 and trainer.latest().cadence_rpm == 85
        assert await trainer.set_target_power(100) == 100
        assert transport.sent_commands == [b"\x00", bytes.fromhex("05 64 00"), b"\x07"]
        await trainer.stop()
        assert transport.sent_commands[-1] == b"\x08\x01"
        assert await trainer.disconnect()

    asyncio.run(scenario())


def test_bluetooth_trainer_reports_a_lost_link():
    async def scenario():
        transport = PowerRangeTransport()
        trainer = app.BluetoothStageTrainer(transport, "KICKR CORE 809F")
        await trainer.connect("private-address")
        await asyncio.sleep(0)
        transport.simulate_disconnect()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert trainer.failure == "connection_lost"
        await trainer.disconnect()

    asyncio.run(scenario())


def test_bluetooth_trainer_rejects_a_missing_acknowledgement():
    async def scenario():
        transport = PowerRangeTransport(responses=[bytes((0x80, 0, 1)), None])
        trainer = app.BluetoothStageTrainer(transport, "KICKR CORE 809F")
        trainer._ftms._command_timeout_s = 0.05
        await trainer.connect("private-address")
        with pytest.raises(app.FTMSTimeout):
            await trainer.set_target_power(100)
        await trainer.disconnect()

    asyncio.run(scenario())


class FakeWriteClient:
    def __init__(self) -> None:
        self.is_connected = True
        self.writes: list[bytes] = []

    async def write_gatt_char(self, uuid, payload, response):
        assert uuid == CONTROL_POINT and response is True
        self.writes.append(bytes(payload))


@pytest.mark.parametrize(("payload", "allowed"), [
    (b"\x00", True), (b"\x07", True), (b"\x08\x01", True),
    (bytes.fromhex("05 c8 00"), True), (bytes.fromhex("05 c9 00"), False),
    (bytes.fromhex("05 ff ff"), False), (bytes.fromhex("11 00 00 2c 01 28 33"), False),
    (b"\x08\x02", False),
])
def test_stage_transport_allows_only_bounded_power_and_start_stop(payload, allowed):
    async def scenario():
        transport = BleakStagePowerTransport(max_power_w=200)
        transport._client = FakeWriteClient()
        if allowed:
            await transport.write_control(payload)
            assert transport._client.writes == [payload]
        else:
            with pytest.raises(PermissionError):
                await transport.write_control(payload)

    asyncio.run(scenario())


class ScriptedConsole:
    def __init__(self, answers: list[str | None]) -> None:
        self.answers = list(answers)
        self.lines: list[str] = []

    def say(self, text: str = "") -> None:
        self.lines.append(text)

    async def ask(self, prompt: str) -> str | None:
        self.lines.append(prompt)
        return self.answers.pop(0) if self.answers else None

    async def next_line(self) -> str | None:
        await asyncio.Event().wait()
        return None

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def test_simulated_session_guides_runs_and_writes_shareable_files(tmp_path):
    console = ScriptedConsole(["", "start"])
    report = app.Report(mode="simulation")
    asyncio.run(app.run_session(console, report, clock=VirtualClock(), make_transport=None,
                                preferred_name=app.PREFERRED_TRAINER))
    assert report.outcome == "completed"
    assert report.stop_confirmed is True and report.disconnect_confirmed is True
    assert "START eingeben" in console.text and "Eingabetaste = STOP" in console.text
    assert "Stufe 3/4: 200 W halten" in console.text and "bestätigt 200 W" in console.text
    json_path, csv_path, zip_path = app.write_report(report, tmp_path)
    document = json.loads(json_path.read_text(encoding="utf-8"))
    assert document["format"] == app.REPORT_FORMAT and document["program_version"]
    assert document["result"]["outcome"] == "completed"
    assert [stage["target_w"] for stage in document["result"]["stages"]] == [100, 150, 200, 150]
    events = [event["event"] for event in document["trace"]["events"]]
    assert {"start_confirmed", "ftms_command", "ftms_response", "stage_hold_started",
            "stop_confirmed", "disconnect_confirmed"} <= set(events)
    assert csv_path.read_text(encoding="utf-8").startswith(
        "elapsed_s;phase;stage;requested_w;confirmed_w;measured_power_w;cadence_rpm")
    with zipfile.ZipFile(zip_path) as archive:
        assert sorted(archive.namelist()) == sorted([json_path.name, csv_path.name])


def test_no_load_without_the_explicit_start_word():
    console = ScriptedConsole(["ja", "q"])
    report = app.Report(mode="simulation")
    asyncio.run(app.run_session(console, report, clock=VirtualClock(), make_transport=None,
                                preferred_name=app.PREFERRED_TRAINER))
    assert report.outcome == "not_started" and not report.load_started
    assert report.stop_confirmed is None  # No control was ever requested.
    assert "nur nach der Eingabe START" in console.text


def test_bluetooth_session_rejects_an_unsuitable_power_range_without_control(tmp_path):
    transports: list[PowerRangeTransport] = []

    def make_transport():
        transports.append(PowerRangeTransport(power_range=(0, 150, 1)))
        return transports[-1]

    console = ScriptedConsole(["", ""])
    report = app.Report(mode="bluetooth")
    asyncio.run(app.run_session(console, report, clock=VirtualClock(),
                                make_transport=make_transport,
                                preferred_name=app.PREFERRED_TRAINER))
    assert report.outcome == "power_range_unsuitable"
    assert transports[0].sent_commands == [] and not transports[0].connected
    assert "1. KICKR CORE 809F  (empfohlen)" in console.text
    assert report.disconnect_confirmed is True
    document = json.loads(app.write_report(report, tmp_path)[0].read_text(encoding="utf-8"))
    assert "private-address" not in json.dumps(document)
    assert document["trainer"]["power_range"]["maximum_w"] == 150


def test_busy_trainer_explains_how_to_release_the_connection():
    class BusyTransport(PowerRangeTransport):
        async def connect(self, device_id: str) -> GattProfile:
            raise FTMSLinkError("ftms_link_access_denied", 5)

    console = ScriptedConsole(["", "1", "q"])
    report = app.Report(mode="bluetooth")
    asyncio.run(app.run_session(console, report, clock=VirtualClock(),
                                make_transport=BusyTransport,
                                preferred_name=app.PREFERRED_TRAINER))
    assert report.outcome == "ftms_link_access_denied"
    assert "Zwift, Wahoo-App" in console.text and "erneut suchen" in console.text


def test_missing_bluetooth_and_empty_scan_have_next_steps():
    class Broken(PowerRangeTransport):
        async def discover(self):
            raise OSError("adapter off")

    class Empty(PowerRangeTransport):
        async def discover(self):
            return ()

    for transport, reason in ((Broken, "bluetooth_unavailable"), (Empty, "trainer_not_found")):
        console = ScriptedConsole(["", "q"])
        report = app.Report(mode="bluetooth")
        asyncio.run(app.run_session(console, report, clock=VirtualClock(),
                                    make_transport=transport, preferred_name="KICKR"))
        assert report.outcome == reason
        assert app.message(reason)[1] in console.text


def test_report_is_written_after_a_failure(tmp_path):
    report = app.Report(mode="bluetooth", outcome="connection_lost", stop_confirmed=False,
                        disconnect_confirmed=False)
    json_path, _, zip_path = app.write_report(report, tmp_path / "neu")
    document = json.loads(json_path.read_text(encoding="utf-8"))
    assert document["result"]["stop_confirmed"] is False
    assert document["result"]["next_step"] and zip_path.exists()


def test_status_line_separates_requested_confirmed_and_measured_values():
    status = app.Status(stage=2, plateau=True, requested_w=150, confirmed_w=150,
                        measurement=check.Measurement(0, 147, 86.0), step_remaining_s=9.2,
                        total_remaining_s=60, next_target_w=155, next_is_plateau=False,
                        hold_back=False)
    line = app.describe_status(status)
    assert "Stufe 2/4: 150 W halten, noch 9 s" in line
    assert "angefordert 150 W | bestätigt 150 W | gemessen 147 W | Kadenz 86 U/min" in line


def test_cli_help_and_simulation_entry(tmp_path, monkeypatch, capsys):
    with pytest.raises(SystemExit) as exit_info:
        app.main(["--help"])
    assert exit_info.value.code == 0
    assert "--simulation" in capsys.readouterr().out

    async def fake_session(console, report, **kwargs):
        report.outcome = "completed"

    monkeypatch.setattr(app, "run_session", fake_session)
    assert app.main(["--simulation", "--output-dir", str(tmp_path)]) == 0
    assert len(list(tmp_path.glob("*.zip"))) == 1
    assert "Diagnoseprotokoll gespeichert" in capsys.readouterr().out


def test_program_version_reads_the_build_file(tmp_path, monkeypatch):
    from routeride import build_info

    assert build_info.program_version() == build_info.DEVELOPMENT_VERSION
    monkeypatch.setattr(build_info, "__file__", str(tmp_path / "build_info.py"))
    (tmp_path / "BUILD_VERSION").write_text("0.2.9\n", encoding="ascii")
    assert build_info.program_version() == "0.2.9"

