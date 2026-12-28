"""Simulated trainer that speaks Direct Connect on a local TCP port (#256). No hardware."""

import asyncio
import struct
from contextlib import suppress

from routeride.adapters.dircon_codec import (
    HEADER_SIZE,
    Frame,
    Message,
    decode_header,
    decode_uuid,
    encode_frame,
    encode_uuid,
)
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    POWER_RANGE,
)

DEVICE_INFO = "0000180a-0000-1000-8000-00805f9b34fb"


class SimulatedTrainer:
    def __init__(self) -> None:
        self.port = 0
        self.services = [DEVICE_INFO, FTMS_SERVICE]
        # Property bits: read 1, write 2, notify 4. The Control Point is reported without indicate.
        self.characteristics = {FEATURE: 1, BIKE_DATA: 4, CONTROL_POINT: 2 | 4, POWER_RANGE: 1}
        self.values = {
            FEATURE: struct.pack("<II", 0x4002, 1 << 3),
            POWER_RANGE: struct.pack("<hhH", 0, 1000, 1),
        }
        self.commands: list[bytes] = []
        self.connections = 0
        self.open = 0
        self.target_power_w = 0
        self.mute: set[int] = set()  # message types without any answer
        self.errors: dict[int, int] = {}  # message type -> response code
        self.raw_reply: bytes | None = None
        self.split = False
        self._subscribed: set[str] = set()
        self._writer: asyncio.StreamWriter | None = None
        self._server: asyncio.Server | None = None

    async def __aenter__(self) -> "SimulatedTrainer":
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._server is not None
        self.drop()
        self._server.close()
        await asyncio.sleep(0)

    def drop(self) -> None:
        if self._writer is not None:
            self._writer.transport.abort()

    async def _send(self, writer: asyncio.StreamWriter, data: bytes) -> None:
        if not self.split:
            writer.write(data)
            return
        for i in range(0, len(data), 5):
            writer.write(data[i : i + 5])
            await writer.drain()
            await asyncio.sleep(0)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        self.open += 1
        self._writer = writer
        self._subscribed.clear()
        with suppress(asyncio.IncompleteReadError, ConnectionError):
            while True:
                head, length = decode_header(await reader.readexactly(HEADER_SIZE))
                body = await reader.readexactly(length)
                await self._answer(writer, head, body)
        self.open -= 1
        writer.close()

    async def _answer(self, writer: asyncio.StreamWriter, head: Frame, body: bytes) -> None:
        if head.message in self.mute:
            return
        if self.raw_reply is not None:
            writer.write(self.raw_reply)
            return
        code = self.errors.get(head.message, 0)
        if code:
            writer.write(encode_frame(Frame(head.message, head.sequence, code)))
            return
        answer, indication = b"", None
        if head.message == Message.DISCOVER_SERVICES:
            answer = b"".join(encode_uuid(s) for s in self.services)
        elif head.message == Message.DISCOVER_CHARACTERISTICS:
            answer = body + b"".join(
                encode_uuid(c) + bytes((bits,)) for c, bits in self.characteristics.items()
            )
        elif head.message == Message.READ:
            answer = body + self.values[decode_uuid(body)]
        elif head.message == Message.ENABLE_NOTIFICATIONS:
            self._subscribed.add(decode_uuid(body[:16]))
            answer = body[:16]
        elif head.message == Message.WRITE:
            command = body[16:]
            self.commands.append(command)
            if command[0] == 0x05:
                self.target_power_w = int.from_bytes(command[1:3], "little")
            answer = body[:16]
            indication = bytes((0x80, command[0], 1))
        await self._send(writer, encode_frame(Frame(head.message, head.sequence, 0, answer)))
        if indication is not None:
            self.notify(CONTROL_POINT, indication)

    def notify(self, characteristic: str, value: bytes) -> None:
        assert self._writer is not None
        if characteristic in self._subscribed:
            self._writer.write(
                encode_frame(Frame(Message.NOTIFICATION, 0, 0, encode_uuid(characteristic) + value))
            )

    def ride(self, power_w: int, cadence_rpm: float | None = 80) -> None:
        """Indoor Bike Data with speed, power and, if known, cadence."""
        flags = 0x40 | (0x04 if cadence_rpm is not None else 0)
        value = struct.pack("<HH", flags, 2500)
        if cadence_rpm is not None:
            value += struct.pack("<H", round(cadence_rpm * 2))
        self.notify(BIKE_DATA, value + struct.pack("<h", power_w))
