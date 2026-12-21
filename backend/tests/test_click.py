"""Zwift Click as gear input (ADR 0022); fake transport from the capture of 18 Dec 2026."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from test_sessions_api import prepare

from routeride.adapters.bleak_click import ClickPart
from routeride.application.click import ClickService, ClickUnavailable
from routeride.application.trainers import TrainerDiscovery
from routeride.diagnostic_trace import DiagnosticTrace
from routeride.domain.click_protocol import (
    BIT_SHIFT_DOWN,
    BIT_SHIFT_UP,
    ClickProtocolError,
    ShiftDetector,
    decode_battery,
    decode_keypad,
)
from routeride.main import create_app

IDLE = bytes.fromhex("23 08 ff ff ff ff 0f")
PLUS = bytes.fromhex("23 08 ff df ff ff 0f")
MINUS = bytes.fromhex("23 08 ff fd ff ff 0f")
BATTERY = bytes.fromhex("19 10 64")


class FakeClick:
    """Two parts like the user's Click: 0a reports "+", 0b reports both keys."""

    def __init__(self, kinds=("0a", "0b"), *, answer=True, fail_connect=False):
        self.parts = tuple(ClickPart(f"part{i + 1}", kind) for i, kind in enumerate(kinds))
        self.answer = answer
        self.fail_connect = fail_connect
        self.callbacks = {}
        self.writes = []
        self.disconnects = 0

    async def discover(self):
        return self.parts

    async def connect(self, key, on_frame, on_response, on_lost):
        if self.fail_connect:
            raise OSError("unreachable")
        if "d" in key and (getattr(self, "direct_fails", False)
                           or not getattr(self, "comes_back", True)):
            self.direct_attempts = getattr(self, "direct_attempts", 0) + 1
            raise OSError("unreachable")
        self.callbacks[key] = (on_frame, on_lost)
        self.latest = {**getattr(self, "latest", {}), self.kind_of(key): key}
        self.writes.append((key, b"RideOn"))
        if self.answer:
            on_response(b"RideOn")

    async def disconnect(self):
        self.disconnects += 1

    async def disconnect_part(self, key):
        self.part_disconnects = getattr(self, "part_disconnects", []) + [key]

    def kind_of(self, key):
        return next((p.kind for p in self.parts if p.key == key), key[:2])

    def kind(self, kind):
        latest = getattr(self, "latest", {})
        return latest.get(kind) or next(p.key for p in self.parts if p.kind == kind)

    async def reset_part(self, key):
        self.resets = getattr(self, "resets", []) + [key]
        if getattr(self, "reset_error", None):
            raise self.reset_error

    def again(self, key, kind):
        self.agains = getattr(self, "agains", 0) + 1
        if not getattr(self, "direct", True):
            return None
        return ClickPart(f"{kind}d{self.agains}", kind)

    async def find(self, kind, limit_s):
        self.finds = getattr(self, "finds", 0) + 1
        if not getattr(self, "comes_back", True):
            return None
        return ClickPart(f"{kind}r{self.finds}", kind)

    def send(self, kind, frame):
        self.callbacks[self.kind(kind)][0](frame)

    def lose(self, kind):
        self.callbacks[self.kind(kind)][1]()


def service_with(fake, shifts, *, trace=None, handler_error=None):
    click = ClickService(bluetooth_enabled=True, transport_factory=lambda: fake,
                         trace=trace, ride_on_timeout_s=0.05)

    async def handler(direction):
        if handler_error is not None:
            raise handler_error
        shifts.append(direction)

    click.shift_handler = handler
    return click


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


def press(fake, *frames):
    for kind, frame in frames:
        fake.send(kind, frame)


def test_protocol_decodes_capture():
    assert decode_keypad(IDLE) == frozenset()
    assert decode_keypad(PLUS) == {BIT_SHIFT_UP}
    assert decode_keypad(MINUS) == {BIT_SHIFT_DOWN}
    assert decode_keypad(BATTERY) is None
    assert decode_battery(BATTERY) == 100
    with pytest.raises(ClickProtocolError):
        decode_keypad(bytes.fromhex("23 08 ff ff"))
    with pytest.raises(ClickProtocolError):
        decode_battery(bytes.fromhex("19 10 65"))


def test_detector_merges_both_parts_and_ignores_baseline():
    detector = ShiftDetector()
    assert detector.update("a", frozenset({BIT_SHIFT_UP})) == ()  # baseline, even when pressed
    assert detector.update("b", frozenset()) == ()
    assert detector.update("a", frozenset()) == ()
    assert detector.update("a", frozenset({BIT_SHIFT_UP})) == (1,)
    assert detector.update("b", frozenset({BIT_SHIFT_UP})) == ()  # relayed by part 0b
    assert detector.update("b", frozenset({BIT_SHIFT_UP})) == ()  # held: no repeat
    assert detector.update("a", frozenset()) == ()
    assert detector.update("b", frozenset({BIT_SHIFT_DOWN})) == (-1,)


