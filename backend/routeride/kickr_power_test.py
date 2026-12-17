"""Standalone four-stage KICKR power test (#139, ADR 0020). It does not import the server.

The programme ramps in confirmed 5-W steps to 100, 150, 200 and 150 W and holds every
plateau for 15 s from the FTMS acknowledgement of its target. Load is applied only after
an explicit start confirmation; Enter or Ctrl+C stop the test at any time. There is no
automatic restart. The diagnosis files are written on success, failure and abort.
"""

import argparse
import asyncio
import csv
import io
import json
import os
import platform
import sys
import tempfile
import threading
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Any, Protocol

from routeride.adapters.ftms_codec import FTMSProtocolError, encode_target_power
from routeride.adapters.ftms_trainer import (
    FTMSCommandRejected,
    FTMSPreparationError,
    FTMSTimeout,
    FTMSTrainer,
)
from routeride.adapters.ftms_transport import Advertisement, FTMSLinkError, GattTransport
from routeride.build_info import program_version
from routeride.diagnostic_trace import DiagnosticTrace, active_trace, bluetooth_failure_details
from routeride.domain import stage_power_check as check
from routeride.domain.trainer import TrainerConnectionLost, TrainerError, TrainerNotConnected

PREFERRED_TRAINER = "KICKR CORE 809F"
SCAN_TIMEOUT_S = 12.0
CONNECT_TIMEOUT_S = 40.0
COMMAND_TIMEOUT_S = 4.0
# The adapter's own stream watchdog stays behind the programme's 3-s staleness limit.
STREAM_TIMEOUT_S = 10.0
FINISH_TIMEOUT_S = 8.0
TICK_S = 0.2
STATUS_INTERVAL_S = 1.0
REPORT_FORMAT = "routeride-kickr-leistungstest"


class Clock(Protocol):
    def now(self) -> float: ...

    async def sleep(self, seconds: float) -> None: ...


class MonotonicClock:
    def now(self) -> float:
        return monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class StageTrainer(Protocol):
    name: str
    power_range: dict[str, int] | None
    samples: list[check.Measurement]
    failure: str | None

    @property
    def control_attempted(self) -> bool: ...

    def latest(self) -> check.Measurement | None: ...

    async def set_target_power(self, power_w: int) -> int: ...

    async def stop(self) -> None: ...

    async def disconnect(self) -> bool: ...


class BluetoothStageTrainer:
    """FTMS target power over an injected GATT transport; telemetry is pumped in the background."""

    def __init__(self, transport: GattTransport, name: str) -> None:
        self.name = name
        self.samples: list[check.Measurement] = []
        self.failure: str | None = None
        self._transport = transport
        self._ftms = FTMSTrainer(
            transport, command_timeout_s=COMMAND_TIMEOUT_S, telemetry_timeout_s=STREAM_TIMEOUT_S,
            defer_control=True, power_mode=True, connection_timeout_s=CONNECT_TIMEOUT_S,
        )
        self._pump: asyncio.Task[None] | None = None

    @property
    def power_range(self) -> dict[str, int] | None:
        return self._ftms.power_range

    @property
    def reported_features(self) -> dict[str, int] | None:
        return self._ftms.reported_features

    @property
    def control_attempted(self) -> bool:
        return self._ftms.control_attempted

    async def connect(self, device_id: str) -> None:
        await self._ftms.connect(device_id)
        self._pump = asyncio.create_task(self._read_telemetry())

    async def _read_telemetry(self) -> None:
        try:
            async for sample in self._ftms.telemetry():
                power = sample.values.power_w
                self.samples.append(check.Measurement(
                    sample.monotonic_s, None if power is None else round(power),
                    sample.values.cadence_rpm,
                ))
        except FTMSProtocolError:
            self.failure = "ftms_protocol"
        except TrainerError as error:
            if not self._transport.connected:
                self.failure = "connection_lost"
            else:
                self.failure = "telemetry_stale" if "stale" in str(error) else "connection_lost"

    def latest(self) -> check.Measurement | None:
        return self.samples[-1] if self.samples else None

    async def set_target_power(self, power_w: int) -> int:
        return await self._ftms.set_target_power(power_w)

    async def stop(self) -> None:
        await self._ftms.stop()

    async def disconnect(self) -> bool:
        if self._pump is not None:
            self._pump.cancel()
            await asyncio.gather(self._pump, return_exceptions=True)
        await self._ftms.disconnect()
        return not self._transport.connected


