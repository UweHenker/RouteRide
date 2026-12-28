"""Message format of Wahoo Direct Connect ("DIRCON"), FTMS over TCP (#256, ADR 0061).

Wahoo publishes no specification. The format follows the open reimplementation
https://github.com/Berg0162/DirCon and is not confirmed with a real trainer yet. No I/O here.
"""

from dataclasses import dataclass
from enum import IntEnum
from uuid import UUID

VERSION = 1
HEADER_SIZE = 6
UUID_SIZE = 16
# GATT values are at most 512 bytes; service lists are short. Everything longer is no trainer.
MAX_BODY_SIZE = 4096


class Message(IntEnum):
    DISCOVER_SERVICES = 0x01
    DISCOVER_CHARACTERISTICS = 0x02
    READ = 0x03
    WRITE = 0x04
    ENABLE_NOTIFICATIONS = 0x05
    NOTIFICATION = 0x06


RESPONSE_CODES = {
    0: "success", 1: "unknown_message_type", 2: "unexpected_error", 3: "service_not_found",
    4: "characteristic_not_found", 5: "operation_not_supported", 6: "write_failed",
    7: "unknown_protocol",
}
PROPERTIES = {0x01: "read", 0x02: "write", 0x04: "notify", 0x08: "indicate"}


class DirconProtocolError(OSError):
    """The peer does not speak the expected format: the link is unusable, like a broken one."""


@dataclass(frozen=True)
class Frame:
    message: int
    sequence: int
    response_code: int
    body: bytes = b""


def encode_frame(frame: Frame) -> bytes:
    if len(frame.body) > MAX_BODY_SIZE:
        raise ValueError("DIRCON body too long")
    return bytes(
        (VERSION, frame.message, frame.sequence, frame.response_code)
    ) + len(frame.body).to_bytes(2, "big") + frame.body


def decode_header(header: bytes) -> tuple[Frame, int]:
    """Frame without body and the number of body bytes that follow."""
    if len(header) != HEADER_SIZE:
        raise DirconProtocolError("incomplete header")
    if header[0] != VERSION:
        raise DirconProtocolError("unknown version")
    length = int.from_bytes(header[4:6], "big")
    if length > MAX_BODY_SIZE:
        raise DirconProtocolError("body too long")
    return Frame(header[1], header[2], header[3]), length


def encode_uuid(value: str) -> bytes:
    return UUID(value).bytes


def decode_uuid(value: bytes) -> str:
    if len(value) != UUID_SIZE:
        raise DirconProtocolError("invalid UUID")
    return str(UUID(bytes=value))


def decode_services(body: bytes) -> frozenset[str]:
    if len(body) % UUID_SIZE:
        raise DirconProtocolError("invalid service list")
    return frozenset(
        decode_uuid(body[i : i + UUID_SIZE]) for i in range(0, len(body), UUID_SIZE)
    )


def decode_characteristics(body: bytes, service: str) -> dict[str, frozenset[str]]:
    entries = body[UUID_SIZE:]
    if decode_uuid(body[:UUID_SIZE]) != service or len(entries) % (UUID_SIZE + 1):
        raise DirconProtocolError("invalid characteristic list")
    result = {}
    for i in range(0, len(entries), UUID_SIZE + 1):
        bits = entries[i + UUID_SIZE]
        result[decode_uuid(entries[i : i + UUID_SIZE])] = frozenset(
            name for bit, name in PROPERTIES.items() if bits & bit
        )
    return result


def split_value(body: bytes) -> tuple[str, bytes]:
    """Characteristic and value of a read response or a notification."""
    return decode_uuid(body[:UUID_SIZE]), body[UUID_SIZE:]