def test_one_press_is_one_shift_although_both_parts_report_it():
    async def scenario():
        fake, shifts = FakeClick(), []
        click = service_with(fake, shifts)
        snapshot = await click.connect()
        assert (snapshot.status, snapshot.parts) == ("connected", 2)
        press(fake, ("0a", IDLE), ("0b", IDLE))
        for _ in range(3):
            press(fake, ("0a", PLUS), ("0b", PLUS), ("0b", PLUS), ("0a", IDLE), ("0b", IDLE))
        for _ in range(3):
            press(fake, ("0b", MINUS), ("0b", MINUS), ("0b", IDLE))
        await settle()
        assert shifts == [1, 1, 1, -1, -1, -1]
        assert click.snapshot().shifts == 6
        assert fake.writes == [("part1", b"RideOn"), ("part2", b"RideOn")]
        await click.close()

    asyncio.run(scenario())


def test_key_held_while_connecting_does_not_shift():
    async def scenario():
        fake, shifts = FakeClick(), []
        click = service_with(fake, shifts)
        await click.connect()
        press(fake, ("0b", PLUS), ("0b", PLUS), ("0b", IDLE))
        await settle()
        assert shifts == []
        await click.close()

    asyncio.run(scenario())


def test_battery_is_reported():
    async def scenario():
        fake, shifts = FakeClick(), []
        click = service_with(fake, shifts)
        await click.connect()
        press(fake, ("0b", BATTERY))
        assert click.snapshot().battery_pct == 100
        await click.close()

    asyncio.run(scenario())


def test_rejected_shift_is_traced_not_silent():
    async def scenario():
        trace = DiagnosticTrace()
        fake = FakeClick()
        click = service_with(fake, [], trace=trace, handler_error=LookupError("no session"))
        await click.connect()
        press(fake, ("0b", IDLE), ("0b", PLUS))
        await settle()
        events = [e for e in trace.snapshot()["events"] if e["event"] == "click_shift_ignored"]
        assert events == [{**events[0], "direction": 1, "reason": "no_session"}]
        assert click.snapshot().shifts == 0
        await click.close()

    asyncio.run(scenario())


def test_no_ride_on_answer_is_incompatible_and_disconnects():
    async def scenario():
        fake = FakeClick(answer=False)
        click = service_with(fake, [])
        with pytest.raises(ClickUnavailable) as error:
            await click.connect()
        assert error.value.reason == "incompatible"
        assert click.status == "incompatible"
        assert fake.disconnects == 1

    asyncio.run(scenario())


def test_not_found_and_connect_failure():
    async def scenario():
        click = service_with(FakeClick(kinds=()), [])
        with pytest.raises(ClickUnavailable) as error:
            await click.connect()
        assert (error.value.reason, click.status) == ("not_found", "disconnected")
        click = service_with(FakeClick(fail_connect=True), [])
        with pytest.raises(ClickUnavailable) as error:
            await click.connect()
        assert (error.value.reason, click.status) == ("connect_failed", "disconnected")

    asyncio.run(scenario())


def test_losing_both_parts_reports_lost_without_reconnect():
    async def scenario():
        fake, shifts = FakeClick(), []
        click = service_with(fake, shifts)
        await click.connect()
        fake.lose("0a")
        assert (click.status, click.snapshot().parts) == ("connected", 1)
        fake.lose("0b")
        assert (click.status, click.snapshot().parts) == ("lost", 0)
        press(fake, ("0b", IDLE), ("0b", PLUS))  # late frames after loss are ignored
        await settle()
        assert shifts == []
        assert len(fake.writes) == 2  # no automatic reconnect
        await click.close()

    asyncio.run(scenario())


def test_disconnect_ignores_late_frames():
    async def scenario():
        fake, shifts = FakeClick(), []
        click = service_with(fake, shifts)
        await click.connect()
        old = fake.callbacks[fake.kind("0b")][0]
        assert (await click.disconnect()).status == "disconnected"
        old(IDLE)
        old(PLUS)
        await settle()
        assert shifts == []

    asyncio.run(scenario())


def test_bluetooth_disabled_is_not_integrated():
    async def scenario():
        click = ClickService(bluetooth_enabled=False, transport_factory=FakeClick)
        assert click.status == "not_integrated"
        with pytest.raises(ClickUnavailable):
            await click.connect()

    asyncio.run(scenario())


