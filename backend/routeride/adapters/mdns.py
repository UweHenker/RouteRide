"""One-shot mDNS/DNS-SD lookup of trainers in the home network (#256, ADR 0061).

RFC 6762 section 5.1: a query from an ephemeral port is answered by unicast, so nothing listens on
port 5353 and RouteRide opens no port for others. Replies come from the network and are untrusted.
"""

import asyncio
import socket
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from ipaddress import IPv4Address

from routeride.diagnostic_trace import trace_event

MDNS_ADDRESS = ("224.0.0.251", 5353)
TRAINER_SERVICE = "_wahoo-fitness-tnp._tcp.local"
# RFC 6763 section 9: every device with any service answers this.
ALL_SERVICES = "_services._dns-sd._udp.local"
QUERY_ROUNDS = 3
ROUND_S = 1.0
MAX_RECORDS = 256
MAX_NAME_LABELS = 32
A, PTR, SRV = 1, 12, 33
CLASS_IN = 1
UNICAST_REPLY = 0x8000

Name = tuple[str, ...]


@dataclass(frozen=True)
class ServiceInstance:
    name: str
    address: str
    port: int


class DnsFormatError(ValueError):
    pass


def _key(name: Name) -> Name:
    return tuple(label.casefold() for label in name)


def encode_query(questions: Sequence[tuple[Name, int]]) -> bytes:
    packet = bytes(4) + len(questions).to_bytes(2, "big") + bytes(6)
    for name, kind in questions:
        for label in name:
            raw = label.encode()
            packet += bytes((len(raw),)) + raw
        packet += b"\0" + kind.to_bytes(2, "big") + (CLASS_IN | UNICAST_REPLY).to_bytes(2, "big")
    return packet


def _read_name(packet: bytes, offset: int) -> tuple[Name, int]:
    labels: list[str] = []
    end: int | None = None
    while True:
        if offset >= len(packet):
            raise DnsFormatError("name outside packet")
        length = packet[offset]
        if length & 0xC0 == 0xC0:
            if offset + 1 >= len(packet):
                raise DnsFormatError("pointer outside packet")
            target = (length & 0x3F) << 8 | packet[offset + 1]
            if target >= offset:
                raise DnsFormatError("pointer does not lead backwards")
            end = offset + 2 if end is None else end
            offset = target
            continue
        if length & 0xC0:
            raise DnsFormatError("unknown label type")
        offset += 1
        if length == 0:
            return tuple(labels), offset if end is None else end
        if offset + length > len(packet) or len(labels) >= MAX_NAME_LABELS:
            raise DnsFormatError("label outside packet")
        labels.append(packet[offset : offset + length].decode("utf-8", "replace"))
        offset += length


@dataclass
class Records:
    """Collected answers of all replies; incomplete ones ask for the missing records."""

    service: Name
    instances: dict[Name, Name] = field(default_factory=dict)
    servers: dict[Name, tuple[Name, int]] = field(default_factory=dict)
    addresses: dict[Name, str] = field(default_factory=dict)

    def add(self, packet: bytes) -> None:
        if len(packet) < 12 or not packet[2] & 0x80:
            return  # Too short or a query, not a reply.
        counts = [int.from_bytes(packet[i : i + 2], "big") for i in range(4, 12, 2)]
        if sum(counts) > MAX_RECORDS:
            raise DnsFormatError("too many records")
        offset = 12
        for _ in range(counts[0]):
            offset = _read_name(packet, offset)[1] + 4
        for _ in range(sum(counts[1:])):
            name, offset = _read_name(packet, offset)
            kind = int.from_bytes(packet[offset : offset + 2], "big")
            size = int.from_bytes(packet[offset + 8 : offset + 10], "big")
            offset += 10
            if offset + size > len(packet):
                raise DnsFormatError("record outside packet")
            if kind == PTR and _key(name) == self.service:
                instance = _read_name(packet, offset)[0]
                self.instances.setdefault(_key(instance), instance)
            elif kind == SRV and size >= 7:
                port = int.from_bytes(packet[offset + 4 : offset + 6], "big")
                self.servers[_key(name)] = (_key(_read_name(packet, offset + 6)[0]), port)
            elif kind == A and size == 4:
                self.addresses[_key(name)] = str(IPv4Address(packet[offset : offset + 4]))
            offset += size

    def missing(self) -> list[tuple[Name, int]]:
        questions: list[tuple[Name, int]] = []
        for key, instance in self.instances.items():
            server = self.servers.get(key)
            if server is None:
                questions.append((instance, SRV))
            elif server[0] not in self.addresses:
                questions.append((server[0], A))
        return questions

    def complete(self) -> list[ServiceInstance]:
        found = []
        for key, instance in self.instances.items():
            host, port = self.servers.get(key, ((), 0))
            address = self.addresses.get(host)
            if address is not None and port:
                found.append(ServiceInstance(instance[0] if instance else "", address, port))
        return found


class _Replies(asyncio.DatagramProtocol):
    def __init__(self, records: Records) -> None:
        self._records = records
        self.received = 0

    def datagram_received(self, data: bytes, addr: object) -> None:
        self.received += 1
        try:
            self._records.add(data)
        except (DnsFormatError, IndexError) as error:
            trace_event("mdns_reply_ignored", error_type=type(error).__name__)


def local_interfaces() -> list[str]:
    """IPv4 addresses of this PC. A PC with VPN or virtual adapters would otherwise ask only one."""
    found = ["0.0.0.0"]
    with suppress(OSError):
        for entry in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = str(entry[4][0])
            if address not in found and not address.startswith("127."):
                found.append(address)
    return found


def _socket(interface: str) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setblocking(False)
        if interface != "0.0.0.0":
            sock.setsockopt(
                socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(interface)
            )
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        sock.bind((interface, 0))
    except OSError:
        sock.close()
        raise
    return sock


async def browse(
    service: str = TRAINER_SERVICE,
    *,
    target: tuple[str, int] = MDNS_ADDRESS,
    interfaces: Sequence[str] | None = None,
    round_s: float = ROUND_S,
) -> list[ServiceInstance]:
    """Ask a few times and return every completely described instance; no lasting listener."""
    name = tuple(service.split("."))
    records = Records(_key(name))
    loop = asyncio.get_running_loop()
    transports: list[asyncio.DatagramTransport] = []
    protocols: list[_Replies] = []
    failure: OSError | None = None
    chosen = await asyncio.to_thread(local_interfaces) if interfaces is None else interfaces
    try:
        for interface in chosen:
            try:
                transport, protocol = await loop.create_datagram_endpoint(
                    lambda: _Replies(records), sock=_socket(interface)
                )
            except OSError as error:
                failure = error
                continue
            transports.append(transport)
            protocols.append(protocol)
        if not transports:
            raise failure or OSError("No network interface")
        for number in range(1, QUERY_ROUNDS + 1):
            questions = [(name, PTR), *records.missing()]
            if number == QUERY_ROUNDS and not records.instances:
                # Tells a silent trainer from a network or firewall that lets no reply through.
                questions.append((tuple(ALL_SERVICES.split(".")), PTR))
            query = encode_query(questions)
            for transport in transports:
                # A network without a route reports the error to the protocol or here; others go on.
                with suppress(OSError):
                    transport.sendto(query, target)
            await asyncio.sleep(round_s)
            if records.instances and not records.missing():
                break
    finally:
        for transport in transports:
            transport.close()
    trace_event("mdns_browse", interfaces=len(transports), instances=len(records.instances),
                complete=len(records.complete()),
                replies=sum(protocol.received for protocol in protocols))
    return records.complete()