class SimulatedStageTrainer:
    """Trainer without Bluetooth for software checks and a dry run of the guidance."""

    def __init__(
        self, clock: Clock, *, cadence_rpm: float | Callable[[float], float | None] = 85.0,
        ack_delay_s: float = 0.15, sample_interval_s: float = 0.25,
        ack_missing_at_w: int | None = None, rejected_at_w: int | None = None,
        telemetry_stops_at_s: float | None = None, link_lost_at_s: float | None = None,
        stop_fails: bool = False, power_offset_w: int = 0,
        power_range: dict[str, int] | None = None,
    ) -> None:
        self.name = "Simulierter Trainer (ohne Bluetooth)"
        self.power_range = power_range or {"minimum_w": 0, "maximum_w": 2000, "increment_w": 1}
        self.reported_features: dict[str, int] | None = None
        self.samples: list[check.Measurement] = []
        self.failure: str | None = None
        self.commands: list[bytes] = []
        self.connected = True
        self.confirmed_w: int | None = None
        self._clock = clock
        self._cadence = cadence_rpm
        self._ack_delay_s = ack_delay_s
        self._interval_s = sample_interval_s
        self._ack_missing_at_w = ack_missing_at_w
        self._rejected_at_w = rejected_at_w
        self._telemetry_stops_at_s = telemetry_stops_at_s
        self._link_lost_at_s = link_lost_at_s
        self._stop_fails = stop_fails
        self._offset_w = power_offset_w
        self._control_attempted = False
        self._started_at = clock.now()
        self._next_sample_s = self._started_at

    @property
    def control_attempted(self) -> bool:
        return self._control_attempted

    def _update(self) -> None:
        now = self._clock.now()
        if self._link_lost_at_s is not None and now - self._started_at >= self._link_lost_at_s:
            if self.connected:
                self.connected = False
                self.failure = "connection_lost"
            return
        while self._next_sample_s <= now:
            at = self._next_sample_s
            self._next_sample_s += self._interval_s
            if (self._telemetry_stops_at_s is not None
                    and at - self._started_at >= self._telemetry_stops_at_s):
                continue
            cadence = self._cadence(at - self._started_at) if callable(self._cadence) \
                else self._cadence
            # Unloaded flywheel: a small free-running power; ERG: the confirmed target.
            base = 40 if self.confirmed_w is None else self.confirmed_w
            wobble = (len(self.samples) % 5) - 2
            self.samples.append(check.Measurement(at, max(0, base + self._offset_w + wobble),
                                                  cadence))

    def latest(self) -> check.Measurement | None:
        self._update()
        return self.samples[-1] if self.samples else None

    async def _exchange(self, payload: bytes, *, missing: bool = False,
                        rejected: bool = False) -> None:
        trace = active_trace.get()
        if trace is not None:
            trace.record("ftms_command", opcode=payload[0], payload_hex=payload.hex(" "),
                         simulated=True)
        self._update()
        if not self.connected:
            raise TrainerConnectionLost("Simulated link lost")
        self.commands.append(payload)
        await self._clock.sleep(COMMAND_TIMEOUT_S if missing else self._ack_delay_s)
        if missing:
            raise FTMSTimeout("Control Point command/indication timed out")
        result = 3 if rejected else 1
        if trace is not None:
            trace.record("ftms_response", opcode=payload[0], result=result,
                         response_hex=bytes((0x80, payload[0], result)).hex(" "), simulated=True)
        if rejected:
            raise FTMSCommandRejected(f"FTMS opcode {payload[0]:02x} rejected: result {result}")

    async def set_target_power(self, power_w: int) -> int:
        if not self._control_attempted:
            self._control_attempted = True
            await self._exchange(b"\x00")
        await self._exchange(encode_target_power(power_w),
                             missing=power_w == self._ack_missing_at_w,
                             rejected=power_w == self._rejected_at_w)
        first = self.confirmed_w is None
        self.confirmed_w = power_w
        if first:
            await self._exchange(b"\x07")
        return power_w

    async def stop(self) -> None:
        self._update()
        if not self.connected:
            raise TrainerNotConnected("Simulated stop could not be sent")
        if self._stop_fails:
            raise FTMSTimeout("Stop was not acknowledged")
        await self._exchange(b"\x08\x01")
        self.confirmed_w = None

    async def disconnect(self) -> bool:
        self.connected = False
        return True


@dataclass(frozen=True)
class Status:
    stage: int
    plateau: bool
    requested_w: int | None
    confirmed_w: int | None
    measurement: check.Measurement | None
    step_remaining_s: float | None
    total_remaining_s: float
    next_target_w: int | None
    next_is_plateau: bool
    hold_back: bool