def test_api_click_shifts_the_training_gear():
    fake = FakeClick()
    click = ClickService(bluetooth_enabled=True, transport_factory=lambda: fake,
                         ride_on_timeout_s=0.05)
    discovery = TrainerDiscovery(bluetooth_enabled=False)
    with TestClient(create_app(trainer_discovery=discovery, click_service=click)) as client:
        assert client.get("/api/v1/click").json()["status"] == "disconnected"
        session = prepare(client).json()
        assert session["gear"]["click_status"] == "disconnected"
        start_gear = session["gear"]["number"]
        connected = client.post("/api/v1/click/connect")
        assert connected.status_code == 200
        assert connected.json() == {"status": "connected", "parts": 2, "battery_pct": None,
                                    "shifts": 0, "minus_refresh": False}
        switched = client.put("/api/v1/click/minus-refresh", json={"enabled": True})
        assert switched.status_code == 200 and switched.json()["minus_refresh"] is True
        assert client.put("/api/v1/click/minus-refresh",
                          json={"enabled": "yes"}).status_code == 422
        assert client.put("/api/v1/click/minus-refresh",
                          json={"enabled": False}).json()["minus_refresh"] is False

        def ride():
            press(fake, ("0a", IDLE), ("0b", IDLE), ("0a", PLUS), ("0b", PLUS),
                  ("0a", IDLE), ("0b", IDLE))

        client.portal.call(ride)
        for _ in range(50):
            current = client.get(f"/api/v1/sessions/{session['id']}").json()["gear"]
            if current["number"] != start_gear:
                break
        assert current["number"] == start_gear + 1
        assert current["input_source"] == "click"
        assert current["click_status"] == "connected"
        again = client.post("/api/v1/click/connect")
        assert again.status_code == 409
        assert again.json()["detail"]["code"] == "click_already_connected"
        assert client.post("/api/v1/click/disconnect").json()["status"] == "disconnected"


def test_api_without_bluetooth_reports_message():
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/click").json()["status"] == "not_integrated"
        response = client.post("/api/v1/click/connect")
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "click_bluetooth_disabled"


def test_every_frame_is_written_to_the_log_file(tmp_path):
    """ADR 0032: second ride, only part 0b connected and no shift arrived. The log file now
    shows every frame (type, length, pressed keys, resulting shift), never the payload."""
    import json

    from routeride.diagnostic_trace import DiagnosticTrace, LogFile

    log = LogFile(tmp_path)

    async def scenario():
        fake, shifts = FakeClick(kinds=("0b",)), []
        click = service_with(fake, shifts, trace=DiagnosticTrace(log))
        await click.connect()
        press(fake, ("0b", IDLE), ("0b", PLUS), ("0b", IDLE), ("0b", MINUS), ("0b", BATTERY),
              ("0b", bytes.fromhex("37 08 00")))
        await settle()
        await click.close()
        return shifts

    assert asyncio.run(scenario()) == [1, -1]
    frames = [json.loads(line) for line in log.path.read_text(encoding="utf-8").splitlines()]
    frames = [f for f in frames if f["event"].startswith("click_frame")]
    assert [(f["msg_type"], f.get("keys"), f.get("shifts")) for f in frames] == [
        ("23", "-", None), ("23", "12", "1"), ("23", "-", None), ("23", "8", "-1"),
        ("37", None, None)]
    assert all("08 ff" not in json.dumps(f) for f in frames)


class WakingClick(FakeClick):
    """Hardware test of 18 Dec 2026: at connect only part 0b is awake; 0a wakes later."""

    def __init__(self, scans):
        super().__init__(kinds=("0a", "0b"))
        self.scans = [tuple(p for p in self.parts if p.kind in kinds) for kinds in scans]
        self.discovers = 0

    async def discover(self):
        self.discovers += 1
        return self.scans[min(self.discovers, len(self.scans)) - 1]

    async def find(self, kind, limit_s):
        # #178: the background search looks for the one missing part and stops at its advert.
        self.discovers += 1
        found = self.scans[min(self.discovers, len(self.scans)) - 1]
        return next((p for p in found if p.kind == kind), None)


def seeking_service(fake, shifts, trace=None, attempts=20):
    click = ClickService(bluetooth_enabled=True, transport_factory=lambda: fake, trace=trace,
                         ride_on_timeout_s=0.05, seek_interval_s=0.01, seek_attempts=attempts,
                         seek_pause_max_s=0.02)

    async def handler(direction):
        shifts.append(direction)

    click.shift_handler = handler
    return click


async def wait_for(condition, limit_s=2.0):
    async with asyncio.timeout(limit_s):
        while not condition():
            await asyncio.sleep(0.01)


def test_missing_part_is_found_in_background_and_shifts():
    async def scenario():
        fake, shifts, trace = WakingClick([("0b",), (), ("0a",)]), [], DiagnosticTrace()
        click = seeking_service(fake, shifts, trace)
        assert (await click.connect()).parts == 1
        await wait_for(lambda: click.snapshot().parts == 2)
        assert fake.discovers == 3
        assert [w[0] for w in fake.writes] == [fake.kind("0b"), fake.kind("0a")]
        press(fake, ("0a", IDLE), ("0b", IDLE), ("0a", PLUS), ("0b", PLUS))
        await settle()
        assert shifts == [1]
        events = [e["event"] for e in trace.snapshot()["events"]]
        assert "click_seek_started" in events and "click_part_added" in events
        await asyncio.sleep(0.05)
        assert fake.discovers == 3  # both parts there: no more scans
        await click.close()

    asyncio.run(scenario())


