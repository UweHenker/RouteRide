"""#256: one-shot DNS-SD lookup against a simulated responder on loopback."""

import asyncio

import pytest

from routeride.adapters.mdns import (
    ALL_SERVICES,
    PTR,
    SRV,
    TRAINER_SERVICE,
    A,
    DnsFormatError,
    Records,
    browse,
    encode_query,
)
from routeride.diagnostic_trace import DiagnosticTrace, active_trace

SERVICE = tuple(TRAINER_SERVICE.split("."))
INSTANCE = ("KICKR CORE TEST", *SERVICE)
HOST = ("KICKR-CORE-TEST", "local")


def raw(name):
    return b"".join(bytes((len(x),)) + x.encode() for x in name) + b"\0"


def record(name, kind, data):
    head = name if isinstance(name, bytes) else raw(name)
    size = len(data).to_bytes(2, "big")
    return head + kind.to_bytes(2, "big") + b"\x80\x01" + bytes(4) + size + data


PTR_RECORD = record(SERVICE, PTR, raw(INSTANCE))
SRV_RECORD = record(INSTANCE, SRV, bytes(4) + (36866).to_bytes(2, "big") + raw(HOST))
A_RECORD = record(HOST, A, bytes((192, 168, 1, 20)))


def reply(*records):
    return b"\0\0\x84\0" + bytes(2) + len(records).to_bytes(2, "big") + bytes(4) + b"".join(records)


class Responder(asyncio.DatagramProtocol):
    def __init__(self, answers):
        self.answers = answers
        self.queries = []

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.queries.append(data)
        for answer in self.answers(len(self.queries), data):
            self.transport.sendto(answer, addr)


def ask(answers, **kwargs):
    async def scenario():
        loop = asyncio.get_running_loop()
        transport, responder = await loop.create_datagram_endpoint(
            lambda: Responder(answers), local_addr=("127.0.0.1", 0))
        try:
            found = await browse(target=transport.get_extra_info("sockname"),
                                 interfaces=["0.0.0.0"], round_s=0.05, **kwargs)
        finally:
            transport.close()
        return found, responder.queries

    return asyncio.run(scenario())


def test_a_complete_reply_needs_one_question():
    found, queries = ask(lambda *_: [reply(PTR_RECORD, SRV_RECORD, A_RECORD)])
    assert [(f.name, f.address, f.port) for f in found] == [
        ("KICKR CORE TEST", "192.168.1.20", 36866)]
    assert len(queries) == 1
    assert raw(SERVICE) in queries[0] and queries[0].endswith(b"\x00\x0c\x80\x01")


def test_missing_records_are_asked_for():
    steps = {1: PTR_RECORD, 2: SRV_RECORD, 3: A_RECORD}
    found, queries = ask(lambda count, _: [reply(steps[count])])
    assert len(found) == 1 and len(queries) == 3
    assert raw(INSTANCE) in queries[1] and raw(HOST).lower() in queries[2]


def test_nothing_and_damaged_replies_find_nothing():
    assert ask(lambda *_: [])[0] == []
    damaged = reply(PTR_RECORD, SRV_RECORD, A_RECORD)
    assert ask(lambda *_: [damaged[:n] for n in range(0, len(damaged), 3)])[0] == []
    # A damaged reply does not hide a good one.
    assert len(ask(lambda *_: [damaged[:40], damaged])[0]) == 1


def test_compressed_names_are_read_and_loops_rejected():
    pointer = b"\xc0\x0c"  # the owner name of the first record at offset 12
    first = record(SERVICE, PTR, b"\x0fKICKR CORE TEST" + pointer)
    records = Records(SERVICE)
    records.add(reply(first))
    assert list(records.instances.values()) == [INSTANCE]
    with pytest.raises(DnsFormatError):
        Records(SERVICE).add(reply(record(b"\xc0\x0c", PTR, raw(INSTANCE))))
    with pytest.raises(DnsFormatError):
        Records(SERVICE).add(b"\0\0\x84\0" + b"\xff" * 8)


def test_queries_of_others_and_other_services_are_ignored():
    records = Records(SERVICE)
    records.add(encode_query([(SERVICE, PTR)]))
    records.add(reply(record(("_http", "_tcp", "local"), PTR, raw(INSTANCE))))
    assert records.instances == {} and records.complete() == []


def test_without_any_interface_the_failure_is_reported():
    with pytest.raises(OSError):
        asyncio.run(browse(interfaces=["203.0.113.7"], round_s=0.01))


def test_the_log_tells_a_silent_trainer_from_a_silent_network():
    def browse_events(answers):
        trace = DiagnosticTrace()
        token = active_trace.set(trace)
        try:
            found, queries = ask(answers)
        finally:
            active_trace.reset(token)
        return found, queries, trace.snapshot()["events"][-1]

    everything = raw(ALL_SERVICES.split("."))
    printer = record(everything, PTR, raw(("_ipp", "_tcp", "local")))
    found, queries, event = browse_events(
        lambda _, query: [reply(printer)] if everything in query else [])
    assert found == [] and [everything in query for query in queries] == [False, False, True]
    assert (event["event"], event["instances"], event["replies"]) == ("mdns_browse", 0, 1)
    found, _, event = browse_events(lambda *_: [])
    assert found == [] and event["replies"] == 0
