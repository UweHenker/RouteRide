"""#256: the guided ERG test script against the simulated WLAN trainer."""

import asyncio
import json
import socket
import sys
from pathlib import Path

import pytest
from dircon_simulator import SimulatedTrainer

from routeride.adapters.dircon_transport import DirconTransport
from routeride.adapters.ftms_transport import BIKE_DATA

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts/kickr_lab"))

import erg_test  # noqa: E402

STAGE_S = 0.15


async def yes() -> bool:
    return True


async def no() -> bool:
    return False


async def ride(simulator):
    while True:
        if BIKE_DATA in simulator._subscribed:
            simulator.ride(simulator.target_power_w)
        await asyncio.sleep(0.01)


def run(ask, *, log=None, drop_after_s=None):
    async def scenario():
        async with SimulatedTrainer() as simulator:
            transport = DirconTransport("127.0.0.1", port=simulator.port, check_address=str)
            legs = asyncio.create_task(ride(simulator))

            async def cut():
                while not simulator.target_power_w:
                    await asyncio.sleep(0.01)
                await asyncio.sleep(drop_after_s)
                simulator.drop()

            cutter = asyncio.create_task(cut()) if drop_after_s is not None else None
            try:
                return await erg_test.guided(
                    transport, log, ask=ask, stage_s=STAGE_S, settle_s=0.05), simulator
            finally:
                legs.cancel()
                if cutter:
                    cutter.cancel()

    return asyncio.run(scenario())


def test_the_four_stages_are_ridden_confirmed_logged_and_stopped(tmp_path):
    assert erg_test.STAGES_W == (100, 150, 200, 150) and erg_test.STAGE_S == 15
    log = tmp_path / "erg.jsonl"
    results, simulator = run(yes, log=log)
    assert [(r.target_w, r.average_w) for r in results] == [
        (100, 100), (150, 150), (200, 200), (150, 150)]
    assert simulator.commands[-1] == b"\x08\x01"
    entries = [json.loads(line) for line in log.read_text("utf-8").splitlines()]
    assert {"connected", "target_confirmed", "sample", "stop_confirmed", "trace"} == {
        e["event"] for e in entries}
    assert all("time" in e for e in entries[:-1])
    assert "127.0.0.1" not in log.read_text("utf-8")


def test_without_consent_nothing_is_sent():
    results, simulator = run(no)
    assert results == [] and simulator.commands == []


def test_a_lost_link_ends_the_test_and_says_so(tmp_path, capsys):
    log = tmp_path / "erg.jsonl"
    with pytest.raises(SystemExit, match="abgebrochen"):
        run(yes, log=log, drop_after_s=0.05)
    assert "Stop nicht bestätigt" in capsys.readouterr().out
    events = [json.loads(line)["event"] for line in log.read_text("utf-8").splitlines()]
    assert "stop_failed" in events and "error" in events


@pytest.mark.parametrize("arguments", [["bluetooth", "--ip", "192.168.1.2"],
                                       ["wlan", "--ip", "8.8.8.8"], ["usb"]])
def test_wrong_arguments_connect_nothing(arguments):
    with pytest.raises(SystemExit):
        erg_test.main(arguments)


@pytest.fixture
def menu(monkeypatch, tmp_path):
    """Start without arguments, like from the start menu, up to the search for the trainer."""
    monkeypatch.setenv("ROUTERIDE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(erg_test, "routeride_is_running", lambda: False)
    started = []

    async def guided(transport, log_file):
        started.append((type(transport).__name__, getattr(transport, "_address", None), log_file))

    monkeypatch.setattr(erg_test, "guided", guided)

    def start(*answers, arguments=()):
        replies = iter(answers)
        monkeypatch.setattr("builtins.input", lambda _question: next(replies))
        erg_test.main(list(arguments))
        return started[-1]

    start.started = started
    return start


@pytest.mark.parametrize(("answers", "transport", "address"), [
    (("1", ""), "DirconTransport", None),
    (("1", " 192.168.1.20 "), "DirconTransport", "192.168.1.20"),
    (("2",), "BleakGearTransport", None),
])
def test_the_start_menu_asks_for_the_connection_and_logs_to_the_data_folder(
    menu, tmp_path, answers, transport, address
):
    kind, chosen, log_file = menu(*answers)
    assert (kind, chosen) == (transport, address)
    assert log_file.parent == tmp_path / "logs" and log_file.name.startswith("erg-test-")
    assert log_file.is_file()


@pytest.mark.parametrize("answers", [("",), ("3",), ("1", "8.8.8.8"), ("1", "kickr")])
def test_unclear_answers_connect_nothing(menu, answers):
    with pytest.raises(SystemExit):
        menu(*answers)
    assert menu.started == []


def test_a_running_routeride_and_an_unwritable_log_prevent_the_test(menu, monkeypatch, tmp_path):
    (tmp_path / "file").write_text("")
    with pytest.raises(SystemExit, match="Protokoll"):
        menu(arguments=["wlan", "--log", str(tmp_path / "file" / "erg.jsonl")])
    monkeypatch.setattr(erg_test, "routeride_is_running", lambda: True)
    with pytest.raises(SystemExit, match="läuft noch"):
        menu("1", "")
    assert menu.started == []


def test_a_running_routeride_is_recognised_by_its_port():
    with socket.create_server(("127.0.0.1", 0)) as server:
        address = server.getsockname()
        assert erg_test.routeride_is_running(address)
    assert not erg_test.routeride_is_running(address)