def test_both_parts_at_connect_need_no_search():
    async def scenario():
        fake = WakingClick([("0a", "0b")])
        click = seeking_service(fake, [])
        assert (await click.connect()).parts == 2
        await asyncio.sleep(0.05)
        assert fake.discovers == 1
        await click.close()

    asyncio.run(scenario())


def test_disconnect_stops_the_search():
    async def scenario():
        fake = WakingClick([("0b",), ()])
        click = seeking_service(fake, [])
        await click.connect()
        await wait_for(lambda: fake.discovers >= 2)
        await click.disconnect()
        seen = fake.discovers
        await asyncio.sleep(0.05)
        assert fake.discovers == seen
        assert click.snapshot().parts == 0

    asyncio.run(scenario())


def test_search_gives_up_after_its_attempts():
    async def scenario():
        fake, trace = WakingClick([("0b",), ()]), DiagnosticTrace()
        click = seeking_service(fake, [], trace, attempts=3)
        await click.connect()
        await wait_for(lambda: any(e["event"] == "click_seek_gave_up"
                                   for e in trace.snapshot()["events"]))
        assert fake.discovers == 4
        assert (click.status, click.snapshot().parts) == ("connected", 1)
        await click.close()

    asyncio.run(scenario())


def test_losing_one_part_searches_for_it_again():
    async def scenario():
        fake = WakingClick([("0a", "0b"), (), ("0a",)])
        click = seeking_service(fake, [])
        await click.connect()
        fake.lose("0a")
        assert (click.status, click.snapshot().parts) == ("connected", 1)
        await wait_for(lambda: click.snapshot().parts == 2)
        assert fake.discovers == 3
        await click.close()

    asyncio.run(scenario())


def test_transport_keeps_connected_part_and_gives_new_keys_on_later_scans():
    from types import SimpleNamespace

    from routeride.adapters.bleak_click import BleakClickTransport
    from routeride.domain.click_protocol import ZWIFT_COMPANY_ID, ZWIFT_SERVICE

    def advert(kind):
        return SimpleNamespace(manufacturer_data={ZWIFT_COMPANY_ID: bytes.fromhex(kind)},
                               service_uuids=[ZWIFT_SERVICE])

    class Scanner:
        rounds = [{"b": ("dev-b", advert("0b"))}, {"a": ("dev-a", advert("0a"))}]

        @classmethod
        async def discover(cls, timeout, return_adv):
            return cls.rounds.pop(0)

    class Client:
        def __init__(self, device, disconnected_callback):
            self.device = device

        async def connect(self): ...
        async def start_notify(self, *_): ...
        async def write_gatt_char(self, *_a, **_k): ...
        async def disconnect(self): ...

    async def scenario():
        transport = BleakClickTransport(scanner=Scanner, client_factory=Client)
        (first,) = await transport.discover()
        await transport.connect(first.key, print, print, print)
        (second,) = await transport.discover()
        assert (first.kind, second.kind) == ("0b", "0a")
        assert first.key != second.key
        await transport.connect(second.key, print, print, print)
        assert {c.device for c in transport._clients.values()} == {"dev-a", "dev-b"}

    asyncio.run(scenario())


def test_silent_part_is_dropped_and_searched_again():
    # Fourth ride: 0b (the only part reporting "-") went silent after the start while 0a kept
    # reporting "+"; Windows never reported a lost connection.
    async def scenario():
        fake, shifts, trace = WakingClick([("0a", "0b"), (), ("0b",)]), [], DiagnosticTrace()
        click = seeking_service(fake, shifts, trace)
        await click.connect()
        press(fake, ("0a", IDLE), ("0b", IDLE), ("0a", PLUS), ("0b", PLUS), ("0a", IDLE),
              ("0b", IDLE))
        press(fake, ("0a", PLUS), ("0a", IDLE))  # 0b silent once: still trusted
        assert click.snapshot().parts == 2
        press(fake, ("0a", PLUS), ("0a", IDLE))  # silent twice: stalled
        await settle()
        assert click.snapshot().parts == 1
        assert fake.part_disconnects == [fake.kind("0b")]
        events = [e["event"] for e in trace.snapshot()["events"]]
        assert "click_part_stalled" in events
        await wait_for(lambda: click.snapshot().parts == 2)
        assert shifts == [1, 1, 1]
        await click.close()

    asyncio.run(scenario())


