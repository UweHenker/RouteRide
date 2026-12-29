"""Geführter ERG-Test des KICKR über Bluetooth oder WLAN (#256).

Fährt 100 W, 150 W, 200 W und 150 W je 15 s und vergleicht Soll- und Istleistung. Anders als
kickr_lab.py nutzt der Test genau die Trainersteuerung von RouteRide; sein Ergebnis gilt also auch
für die App. ACHTUNG: Er steuert reale Hardware. Vor dem ersten Befehl fragt er nach.

Die MSI legt ihn als „RouteRide ERG-Test“ ins Startmenü. Ohne Angaben fragt er nach der Verbindung
und schreibt das Protokoll in den Logordner von RouteRide.

Aufrufe im Quellcode (aus dem Verzeichnis backend, Umgebung von RouteRide aktiv; RouteRide, Zwift
und die Wahoo-App vorher beenden):
    python ../scripts/kickr_lab/erg_test.py wlan                    Trainer im WLAN suchen
    python ../scripts/kickr_lab/erg_test.py wlan --ip 192.168.1.20  Trainer unter dieser Adresse
    python ../scripts/kickr_lab/erg_test.py bluetooth               Vergleich über Bluetooth
    ... --log erg-test.jsonl                                        Protokoll in diese Datei

Das Protokoll enthält Zeitpunkte, Soll- und Istwerte, Verbindungsereignisse und Fehler, aber keine
Geräteadresse. Am Ende, bei Fehlern und bei Strg+C wird FTMS-Stop gesendet und die Verbindung
getrennt. Bricht das WLAN ab, kann kein Stop mehr ankommen: dann nicht weitertreten.
"""

import argparse
import asyncio
import json
import socket
import sys
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from routeride.adapters.bleak_transport import BleakGearTransport
from routeride.adapters.dircon_transport import DirconTransport
from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.adapters.ftms_transport import Advertisement, GattTransport
from routeride.diagnostic_trace import DiagnosticTrace, active_trace
from routeride.domain.trainer import TrainerError
from routeride.persistence.route_library import default_library_path

STAGES_W = (100, 150, 200, 150)
STAGE_S = 15.0
# The trainer needs a moment to settle; the average counts only the rest of a stage.
SETTLE_S = 5.0
CONNECT_TIMEOUT_S = 44.0
# Where RouteRide itself runs (scripts/start.py). Two programs must never control one trainer.
ROUTERIDE_ADDRESS = ("127.0.0.1", 8000)


@dataclass
class StageResult:
    target_w: int
    power_w: list[int] = field(default_factory=list)

    @property
    def average_w(self) -> float | None:
        return mean(self.power_w) if self.power_w else None


def show(value: float | int | None, unit: str) -> str:
    return f"{'fehlt' if value is None else format(value, '.0f'):>5} {unit}"


async def run_test(
    trainer: FTMSTrainer,
    *,
    stages_w: tuple[int, ...] = STAGES_W,
    stage_s: float = STAGE_S,
    settle_s: float = SETTLE_S,
    output: Callable[[str], None] = print,
    log: Callable[[dict[str, object]], None] = lambda _entry: None,
) -> list[StageResult]:
    """Connected trainer in, one result per stage out; always ends with FTMS stop."""
    results: list[StageResult] = []
    loop = asyncio.get_running_loop()
    counted_from = 0.0

    async def read() -> None:
        async for sample in trainer.telemetry():
            if not results:
                continue
            values, stage = sample.values, results[-1]
            if values.power_w is not None and loop.time() >= counted_from:
                stage.power_w.append(values.power_w)
            speed_kmh = None if values.speed_mps is None else values.speed_mps * 3.6
            output(f"  Soll {stage.target_w:>3} W | Ist {show(values.power_w, 'W')} | "
                   f"{show(values.cadence_rpm, 'U/min')} | {show(speed_kmh, 'km/h')}")
            log({"event": "sample", "target_power_w": stage.target_w, "power_w": values.power_w,
                 "cadence_rpm": values.cadence_rpm, "speed_kmh": speed_kmh})

    reader = asyncio.create_task(read())
    try:
        for target_w in stages_w:
            await trainer.set_target_power(target_w)
            results.append(StageResult(target_w))
            counted_from = loop.time() + settle_s
            output(f"-> {target_w} W bestätigt, {stage_s:.0f} s")
            log({"event": "target_confirmed", "target_power_w": target_w})
            # A lost link ends the reader at once; then the test must not run on blindly.
            done, _ = await asyncio.wait({reader}, timeout=stage_s)
            if done:
                await reader
                raise TrainerError("Telemetrie beendet")
    finally:
        reader.cancel()
        await asyncio.wait({reader})
        try:
            await trainer.stop()
            output("Stop bestätigt.")
            log({"event": "stop_confirmed"})
        except (TrainerError, OSError) as error:
            output("WARNUNG: Stop nicht bestätigt. Nicht weitertreten.")
            log({"event": "stop_failed", "error": type(error).__name__})
    return results