class ProgrammeAborted(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def classify_trainer_error(error: Exception) -> str:
    if isinstance(error, FTMSTimeout):
        return "ftms_not_confirmed"
    if isinstance(error, FTMSCommandRejected):
        return "ftms_rejected"
    if isinstance(error, FTMSProtocolError):
        return "ftms_protocol"
    if isinstance(error, (TrainerConnectionLost, TrainerNotConnected)):
        return "connection_lost"
    return "trainer_error"


@dataclass
class SampleRow:
    elapsed_s: float
    phase: str
    stage: int
    requested_w: int | None
    confirmed_w: int | None
    measured_power_w: int | None
    cadence_rpm: float | None


class StageRunner:
    """Sends every step only after the previous one was acknowledged and the rider is safe."""

    def __init__(
        self, trainer: StageTrainer, clock: Clock, trace: DiagnosticTrace, *,
        steps: tuple[check.Step, ...] = check.STEPS, max_s: float = check.MAX_S,
        on_status: Callable[[Status], None] | None = None,
    ) -> None:
        self.trainer = trainer
        self.clock = clock
        self.trace = trace
        self.steps = steps
        self.max_s = max_s
        self.on_status = on_status
        self.requested_w: int | None = None
        self.confirmed_w: int | None = None
        self.rows: list[SampleRow] = []
        self.results: list[check.StageResult] = []
        self.started_at = clock.now()
        self._sample_index = len(trainer.samples)
        self._index = 0
        self._step_started: float | None = None
        self._stage_result: check.StageResult | None = None
        self._monitor = check.SafetyMonitor(self.started_at)

    def _collect(self, now: float) -> None:
        step = self.steps[self._index] if self._index < len(self.steps) else None
        for sample in self.trainer.samples[self._sample_index:]:
            in_hold = (step is not None and step.plateau and self._step_started is not None
                       and sample.received_at_s >= self._step_started)
            self.rows.append(SampleRow(
                round(sample.received_at_s - self.started_at, 3),
                "hold" if in_hold else "ramp", step.stage if step else 0,
                self.requested_w, self.confirmed_w, sample.power_w, sample.cadence_rpm,
            ))
            if (in_hold and self._stage_result is not None and sample.power_w is not None
                    and self._step_started is not None
                    and sample.received_at_s - self._step_started >= check.SETTLE_S):
                self._stage_result.add(sample.power_w)
        self._sample_index = len(self.trainer.samples)

    def _check(self, next_target_w: int | None) -> check.SafetyVerdict:
        now = self.clock.now()
        latest = self.trainer.latest()
        self._collect(now)
        if self.trainer.failure is not None:
            raise ProgrammeAborted(self.trainer.failure)
        if now - self.started_at > self.max_s:
            raise ProgrammeAborted("watchdog")
        verdict = self._monitor.check(latest, now, next_target_w)
        if verdict.abort_reason is not None:
            raise ProgrammeAborted(verdict.abort_reason)
        self._emit(latest, now, verdict.hold_back)
        return verdict

    def _emit(self, latest: check.Measurement | None, now: float, hold_back: bool) -> None:
        if self.on_status is None or self._index >= len(self.steps):
            return
        step = self.steps[self._index]
        elapsed = 0.0 if self._step_started is None else now - self._step_started
        following = self.steps[self._index + 1] if self._index + 1 < len(self.steps) else None
        self.on_status(Status(
            stage=step.stage, plateau=step.plateau, requested_w=self.requested_w,
            confirmed_w=self.confirmed_w, measurement=latest,
            step_remaining_s=(max(0.0, step.hold_s - elapsed)
                              if step.plateau and self._step_started is not None else None),
            total_remaining_s=check.remaining_s(self.steps, self._index, elapsed),
            next_target_w=None if following is None else following.target_w,
            next_is_plateau=following is not None and following.plateau,
            hold_back=hold_back,
        ))

    async def run(self) -> None:
        for index, step in enumerate(self.steps):
            self._index, self._step_started = index, None
            while self._check(step.target_w).hold_back:
                await self.clock.sleep(TICK_S)
            self.requested_w = step.target_w
            self.trace.record("target_requested", stage=step.stage, target_w=step.target_w,
                              plateau=step.plateau)
            try:
                confirmed = await self.trainer.set_target_power(step.target_w)
            except TrainerError as error:
                self.trace.record("target_failed", target_w=step.target_w,
                                  error_type=type(error).__name__)
                raise ProgrammeAborted(classify_trainer_error(error)) from error
            if confirmed != step.target_w:
                raise ProgrammeAborted("target_not_representable")
            self.confirmed_w = confirmed
            self._step_started = self.clock.now()
            self.trace.record("target_confirmed", stage=step.stage, target_w=confirmed,
                              plateau=step.plateau)
            if step.plateau:
                self._stage_result = check.StageResult(step.stage, step.target_w)
                self.trace.record("stage_hold_started", stage=step.stage, target_w=confirmed,
                                  hold_s=step.hold_s)
            while self.clock.now() - self._step_started < step.hold_s:
                await self.clock.sleep(TICK_S)
                self._check(None)
            if self._stage_result is not None:
                self.results.append(self._stage_result)
                self.trace.record("stage_hold_finished", **{
                    key: value for key, value in self._stage_result.report().items()
                    if isinstance(value, (int, float, bool)) or value is None
                })
                self._stage_result = None
        self._index = len(self.steps)
        self.trace.record("programme_completed")


async def run_programme(runner: StageRunner, stop_requested: asyncio.Event) -> str:
    """Run until completion, abort reason or an explicit stop; the stop wins at once."""
    programme = asyncio.create_task(runner.run())
    stopper = asyncio.create_task(stop_requested.wait())
    try:
        done, _ = await asyncio.wait({programme, stopper}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        stopper.cancel()
        if not programme.done():
            programme.cancel()
        results = await asyncio.gather(programme, stopper, return_exceptions=True)
    if programme in done and not programme.cancelled():
        error = results[0]
        if error is None:
            return "completed"
        if isinstance(error, ProgrammeAborted):
            return error.reason
        runner.trace.record("programme_failed", error_type=type(error).__name__)
        return "programme_failed"
    runner.trace.record("stop_requested")
    return "stopped_by_user"


async def finish(trainer: StageTrainer, trace: DiagnosticTrace) -> tuple[bool | None, bool]:
    """End load control and disconnect; report whether each was confirmed."""
    stop_confirmed: bool | None = None
    if trainer.control_attempted:
        trace.record("stop_sent")
        try:
            async with asyncio.timeout(FINISH_TIMEOUT_S):
                await trainer.stop()
        except Exception as error:
            stop_confirmed = False
            trace.record("stop_not_confirmed", **bluetooth_failure_details(error))
        else:
            stop_confirmed = True
            trace.record("stop_confirmed")
    try:
        async with asyncio.timeout(FINISH_TIMEOUT_S):
            disconnected = await trainer.disconnect()
    except Exception as error:
        disconnected = False
        trace.record("disconnect_failed", **bluetooth_failure_details(error))
    trace.record("disconnect_confirmed" if disconnected else "disconnect_not_confirmed")
    return stop_confirmed, disconnected


# Reason code -> (what happened, concrete next step).
MESSAGES: dict[str, tuple[str, str]] = {
    "completed": ("Alle vier Stufen wurden gefahren.",
                  "Prüfe die Auswertung unten und gib bei Bedarf die ZIP-Datei weiter."),
    "stopped_by_user": ("Der Test wurde mit Stop beendet.",
                        "Programm bei Bedarf neu starten; es gibt keinen automatischen Neustart."),
    "not_started": ("Es wurde keine Last zugeschaltet.",
                    "Programm neu starten, wenn du den Test fahren möchtest."),
    "bluetooth_unavailable": (
        "Bluetooth ist ausgeschaltet oder nicht verfügbar.",
        "Bluetooth in den Windows-Einstellungen einschalten und das Programm neu starten."),
    "trainer_not_found": (
        "Es wurde kein Bluetooth-Trainer gefunden.",
        "KICKR einschalten, Pedale kurz drehen und andere Trainer-Apps schließen. "
        "Dann erneut suchen."),
    "ftms_link_access_denied": (
        "Windows hat die Verbindung verweigert; der Trainer ist vermutlich belegt.",
        "RouteRide, Zwift, Wahoo-App und Smartphone-Apps schließen oder deren Bluetooth "
        "ausschalten, KICKR 10 s stromlos machen und erneut suchen."),
    "ftms_link_timeout": (
        "Die Bluetooth-Verbindung kam nicht rechtzeitig zustande.",
        "Andere Trainer-Apps trennen, Abstand zum PC verringern, KICKR neu starten und "
        "erneut suchen."),
    "connect_failed": (
        "Die Verbindung zum Trainer ist fehlgeschlagen.",
        "Andere Trainer-Apps schließen, KICKR neu starten und erneut suchen."),
    "ftms_target_power_unsupported": (
        "Der Trainer meldet keine FTMS-Leistungsvorgabe (ERG).",
        "Firmware des KICKR in der Wahoo-App aktualisieren; ohne ERG ist der Test nicht möglich."),
    "ftms_power_range_unavailable": (
        "Der Trainer meldet keinen lesbaren Leistungsbereich.",
        "Firmware aktualisieren und den Test erneut starten. Ohne Leistungsbereich keine Last."),
    "ftms_power_range_incompatible": (
        "Der gemeldete Leistungsbereich ist für den Test ungeeignet.",
        "Diagnose-ZIP weitergeben; der Test bleibt ohne Last."),
    "power_range_unsuitable": (
        "Der gemeldete Leistungsbereich deckt 100–200 W in 5-W-Schritten nicht ab.",
        "Diagnose-ZIP weitergeben; der Test bleibt ohne Last."),
    "ftms_preparation_failed": (
        "Das FTMS-Profil des Trainers konnte nicht vorbereitet werden.",
        "KICKR neu starten, andere Apps schließen und erneut versuchen."),
    "telemetry_stale": (
        "Es kamen keine aktuellen Messwerte vom Trainer.",
        "Gleichmäßig weitertreten, Bluetooth-Abstand prüfen und den Test neu starten."),
    "telemetry_missing": (
        "Der Trainer lieferte keine Leistung oder Kadenz.",
        "Prüfen, ob die Kadenz in der Wahoo-App angezeigt wird, dann den Test neu starten."),
    "start_cadence": (
        f"Die Kadenz liegt nicht zwischen {check.START_MIN_CADENCE_RPM} und "
        f"{check.MAX_CADENCE_RPM} U/min.",
        "Gleichmäßig mit etwa 80–90 U/min treten und START erneut eingeben."),
    "connection_lost": (
        "Die Bluetooth-Verbindung ist abgebrochen.",
        "Abstand und Energiesparmodus prüfen, KICKR neu starten und den Test neu starten."),
    "ftms_not_confirmed": (
        "Der Trainer hat einen Sollwert nicht rechtzeitig bestätigt.",
        "Andere Apps schließen, KICKR neu starten und den Test erneut starten."),
    "ftms_rejected": (
        "Der Trainer hat einen Sollwert abgelehnt.",
        "Diagnose-ZIP weitergeben; der Test ist für diesen Trainer nicht freigegeben."),
    "ftms_protocol": (
        "Der Trainer sendete eine nicht auswertbare FTMS-Nachricht.",
        "Diagnose-ZIP weitergeben."),
    "target_not_representable": (
        "Der Trainer hat einen anderen Sollwert bestätigt als angefordert.",
        "Diagnose-ZIP weitergeben."),
    "cadence_hard_limit": (
        f"Die Kadenz lag unter {check.HARD_MIN_CADENCE_RPM} oder über "
        f"{check.HARD_MAX_CADENCE_RPM} U/min.",
        "Ausrollen lassen. Für einen neuen Versuch gleichmäßig mit 80–90 U/min treten."),
    "cadence_soft_limit": (
        f"Die Kadenz lag länger als {check.GRACE_S:g} s außerhalb von "
        f"{check.MIN_CADENCE_RPM}–{check.MAX_CADENCE_RPM} U/min.",
        "Für einen neuen Versuch gleichmäßig mit 80–90 U/min treten."),
    "power_hard_limit": (
        f"Die gemessene Leistung lag über {check.HARD_MAX_MEASURED_POWER_W} W.",
        "Diagnose-ZIP weitergeben; keinen weiteren Versuch ohne Klärung."),
    "power_soft_limit": (
        f"Die gemessene Leistung lag länger als {check.GRACE_S:g} s über "
        f"{check.MAX_MEASURED_POWER_W} W.",
        "Diagnose-ZIP weitergeben; keinen weiteren Versuch ohne Klärung."),
    "watchdog": (
        f"Der Test überschritt die Höchstdauer von {check.MAX_S:g} s.",
        "Diagnose-ZIP weitergeben; vermutlich kamen Bestätigungen zu langsam."),
    "programme_failed": ("Ein unerwarteter Programmfehler ist aufgetreten.",
                         "Diagnose-ZIP weitergeben."),
    "cancelled_by_user": ("Das Programm wurde mit Strg+C beendet.",
                          "Programm bei Bedarf neu starten."),
    "startup_failed": ("Das Programm konnte nicht starten.", "Diagnose-ZIP weitergeben."),
}


def message(reason: str) -> tuple[str, str]:
    return MESSAGES.get(reason, ("Der Test wurde beendet.", "Diagnose-ZIP weitergeben."))


@dataclass
class Report:
    mode: str
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    trace: DiagnosticTrace = field(default_factory=DiagnosticTrace)
    trainer_name: str | None = None
    power_range: dict[str, int] | None = None
    reported_features: dict[str, int] | None = None
    outcome: str = "not_started"
    load_started: bool = False
    stop_confirmed: bool | None = None
    disconnect_confirmed: bool | None = None
    rows: list[SampleRow] = field(default_factory=list)
    stages: list[dict[str, object]] = field(default_factory=list)

    def document(self) -> dict[str, object]:
        title, next_step = message(self.outcome)
        return {
            "format": REPORT_FORMAT, "version": 1, "program_version": program_version(),
            "created_at": self.started_at.isoformat(),
            "finished_at": datetime.now(UTC).isoformat(),
            "platform": platform.system(), "os_version": platform.version(),
            "mode": self.mode,
            "trainer": {"name": self.trainer_name, "power_range": self.power_range,
                        "reported_features": self.reported_features},
            "programme": {
                "plateaus_w": list(check.PLATEAUS_W), "hold_s": check.HOLD_S,
                "hold_starts": "nach FTMS-Bestätigung des Sollwerts",
                "ramp_w_per_step": check.STEP_W, "ramp_step_s": check.STEP_INTERVAL_S,
                "max_target_w": check.MAX_POWER_W, "max_torque_nm": check.MAX_TORQUE_NM,
                "watchdog_s": check.MAX_S, "stale_s": check.STALE_S,
            },
            "result": {
                "outcome": self.outcome, "message": title, "next_step": next_step,
                "load_started": self.load_started, "stop_confirmed": self.stop_confirmed,
                "disconnect_confirmed": self.disconnect_confirmed,
                "stages": self.stages,
                "evaluation_note": "Hinweis aus Messwerten, keine automatische Hardwareabnahme.",
            },
            "samples": len(self.rows),
            "trace": self.trace.snapshot(),
        }

    def csv_text(self) -> str:
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";", lineterminator="\n")
        writer.writerow(["elapsed_s", "phase", "stage", "requested_w", "confirmed_w",
                         "measured_power_w", "cadence_rpm"])
        for row in self.rows:
            writer.writerow([row.elapsed_s, row.phase, row.stage, row.requested_w,
                             row.confirmed_w, row.measured_power_w, row.cadence_rpm])
        return buffer.getvalue()


def write_report(report: Report, directory: Path) -> tuple[Path, Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    stem = report.started_at.strftime("KICKR-Leistungstest-%Y%m%d-%H%M%SZ")
    json_path, csv_path, zip_path = (directory / f"{stem}{suffix}"
                                     for suffix in (".json", ".csv", ".zip"))
    document = json.dumps(report.document(), indent=2, ensure_ascii=False) + "\n"
    json_path.write_text(document, encoding="utf-8")
    csv_path.write_text(report.csv_text(), encoding="utf-8")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(json_path.name, document)
        archive.writestr(csv_path.name, report.csv_text())
    return json_path, csv_path, zip_path


def default_output_directory() -> Path:
    downloads = Path.home() / "Downloads"
    if downloads.is_dir():
        return downloads / "RouteRide-Leistungstest"
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir())
    return base / "RouteRide" / "Diagnose"


class Console(Protocol):
    def say(self, text: str = "") -> None: ...

    async def ask(self, prompt: str) -> str | None: ...

    async def next_line(self) -> str | None: ...


class TerminalConsole:
    """stdin lines arrive through a daemon thread so the event loop keeps running."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[str | None] | None = None

    def _start(self) -> asyncio.Queue[str | None]:
        if self._queue is None:
            queue: asyncio.Queue[str | None] = asyncio.Queue()
            loop = asyncio.get_running_loop()

            def read() -> None:
                while True:
                    line = sys.stdin.readline()
                    loop.call_soon_threadsafe(queue.put_nowait, line.rstrip("\r\n") if line
                                              else None)
                    if not line:
                        return

            threading.Thread(target=read, name="console-input", daemon=True).start()
            self._queue = queue
        return self._queue

    def say(self, text: str = "") -> None:
        print(text, flush=True)

    async def ask(self, prompt: str) -> str | None:
        queue = self._start()
        while not queue.empty():
            queue.get_nowait()  # Discard Enter presses typed before the question.
        print(f"{prompt} ", end="", flush=True)
        return await queue.get()

    async def next_line(self) -> str | None:
        return await self._start().get()


def describe_status(status: Status) -> str:
    def value(number: float | None, unit: str) -> str:
        return "unbekannt" if number is None else f"{number:.0f} {unit}"

    measurement = status.measurement
    stage = f"Stufe {status.stage}/{len(check.PLATEAUS_W)}"
    if status.plateau and status.step_remaining_s is not None:
        phase = f"{stage}: {status.confirmed_w} W halten, noch {status.step_remaining_s:.0f} s"
    elif status.plateau:
        phase = f"{stage}: warte auf Bestätigung von {status.requested_w} W"
    else:
        phase = f"{stage}: kontrollierter Übergang ({check.STEP_W} W/s)"
    if status.next_target_w is None:
        upcoming = "Ende: Laststeuerung wird beendet und der Trainer getrennt"
    elif status.next_is_plateau or status.plateau:
        upcoming = (f"{status.next_target_w} W halten" if status.next_is_plateau
                    else f"Übergang Richtung Stufe {status.stage + 1}")
    else:
        upcoming = f"nächster Schritt {status.next_target_w} W"
    hint = " | Werte prüfen, Sollwert wird gehalten" if status.hold_back else ""
    return (f"{phase} | angefordert {value(status.requested_w, 'W')} | bestätigt "
            f"{value(status.confirmed_w, 'W')} | gemessen "
            f"{value(None if measurement is None else measurement.power_w, 'W')} | Kadenz "
            f"{value(None if measurement is None else measurement.cadence_rpm, 'U/min')} | "
            f"gesamt noch ca. {status.total_remaining_s:.0f} s | danach: {upcoming}{hint}")


INTRO = f"""
=== RouteRide – Wahoo-KICKR-Leistungstest (4 Stufen) ===
Programmversion {program_version()}

Ablauf: {' → '.join(f'{w} W' for w in check.PLATEAUS_W)}, jede Stufe {check.HOLD_S:g} s ab
Bestätigung des Sollwerts durch den Trainer. Dazwischen kontrollierte Übergänge mit
{check.STEP_W} W pro Sekunde (zählen zusätzlich). Dauer insgesamt etwa {check.NOMINAL_S:.0f} s.

Vorbereitung:
  1. RouteRide, Zwift, Wahoo-App und andere Trainer-Apps schließen. Am Smartphone
     Bluetooth ausschalten, damit die Verbindung frei ist.
  2. KICKR einschalten, Fahrrad sicher einspannen, einen mittleren Gang wählen.
  3. Während des Tests gleichmäßig mit etwa 80–90 U/min treten.
Sicherheit: Abbruch bei Kadenz unter {check.HARD_MIN_CADENCE_RPM} oder über \
{check.HARD_MAX_CADENCE_RPM} U/min, über
{check.HARD_MAX_MEASURED_POWER_W} W Messleistung oder fehlenden Messwerten; \
{check.MIN_CADENCE_RPM}–{check.MAX_CADENCE_RPM} U/min und
{check.MAX_MEASURED_POWER_W} W dürfen höchstens {check.GRACE_S:g} s verletzt werden.
"""


def reason_for_connect_error(error: Exception) -> str:
    if isinstance(error, FTMSLinkError):
        return error.reason if error.reason in MESSAGES else "connect_failed"
    if isinstance(error, FTMSPreparationError):
        stage = str(error)
        return stage if stage in MESSAGES else "ftms_preparation_failed"
    return "connect_failed"


async def choose_and_connect(
    console: Console, report: Report, make_transport: Callable[[], Any], preferred_name: str
) -> BluetoothStageTrainer | None:
    trace = report.trace
    while True:
        answer = await console.ask("Eingabetaste = Trainer suchen, q = beenden:")
        if answer is None or answer.strip().casefold() == "q":
            return None
        transport = make_transport()
        console.say("Suche Bluetooth-Trainer (etwa 5 Sekunden) …")
        trace.record("scan_started")
        try:
            async with asyncio.timeout(SCAN_TIMEOUT_S):
                found: tuple[Advertisement, ...] = await transport.discover()
        except Exception as error:
            trace.record("scan_failed", **bluetooth_failure_details(error))
            report.outcome = "bluetooth_unavailable"
            title, next_step = message("bluetooth_unavailable")
            console.say(f"{title}\nNächster Schritt: {next_step}")
            continue
        trace.record("scan_finished", devices=len(found),
                     preferred_found=any(d.name == preferred_name for d in found))
        if not found:
            report.outcome = "trainer_not_found"
            title, next_step = message("trainer_not_found")
            console.say(f"{title}\nNächster Schritt: {next_step}")
            continue
        devices = sorted(found, key=lambda device: device.name != preferred_name)
        console.say("Gefundene Trainer:")
        for number, device in enumerate(devices, start=1):
            marker = "  (empfohlen)" if device.name == preferred_name else ""
            console.say(f"  {number}. {device.name}{marker}")
        choice = await console.ask("Nummer wählen (Eingabetaste = 1), s = neu suchen, "
                                   "q = beenden:")
        if choice is None or choice.strip().casefold() == "q":
            return None
        if choice.strip().casefold() == "s":
            continue
        text = choice.strip() or "1"
        if not text.isdigit() or not 1 <= int(text) <= len(devices):
            console.say("Ungültige Auswahl. Bitte erneut suchen.")
            continue
        selected = devices[int(text) - 1]
        report.trainer_name = selected.name
        trace.record("trainer_selected", name=selected.name)
        console.say(f"Verbinde mit {selected.name} und lese den Leistungsbereich "
                    f"(bis {CONNECT_TIMEOUT_S:.0f} s) …")
        trainer = BluetoothStageTrainer(transport, selected.name)
        try:
            await trainer.connect(selected.device_id)
        except Exception as error:
            reason = reason_for_connect_error(error)
            report.power_range = trainer.power_range
            report.reported_features = trainer.reported_features
            trace.record("connect_failed", reason=reason, **bluetooth_failure_details(error))
            report.outcome = reason
            title, next_step = message(reason)
            console.say(f"{title}\nNächster Schritt: {next_step}")
            if reason in {"ftms_target_power_unsupported", "ftms_power_range_unavailable",
                          "ftms_power_range_incompatible"}:
                return None
            continue
        trace.record("connected", name=selected.name)
        return trainer


async def wait_for_start(console: Console, trainer: StageTrainer, clock: Clock,
                         report: Report) -> bool:
    console.say(
        "\nSchritt 2 – Startfreigabe\nBeginne jetzt gleichmäßig zu treten (80–90 U/min). "
        "Noch ist keine Last zugeschaltet.\nWährend des Tests beendet die Eingabetaste "
        "(oder Strg+C) den Test sofort: STOP.")
    while True:
        answer = await console.ask(
            "Wenn du gleichmäßig trittst: START eingeben und Eingabetaste drücken "
            "(q = ohne Last beenden):")
        if answer is None or answer.strip().casefold() == "q":
            report.trace.record("start_declined")
            return False
        if answer.strip().casefold() != "start":
            console.say("Die Last wird nur nach der Eingabe START zugeschaltet.")
            continue
        if trainer.failure is not None:
            report.outcome = trainer.failure
            return False
        latest = trainer.latest()
        problem = check.start_problem(latest, clock.now())
        if problem is None:
            report.trace.record("start_confirmed",
                                cadence_rpm=None if latest is None else latest.cadence_rpm)
            return True
        report.trace.record("start_refused", reason=problem)
        title, next_step = message(problem)
        current = ("keine aktuellen Messwerte" if latest is None else
                   f"Kadenz {latest.cadence_rpm or 0:.0f} U/min, Leistung "
                   f"{latest.power_w if latest.power_w is not None else 'unbekannt'} W")
        console.say(f"{title} Aktuell: {current}.\nNächster Schritt: {next_step}")


async def drive(console: Console, trainer: StageTrainer, clock: Clock, report: Report) -> None:
    last_print = [float("-inf")]

    def show(status: Status) -> None:
        now = clock.now()
        if now - last_print[0] >= STATUS_INTERVAL_S:
            last_print[0] = now
            console.say(describe_status(status))

    console.say("\nSchritt 3 – Test läuft. Eingabetaste = STOP.\n")
    runner = StageRunner(trainer, clock, report.trace, on_status=show)
    stop_requested = asyncio.Event()

    async def listen() -> None:
        await console.next_line()
        stop_requested.set()

    listener = asyncio.create_task(listen())
    report.load_started = True
    try:
        report.outcome = await run_programme(runner, stop_requested)
    finally:
        listener.cancel()
        await asyncio.gather(listener, return_exceptions=True)
        report.rows = runner.rows
        report.stages = [result.report() for result in runner.results]


def show_result(console: Console, report: Report) -> None:
    title, next_step = message(report.outcome)
    console.say(f"\nSchritt 4 – Ergebnis\n{title}\nNächster Schritt: {next_step}")
    if report.stop_confirmed is True:
        console.say("Laststeuerung beendet: vom Trainer bestätigt.")
    elif report.stop_confirmed is False:
        console.say("ACHTUNG: Das Beenden der Laststeuerung wurde NICHT bestätigt. "
                    "Aufhören zu treten und den KICKR vom Strom trennen.")
    if report.disconnect_confirmed is False:
        console.say("ACHTUNG: Die Trennung wurde NICHT bestätigt. KICKR vom Strom trennen, "
                    "bevor eine andere App verbunden wird.")
    elif report.disconnect_confirmed:
        console.say("Trainer getrennt.")
    for stage in report.stages:
        within = stage["within_tolerance"]
        verdict = ("keine Messwerte" if within is None
                   else "im Toleranzband" if within else "außerhalb Toleranz")
        console.say(f"  Stufe {stage['stage']}: Soll {stage['target_w']} W, Mittel "
                    f"{stage['mean_w']} W (±{stage['tolerance_w']:g} W) – {verdict}")
    if report.stages:
        console.say("Die Auswertung ist ein Hinweis, keine automatische Hardwareabnahme.")


async def run_session(
    console: Console, report: Report, *, clock: Clock,
    make_transport: Callable[[], Any] | None, preferred_name: str,
) -> None:
    active_trace.set(report.trace)
    report.trace.record("program_started", version=program_version(), mode=report.mode)
    console.say(INTRO)
    trainer: StageTrainer | None = None
    try:
        console.say("Schritt 1 – Trainer auswählen und verbinden")
        if make_transport is None:
            trainer = SimulatedStageTrainer(clock)
            console.say(f"Simulationsmodus: {trainer.name}. Es wird keine Bluetooth-Verbindung "
                        "aufgebaut.")
        else:
            trainer = await choose_and_connect(console, report, make_transport, preferred_name)
            if trainer is None:
                return
        report.outcome = "not_started"
        report.trainer_name = trainer.name
        report.power_range = trainer.power_range
        report.reported_features = getattr(trainer, "reported_features", None)
        power_range = trainer.power_range or {}
        console.say(f"Verbunden. Leistungsbereich laut Trainer: {power_range.get('minimum_w')}"
                    f"–{power_range.get('maximum_w')} W in {power_range.get('increment_w')}-W-"
                    "Schritten.")
        problem = check.power_range_problem(trainer.power_range)
        report.trace.record("power_range_checked", problem=problem)
        if problem is not None:
            report.outcome = "power_range_unsuitable"
            return
        console.say("Leistungsbereich geeignet.")
        if not await wait_for_start(console, trainer, clock, report):
            return
        await drive(console, trainer, clock, report)
    except asyncio.CancelledError:
        current = asyncio.current_task()
        if current is not None:
            current.uncancel()
        report.outcome = "cancelled_by_user"
        report.trace.record("cancelled_by_user")
    finally:
        if trainer is not None:
            console.say("Beende Laststeuerung und trenne den Trainer …")
            report.stop_confirmed, report.disconnect_confirmed = await finish(
                trainer, report.trace)
        report.trace.record("program_finished", outcome=report.outcome)
        show_result(console, report)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Eigenständiger Wahoo-KICKR-Leistungstest: 100, 150, 200 und 150 W, "
                    "je 15 s ab FTMS-Bestätigung")
    parser.add_argument("--name", default=PREFERRED_TRAINER,
                        help="bevorzugter Trainername in der Geräteliste")
    parser.add_argument("--output-dir", type=Path, help="Ordner für Protokoll, CSV und ZIP")
    parser.add_argument("--simulation", action="store_true",
                        help="ohne Bluetooth mit simuliertem Trainer durchspielen")
    args = parser.parse_args(argv)
    report = Report(mode="simulation" if args.simulation else "bluetooth")
    console = TerminalConsole()
    make_transport = None
    if not args.simulation:
        def make_transport() -> Any:
            from routeride.adapters.bleak_transport import BleakStagePowerTransport

            return BleakStagePowerTransport(max_power_w=check.MAX_POWER_W)
    try:
        asyncio.run(run_session(console, report, clock=MonotonicClock(),
                                make_transport=make_transport, preferred_name=args.name))
    except KeyboardInterrupt:
        report.outcome = "cancelled_by_user"
    except Exception as error:
        report.trace.record("program_failed", **bluetooth_failure_details(error))
        report.outcome = "startup_failed"
    finally:
        directory = args.output_dir or default_output_directory()
        try:
            paths = write_report(report, directory)
        except OSError as error:
            print(f"Diagnoseprotokoll konnte nicht gespeichert werden ({type(error).__name__}).")
        else:
            print("\nDiagnoseprotokoll gespeichert:")
            for path in paths:
                print(f"  {path}")
            print(f"Zum Weitergeben: {paths[2].name}")
    return 0 if report.outcome == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