def test_part_reporting_with_the_other_is_never_dropped():
    async def scenario():
        fake, shifts = FakeClick(), []
        click = service_with(fake, shifts)
        await click.connect()
        press(fake, ("0a", IDLE), ("0b", IDLE))
        for _ in range(5):
            press(fake, ("0a", PLUS), ("0b", PLUS), ("0a", IDLE), ("0b", IDLE))
        press(fake, ("0b", MINUS), ("0b", IDLE), ("0b", MINUS), ("0b", IDLE),
              ("0b", MINUS), ("0b", IDLE))  # "-" only from 0b: 0a stays
        await settle()
        assert click.snapshot().parts == 2
        assert shifts == [1] * 5 + [-1] * 3
        await click.close()

    asyncio.run(scenario())


def refreshing_service(fake, shifts, trace=None, refresh_after_s=0.05):
    click = ClickService(bluetooth_enabled=True, transport_factory=lambda: fake, trace=trace,
                         ride_on_timeout_s=0.05, seek_interval_s=10,
                         refresh_after_s=refresh_after_s,
                         refind_s=0.05, rejoin_delay_s=0.001, direct_connect_s=0.2,
                         minus_refresh=True)

    async def handler(direction):
        shifts.append(direction)

    click.shift_handler = handler
    return click


def quiet_service(fake, trace=None):
    """Restart loop timed as in refreshing_service, but with the default switch (ADR 0047)."""
    return ClickService(bluetooth_enabled=True, transport_factory=lambda: fake, trace=trace,
                        ride_on_timeout_s=0.05, seek_interval_s=10, refresh_after_s=0.05,
                        refind_s=0.05, rejoin_delay_s=0.001, direct_connect_s=0.2)


def test_locking_part_is_not_restarted_by_default():
    # Ride 20 Dec 2026: KICKR and both parts were lost while 0B was connected again after its
    # restart. Without the switch RouteRide sends no reset and no reconnect at all.
    async def scenario():
        fake, trace = FakeClick(), DiagnosticTrace()
        click = quiet_service(fake, trace)
        assert click.snapshot().minus_refresh is False
        await click.connect()
        await asyncio.sleep(0.3)
        assert getattr(fake, "resets", []) == []
        assert getattr(fake, "finds", 0) == 0
        events = [e["event"] for e in trace.snapshot()["events"]]
        assert "click_part_refreshed" not in events
        assert click.snapshot().parts == 2
        await click.close()

    asyncio.run(scenario())


def test_switching_the_restart_on_while_connected_starts_it():
    async def scenario():
        fake, trace = FakeClick(), DiagnosticTrace()
        click = quiet_service(fake, trace)
        await click.connect()
        snapshot = await click.set_minus_refresh(True)
        assert snapshot.minus_refresh is True
        await wait_for(lambda: len(getattr(fake, "resets", [])) >= 1)
        events = trace.snapshot()["events"]
        changed = [e for e in events if e["event"] == "click_minus_refresh_changed"]
        assert [e["enabled"] for e in changed] == [True]
        await click.close()

    asyncio.run(scenario())


def test_switching_the_restart_off_stops_it_without_losing_the_part():
    async def scenario():
        fake, shifts = FakeClick(), []
        click = refreshing_service(fake, shifts)
        await click.connect()
        await wait_for(lambda: len(getattr(fake, "resets", [])) >= 1)
        await click.set_minus_refresh(False)
        await wait_for(lambda: any(k.startswith("0b") for k in click._parts))
        done = len(fake.resets)
        await asyncio.sleep(0.3)
        assert len(fake.resets) == done
        assert click.snapshot().parts == 2 and click.status == "connected"
        assert click.snapshot().minus_refresh is False
        await click.close()

    asyncio.run(scenario())


def test_locking_part_is_restarted_and_keeps_shifting_down():
    # Lab 18 Dec 2026: 0B ("-") locks its keys ~1 min after connecting; reset 0x18 and a new
    # connection give another minute. 0A is never restarted.
    async def scenario():
        fake, shifts, trace = FakeClick(), [], DiagnosticTrace()
        click = refreshing_service(fake, shifts, trace)
        await click.connect()
        first = fake.kind("0b")
        await wait_for(lambda: len(getattr(fake, "resets", [])) >= 2)
        assert fake.resets[0] == first and fake.kind("0a") not in fake.resets
        await wait_for(lambda: fake.kind("0b") in click._parts)
        assert click.snapshot().parts == 2
        press(fake, ("0b", IDLE), ("0b", MINUS))
        await settle()
        assert shifts == [-1]
        events = [e["event"] for e in trace.snapshot()["events"]]
        assert "click_part_refreshed" in events
        await click.close()
        done = len(fake.resets)
        await asyncio.sleep(0.15)
        assert len(fake.resets) == done  # close stops the restarts

    asyncio.run(scenario())