async def choose(transport: GattTransport) -> Advertisement:
    found = await transport.discover()
    if not found:
        raise SystemExit("Kein Trainer gefunden. Eingeschaltet, im selben WLAN und frei?")
    for number, device in enumerate(found, 1):
        print(f"  {number}: {device.name}")
    if len(found) == 1:
        return found[0]
    answer = await asyncio.to_thread(input, "Nummer des Trainers: ")
    if not answer.isdigit() or not 1 <= int(answer) <= len(found):
        raise SystemExit("Keine gültige Auswahl. Es wurde nichts gesendet.")
    return found[int(answer) - 1]


async def confirm() -> bool:
    print("Abbrechen mit Strg+C. Das Fenster nicht schließen: Dann kommt kein Stop an.")
    question = "Aufsitzen und locker treten. Test mit bis zu 200 W starten? [ja/nein] "
    return (await asyncio.to_thread(input, question)).strip().casefold() == "ja"


async def guided(
    transport: GattTransport,
    log_file: Path | None,
    *,
    ask: Callable[[], Awaitable[bool]] = confirm,
    stage_s: float = STAGE_S,
    settle_s: float = SETTLE_S,
) -> list[StageResult]:
    entries: list[dict[str, object]] = []

    def log(entry: dict[str, object]) -> None:
        entries.append({"time": datetime.now(UTC).isoformat(timespec="milliseconds"), **entry})

    trace = DiagnosticTrace()
    active_trace.set(trace)
    trainer = FTMSTrainer(transport, power_mode=True, defer_control=True,
                          connection_timeout_s=CONNECT_TIMEOUT_S)
    try:
        device = await choose(transport)
        await trainer.connect(device.device_id)
        log({"event": "connected", "power_range": trainer.power_range})
        print(f"Verbunden. Leistungsbereich: {trainer.power_range}")
        if not await ask():
            print("Abgebrochen. Es wurde kein Steuerbefehl gesendet.")
            return []
        results = await run_test(trainer, stage_s=stage_s, settle_s=settle_s, log=log)
    except (TrainerError, OSError, TimeoutError) as error:
        log({"event": "error", "error": type(error).__name__, "reason": str(error)})
        raise SystemExit(f"Test abgebrochen: {error or type(error).__name__}") from None
    finally:
        with suppress(TrainerError, OSError, TimeoutError):
            await trainer.disconnect()
        if log_file is not None:
            lines = [*entries, {"event": "trace", **trace.snapshot()}]
            log_file.write_text(
                "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), "utf-8")
            print(f"Protokoll: {log_file}")
    print("Ergebnis (ohne die ersten Sekunden jeder Stufe):")
    for result in results:
        average = result.average_w
        difference = "" if average is None else f", Abweichung {average - result.target_w:+.0f} W"
        print(f"  Soll {result.target_w} W: Ø {show(average, 'W')}{difference}")
    return results


def routeride_is_running(address: tuple[str, int] = ROUTERIDE_ADDRESS) -> bool:
    try:
        with socket.create_connection(address, timeout=1):
            return True
    except OSError:
        return False


def default_log() -> Path:
    name = f"erg-test-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    return default_library_path().parent / "logs" / name


def ask_connection() -> tuple[str, str | None]:
    """Questions for a start without arguments, e.g. from the start menu."""
    print("RouteRide ERG-Test: 100, 150, 200 und 150 W, je 15 Sekunden. Er steuert reale Last.")
    choice = input("Verbindung: [1] WLAN, [2] Bluetooth: ").strip()
    if choice == "2":
        return "bluetooth", None
    if choice != "1":
        raise SystemExit("Bitte 1 oder 2 wählen und erneut starten. Es wurde nichts gesendet.")
    return "wlan", input("IP-Adresse des Trainers (leer: im Heimnetz suchen): ").strip() or None


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        description="Geführter ERG-Test 100-150-200-150 W. Steuert reale Hardware.")
    parser.add_argument("verbindung", nargs="?", choices=["wlan", "bluetooth"],
                        help="ohne Angabe fragt das Programm")
    parser.add_argument("--ip", help="IP-Adresse des Trainers, falls die Suche ihn nicht findet")
    parser.add_argument("--log", type=Path, help="Protokolldatei; Vorgabe: Logordner von RouteRide")
    args = parser.parse_args(argv)
    if args.ip and args.verbindung != "wlan":
        parser.error("--ip gilt nur für wlan.")
    if routeride_is_running():
        raise SystemExit("RouteRide läuft noch. Bitte dort „Beenden“ wählen, dann neu starten.")
    connection, address = ((args.verbindung, args.ip) if args.verbindung else ask_connection())
    try:
        transport = DirconTransport(address) if connection == "wlan" else BleakGearTransport()
    except ValueError:
        raise SystemExit("Die IP-Adresse muss eine IPv4-Adresse im Heimnetz sein, "
                         "z. B. 192.168.1.20.") from None
    log_file = args.log or default_log()
    try:
        # Before anything is sent: a test without its log would have to be ridden again.
        log_file.parent.mkdir(parents=True, exist_ok=True)
        log_file.touch()
    except OSError as error:
        raise SystemExit(f"Protokoll kann nicht geschrieben werden: {error}") from None
    asyncio.run(guided(transport, log_file))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        print("Abgebrochen.")
    except EOFError:
        raise SystemExit("Keine Eingabe möglich. Es wurde nichts gesendet.") from None