def test_restarting_part_still_counts_as_connected():
    async def scenario():
        fake = FakeClick()
        click = refreshing_service(fake, [])
        await click.connect()
        gate = asyncio.Event()

        async def slow_find(kind, limit_s):
            await gate.wait()
            return ClickPart(f"{kind}rX", kind)

        fake.find = slow_find
        fake.direct = False  # the scan path keeps the part away longest
        await wait_for(lambda: getattr(fake, "resets", []))
        assert click.snapshot().parts == 2  # no "only one part" hint during the restart
        gate.set()
        await wait_for(lambda: "0brX" in click._parts)
        await click.close()

    asyncio.run(scenario())


def test_restarted_part_waiting_for_its_answer_is_counted_once():
    # #169: between the new connection and its RideOn answer the part was counted twice (3 parts);
    # the UI then showed "Ungültiger Zwift-Click-Zustand".
    async def scenario():
        fake = FakeClick()
        click = ClickService(bluetooth_enabled=True, transport_factory=lambda: fake,
                             ride_on_timeout_s=0.3, seek_interval_s=10, refresh_after_s=0.05,
                             refind_s=0.05, rejoin_delay_s=0.001, minus_refresh=True)
        await click.connect()
        fake.answer = False  # the restarted part answers late
        seen = set()
        for _ in range(200):
            seen.add(click.snapshot().parts)
            if any(key.startswith(("0br", "0bd")) for key in click._parts):
                break
            await asyncio.sleep(0.005)
        for _ in range(20):  # inside the RideOn wait of the restarted part
            seen.add(click.snapshot().parts)
            await asyncio.sleep(0.005)
        assert seen == {2}
        await click.close()

    asyncio.run(scenario())


def test_part_that_does_not_come_back_falls_back_to_the_search():
    async def scenario():
        fake, trace = FakeClick(), DiagnosticTrace()
        fake.comes_back = False
        click = refreshing_service(fake, [], trace)
        await click.connect()
        await wait_for(lambda: any(e["event"] == "click_refresh_not_found"
                                   for e in trace.snapshot()["events"]))
        await wait_for(lambda: click.snapshot().parts == 1)
        assert click.status == "connected"
        assert "click_seek_started" in [e["event"] for e in trace.snapshot()["events"]]
        await click.close()

    asyncio.run(scenario())


def test_only_part_failing_to_restart_reports_lost():
    async def scenario():
        fake = FakeClick(kinds=("0b",))
        fake.reset_error = OSError("gone")
        click = refreshing_service(fake, [])
        await click.connect()
        await wait_for(lambda: click.status == "lost")
        assert click.snapshot().parts == 0
        await click.close()

    asyncio.run(scenario())


def test_transport_reset_writes_one_byte_and_find_returns_on_first_advert():
    from types import SimpleNamespace

    from routeride.adapters.bleak_click import BleakClickTransport
    from routeride.domain.click_protocol import RESET, ZWIFT_COMPANY_ID, ZWIFT_SERVICE

    writes = []

    class Client:
        is_connected = True

        def __init__(self, device, disconnected_callback):
            self.device = device

        async def connect(self): ...
        async def start_notify(self, *_): ...

        async def write_gatt_char(self, _ch, data, response):
            writes.append(bytes(data))
            if data == RESET:
                self.is_connected = False

        async def disconnect(self):
            self.is_connected = False

    class Scanner:
        def __init__(self, callback):
            self.callback = callback

        async def __aenter__(self):
            other = SimpleNamespace(manufacturer_data={ZWIFT_COMPANY_ID: bytes.fromhex("0a")},
                                    service_uuids=[ZWIFT_SERVICE])
            mine = SimpleNamespace(manufacturer_data={ZWIFT_COMPANY_ID: bytes.fromhex("0b")},
                                   service_uuids=[ZWIFT_SERVICE])
            self.callback("dev-a", other)
            self.callback("dev-b", mine)
            return self

        async def __aexit__(self, *_):
            return False

    async def scenario():
        transport = BleakClickTransport(scanner=Scanner, client_factory=Client)
        part = await transport.find("0b", 1.0)
        assert part.kind == "0b" and transport._devices[part.key] == "dev-b"
        await transport.connect(part.key, print, print, print)
        await transport.reset_part(part.key)
        assert writes == [b"RideOn", RESET]
        assert part.key not in transport._clients

    asyncio.run(scenario())


def test_click_response_rejects_more_than_two_parts():
    from pydantic import ValidationError

    from routeride.api.click import ClickResponse

    assert ClickResponse(status="connected", parts=2, battery_pct=80, shifts=0,
                         minus_refresh=False).parts == 2
    for wrong in ({"parts": 3}, {"parts": -1}, {"battery_pct": 101}, {"shifts": -1}):
        with pytest.raises(ValidationError):
            ClickResponse(**{"status": "connected", "parts": 2, "battery_pct": 80, "shifts": 0,
                             "minus_refresh": False, **wrong})


# #178: two rides on 19 Dec 2026 ended when the PC's Bluetooth adapter dropped every link at
# once. The Click restart scanned actively every 40 s and the background search 8 s of every 13 s.


def test_restarted_part_is_connected_again_directly_without_a_scan(tmp_path):
    import json

    from routeride.diagnostic_trace import LogFile

    log = LogFile(tmp_path)

    async def scenario():
        fake, shifts, trace = FakeClick(), [], DiagnosticTrace(log)
        click = refreshing_service(fake, shifts, trace)
        await click.connect()
        await wait_for(lambda: any(e["event"] == "click_part_refreshed"
                                   for e in trace.snapshot()["events"]))
        assert getattr(fake, "finds", 0) == 0  # no scan for the restart
        assert fake.kind("0b").startswith("0bd")
        press(fake, ("0b", IDLE), ("0b", MINUS))
        await settle()
        assert shifts == [-1]
        await click.close()

    asyncio.run(scenario())
    lines = [json.loads(line) for line in log.path.read_text(encoding="utf-8").splitlines()]
    refreshed = [e for e in lines if e["event"] == "click_part_refreshed"]
    assert refreshed[0]["method"] == "direct"
    scans = [e for e in lines if e["event"] == "click_scan"]
    assert [(e["purpose"], e["method"]) for e in scans] == [("connect", "discover")]
    assert all(isinstance(e["duration_ms"], int) for e in scans)


def test_failed_direct_connection_falls_back_to_the_scan(tmp_path):
    import json

    from routeride.diagnostic_trace import LogFile

    log = LogFile(tmp_path)

    async def scenario():
        fake, shifts, trace = FakeClick(), [], DiagnosticTrace(log)
        fake.direct_fails = True
        click = refreshing_service(fake, shifts, trace)
        await click.connect()
        await wait_for(lambda: any(e["event"] == "click_part_refreshed"
                                   for e in trace.snapshot()["events"]))
        assert fake.direct_attempts >= 1 and fake.finds >= 1
        assert fake.kind("0b").startswith("0br")
        assert click.snapshot().parts == 2
        await click.close()

    asyncio.run(scenario())
    lines = [json.loads(line) for line in log.path.read_text(encoding="utf-8").splitlines()]
    assert any(e["event"] == "click_direct_failed" for e in lines)
    assert next(e for e in lines if e["event"] == "click_part_refreshed")["method"] == "scan"
    assert ("refresh", "find") in [(e["purpose"], e["method"]) for e in lines
                                   if e["event"] == "click_scan"]


def test_hanging_direct_connection_is_bounded_and_falls_back():
    async def scenario():
        fake, trace = FakeClick(), DiagnosticTrace()
        original = fake.connect

        async def connect(key, *callbacks):
            if "d" in key:
                await asyncio.Event().wait()  # Windows waits for an advert that never comes
            await original(key, *callbacks)

        fake.connect = connect
        click = refreshing_service(fake, [], trace)
        await click.connect()
        await wait_for(lambda: any(e["event"] == "click_part_refreshed"
                                   for e in trace.snapshot()["events"]))
        assert fake.kind("0b").startswith("0br") and click.snapshot().parts == 2
        assert not any(key.startswith("0bd") for key in click._kinds)
        await click.close()

    asyncio.run(scenario())


def test_search_pauses_double_up_to_one_minute():
    from routeride.application.click import (
        SEEK_ATTEMPTS,
        SEEK_INTERVAL_S,
        SEEK_PAUSE_MAX_S,
        SEEK_SCAN_S,
        seek_pauses,
    )

    pauses = seek_pauses(SEEK_INTERVAL_S, SEEK_PAUSE_MAX_S, SEEK_ATTEMPTS)
    assert pauses[:4] == [10.0, 20.0, 40.0, 60.0] and max(pauses) == 60.0
    # About 20 minutes as before, but scanning at most 8 s per pause instead of 8 s every 13 s.
    total_s = sum(pauses) + SEEK_ATTEMPTS * SEEK_SCAN_S
    assert 18 * 60 <= total_s <= 25 * 60
    assert SEEK_ATTEMPTS * SEEK_SCAN_S / total_s < 0.15
    assert seek_pauses(5.0, 1.0, 3) == [5.0, 5.0, 5.0]  # never below the first pause


def test_search_scans_for_the_missing_kind_and_logs_it(tmp_path):
    import json

    from routeride.diagnostic_trace import LogFile

    log = LogFile(tmp_path)

    async def scenario():
        fake = WakingClick([("0b",), (), ("0a",)])
        click = seeking_service(fake, [], DiagnosticTrace(log))
        await click.connect()
        asked = []
        original = fake.find

        async def find(kind, limit_s):
            asked.append((kind, limit_s))
            return await original(kind, limit_s)

        fake.find = find
        await wait_for(lambda: click.snapshot().parts == 2)
        assert {kind for kind, _ in asked} == {"0a"}
        assert all(limit_s == 8.0 for _, limit_s in asked)
        await click.close()

    asyncio.run(scenario())
    scans = [json.loads(line) for line in log.path.read_text(encoding="utf-8").splitlines()]
    scans = [e for e in scans if e["event"] == "click_scan" and e["purpose"] == "seek"]
    assert [(e["method"], e["found"]) for e in scans] == [("find", 0), ("find", 1)]


def test_search_without_a_known_missing_kind_discovers():
    async def scenario():
        fake = FakeClick(kinds=("0c",))  # an unknown part kind: both known kinds are missing
        discovers = []
        original = fake.discover

        async def discover():
            discovers.append(1)
            return await original()

        fake.discover = discover
        click = seeking_service(fake, [], attempts=2)
        await click.connect()
        await wait_for(lambda: len(discovers) >= 3)
        await click.close()

    asyncio.run(scenario())


def test_transport_connects_a_restarted_part_again_by_its_device():
    from types import SimpleNamespace

    from routeride.adapters.bleak_click import BleakClickTransport
    from routeride.domain.click_protocol import ZWIFT_COMPANY_ID, ZWIFT_SERVICE

    devices = []

    class Scanner:
        @classmethod
        async def discover(cls, timeout, return_adv):
            advert = SimpleNamespace(manufacturer_data={ZWIFT_COMPANY_ID: bytes.fromhex("0b")},
                                     service_uuids=[ZWIFT_SERVICE])
            return {"b": ("dev-b", advert)}

    class Client:
        is_connected = True

        def __init__(self, device, disconnected_callback):
            devices.append(device)

        async def connect(self): ...
        async def start_notify(self, *_): ...

        async def write_gatt_char(self, _ch, data, response):
            self.is_connected = data != bytes([0x18])

        async def disconnect(self):
            self.is_connected = False

    async def scenario():
        transport = BleakClickTransport(scanner=Scanner, client_factory=Client)
        (part,) = await transport.discover()
        await transport.connect(part.key, print, print, print)
        await transport.reset_part(part.key)
        again = transport.again(part.key, "0b")
        assert again is not None and again.key != part.key and again.kind == "0b"
        await transport.connect(again.key, print, print, print)
        assert devices == ["dev-b", "dev-b"]
        assert transport.again("unknown", "0b") is None

    asyncio.run(scenario())


class SlowScanClick(WakingClick):
    """The background search hangs in its scan, as a real 8 s scan holds the connection lock."""

    def __init__(self):
        super().__init__([("0b",), ()])
        self.scanning = asyncio.Event()
        self.release = asyncio.Event()

    async def find(self, kind, limit_s):
        self.scanning.set()
        await self.release.wait()
        return None


def test_switching_the_restart_does_not_wait_for_a_running_scan():
    # #211: the switch used to wait for the lock that the search holds during its scan.
    async def scenario():
        fake, trace = SlowScanClick(), DiagnosticTrace()
        click = seeking_service(fake, [], trace)
        await click.connect()
        await asyncio.wait_for(fake.scanning.wait(), 1)
        assert click._lock.locked()
        snapshot = await asyncio.wait_for(click.set_minus_refresh(True), 0.1)
        assert snapshot.minus_refresh is True
        assert (await asyncio.wait_for(click.set_minus_refresh(False), 0.1)).minus_refresh is False
        changed = [e["enabled"] for e in trace.snapshot()["events"]
                   if e["event"] == "click_minus_refresh_changed"]
        assert changed == [True, False]
        fake.release.set()
        await click.close()

    asyncio.run(scenario())


def test_connect_while_connected_answers_at_once_during_a_scan():
    async def scenario():
        fake = SlowScanClick()
        click = seeking_service(fake, [])
        await click.connect()
        await asyncio.wait_for(fake.scanning.wait(), 1)
        with pytest.raises(ClickUnavailable) as error:
            await asyncio.wait_for(click.connect(), 0.1)
        assert error.value.reason == "already_connected"
        assert click.status == "connected"
        fake.release.set()
        await click.close()

    asyncio.run(scenario())


def test_new_connection_after_a_loss_stops_the_old_search_first():
    async def scenario():
        fake = SlowScanClick()
        fake.scans = [fake.scans[0], fake.scans[0]]
        click = seeking_service(fake, [])
        await click.connect()
        await asyncio.wait_for(fake.scanning.wait(), 1)
        assert click._lock.locked()
        fake.lose("0b")
        assert click.status == "lost"
        # The hanging scan of the old connection is cancelled instead of awaited.
        snapshot = await asyncio.wait_for(click.connect(), 1)
        assert snapshot.status == "connected"
        await click.close()

    asyncio.run(scenario())
