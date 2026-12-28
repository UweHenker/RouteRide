"""FTMS over the home network: Wahoo Direct Connect as a GATT transport (#256, ADR 0061).

Same contract and the same bounded commands as Bluetooth, so trainer, load control and safety rules
above stay the same. RouteRide only opens an outgoing connection; it offers nothing to the network.
"""

import asyncio
import socket
from collections.abc import Awaitable, Callable
from contextlib import suppress
from ipaddress import IPv4Address

from routeride.adapters.dircon_codec import (
    HEADER_SIZE,
    RESPONSE_CODES,
    DirconProtocolError,
    Frame,
    Message,
    decode_characteristics,
    decode_header,
    decode_services,
    encode_frame,
    encode_uuid,
    split_value,
)
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    POWER_RANGE,
    Advertisement,
    FTMSLinkError,
    GattProfile,
    Notification,
    require_bounded_control,
)
from routeride.adapters.mdns import ServiceInstance, browse
from routeride.diagnostic_trace import trace_event

# Port of the known reimplementations; a trainer found by mDNS names its own port.
DIRCON_PORT = 36866
CONNECT_TIMEOUT_S = 5.0
REQUEST_TIMEOUT_S = 3.0
CLOSE_TIMEOUT_S = 1.0
MAX_TRAINERS = 16


class DirconRequestError(OSError):
    """The trainer answered a request with an error code."""

    def __init__(self, message: Message, code: int) -> None:
        super().__init__(RESPONSE_CODES.get(code, "unknown_code"))
        self.message = message
        self.code = code


def trainer_address(value: str) -> str:
    """A typed address must be a device of the home network, never this PC or the internet."""
    address = IPv4Address(value.strip())
    if (not address.is_private or address.is_loopback or address.is_unspecified
            or address.is_multicast or address.is_reserved):
        raise ValueError("Not an address of the home network")
    return str(address)


class DirconTransport:
    readable = frozenset({FEATURE, POWER_RANGE})
    notifiable = frozenset({BIKE_DATA, CONTROL_POINT})

    def __init__(
        self,
        address: str | None = None,
        *,
        port: int = DIRCON_PORT,
        browser: Callable[[], Awaitable[list[ServiceInstance]]] = browse,
        check_address: Callable[[str], str] = trainer_address,
        request_timeout_s: float = REQUEST_TIMEOUT_S,
    ) -> None:
        self._address = check_address(address) if address is not None else None
        self._port = port
        self._browser = browser
        self._check_address = check_address
        self._request_timeout_s = request_timeout_s
        self._endpoints: dict[str, tuple[str, int]] = {}
        self._writer: asyncio.StreamWriter | None = None
        self._receiver: asyncio.Task[None] | None = None
        self._lost: Callable[[], None] | None = None
        self._callbacks: dict[str, Notification] = {}
        self._requests = asyncio.Lock()
        self._pending: tuple[Message, int, asyncio.Future[Frame]] | None = None
        self._sequence = 0

    @property
    def connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    async def discover(self) -> tuple[Advertisement, ...]:
        self._endpoints.clear()
        if self._address is not None:
            # A typed address is only offered once a trainer has really answered there.
            self._endpoints["manual"] = (self._address, self._port)
            try:
                profile = await self.connect("manual")
            finally:
                await self.disconnect()
            return (Advertisement("manual", f"WLAN-Trainer {self._address}", profile.services),)
        results = []
        for instance in (await self._browser())[:MAX_TRAINERS]:
            try:
                address = self._check_address(instance.address)
            except ValueError:
                trace_event("dircon_instance_ignored", reason="address")
                continue
            device_id = f"mdns:{len(results)}"
            self._endpoints[device_id] = (address, instance.port)
            # The service type only says "Wahoo Direct Connect"; connect() checks for FTMS.
            results.append(Advertisement(
                device_id, (instance.name or "WLAN-Trainer")[:100], frozenset({FTMS_SERVICE})
            ))
        return tuple(results)

    async def connect(self, device_id: str) -> GattProfile:
        if self._writer is not None or device_id not in self._endpoints:
            raise OSError("Select a trainer from the latest search")
        address, port = self._endpoints[device_id]
        trace_event("dircon_connect", port=port, timeout_s=CONNECT_TIMEOUT_S)
        prepared = False
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT_S):
                reader, writer = await asyncio.open_connection(address, port)
            self._writer = writer
            sock = writer.get_extra_info("socket")
            if sock is not None:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            self._sequence = 0
            self._receiver = asyncio.create_task(self._receive(reader, writer))
            services = decode_services((await self._request(Message.DISCOVER_SERVICES)).body)
            characteristics: dict[str, frozenset[str]] = {}
            if FTMS_SERVICE in services:
                reply = await self._request(
                    Message.DISCOVER_CHARACTERISTICS, encode_uuid(FTMS_SERVICE)
                )
                characteristics = decode_characteristics(reply.body, FTMS_SERVICE)
                control = characteristics.get(CONTROL_POINT, frozenset())
                if "notify" in control:
                    # Direct Connect has one message for both; the FTMS answers arrive the same way.
                    characteristics[CONTROL_POINT] = control | {"indicate"}
            prepared = True
            trace_event("dircon_connected", ftms_present=FTMS_SERVICE in services,
                        services=len(services), characteristics=len(characteristics))
            return GattProfile(services, characteristics)
        except (DirconProtocolError, DirconRequestError) as error:
            trace_event("dircon_connect_failed", reason="dircon_protocol", message=str(error))
            raise FTMSLinkError("dircon_protocol") from error
        except TimeoutError as error:
            trace_event("dircon_connect_failed", reason="dircon_timeout")
            raise FTMSLinkError("dircon_timeout") from error
        except OSError as error:
            trace_event("dircon_connect_failed", reason="dircon_unreachable", errno=error.errno)
            raise FTMSLinkError("dircon_unreachable", error.errno) from error
        finally:
            if not prepared:
                await self.disconnect()

    async def _receive(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        reason = "closed_by_trainer"
        failure: OSError = ConnectionResetError("Direct Connect link lost")
        try:
            while True:
                frame, length = decode_header(await reader.readexactly(HEADER_SIZE))
                body = await reader.readexactly(length)
                self._dispatch(Frame(frame.message, frame.sequence, frame.response_code, body))
        except asyncio.IncompleteReadError:
            pass
        except DirconProtocolError as error:
            reason = f"protocol: {error}"
            failure = error
        except OSError as error:
            reason = type(error).__name__
        if self._writer is not writer:
            return  # Disconnected on purpose meanwhile.
        trace_event("dircon_link_lost", reason=reason)
        writer.close()
        if self._pending is not None and not self._pending[2].done():
            self._pending[2].set_exception(failure)
        if self._lost is not None:
            self._lost()

    def _dispatch(self, frame: Frame) -> None:
        if frame.message == Message.NOTIFICATION:
            characteristic, value = split_value(frame.body)
            callback = self._callbacks.get(characteristic)
            if callback is not None:
                callback(value)
            return
        pending = self._pending
        if (pending is None or pending[2].done()
                or (frame.message, frame.sequence) != (pending[0], pending[1])):
            # E.g. the late answer to a request that already timed out.
            trace_event("dircon_reply_ignored", message=frame.message)
            return
        pending[2].set_result(frame)

    async def _request(self, message: Message, body: bytes = b"") -> Frame:
        async with self._requests:
            writer = self._writer
            if writer is None or writer.is_closing():
                raise OSError("Direct Connect link is closed")
            self._sequence = self._sequence % 255 + 1
            reply: asyncio.Future[Frame] = asyncio.get_running_loop().create_future()
            self._pending = (message, self._sequence, reply)
            try:
                async with asyncio.timeout(self._request_timeout_s):
                    writer.write(encode_frame(Frame(message, self._sequence, 0, body)))
                    await writer.drain()
                    frame = await reply
            finally:
                self._pending = None
                if reply.done() and not reply.cancelled():
                    reply.exception()  # Also consume an error that nobody waits for any more.
            if frame.response_code != 0:
                raise DirconRequestError(message, frame.response_code)
            return frame

    def on_disconnect(self, callback: Callable[[], None] | None) -> None:
        self._lost = callback

    async def read(self, characteristic: str) -> bytes:
        if characteristic not in self.readable:
            raise OSError("Only FTMS capabilities can be read")
        try:
            reply = await self._request(Message.READ, encode_uuid(characteristic))
            answered, value = split_value(reply.body)
        except (OSError, TimeoutError) as error:
            trace_event("dircon_read_failed", characteristic=characteristic,
                        error_type=type(error).__name__)
            raise
        if answered != characteristic:
            raise DirconProtocolError("answer for another characteristic")
        trace_event("dircon_read_finished", characteristic=characteristic, size=len(value))
        return value

    async def subscribe(self, characteristic: str, callback: Notification) -> None:
        if characteristic not in self.notifiable:
            raise OSError("Only bike data and control responses can be subscribed")
        self._callbacks[characteristic] = callback
        try:
            await self._request(
                Message.ENABLE_NOTIFICATIONS, encode_uuid(characteristic) + b"\x01"
            )
        except (OSError, TimeoutError) as error:
            self._callbacks.pop(characteristic, None)
            trace_event("dircon_subscribe_failed", characteristic=characteristic,
                        error_type=type(error).__name__)
            raise
        trace_event("dircon_subscribed", characteristic=characteristic)

    async def write_control(self, payload: bytes) -> None:
        require_bounded_control(payload, connected=self.connected)
        await self._request(Message.WRITE, encode_uuid(CONTROL_POINT) + payload)

    async def disconnect(self) -> None:
        self._lost = None
        self._callbacks.clear()
        writer, self._writer = self._writer, None
        receiver, self._receiver = self._receiver, None
        if self._pending is not None and not self._pending[2].done():
            self._pending[2].set_exception(ConnectionResetError("Direct Connect link closed"))
        if receiver is not None:
            receiver.cancel()
            await asyncio.wait({receiver})  # Never swallows a cancellation of this task.
        if writer is not None:
            writer.close()
            # The link may already be broken; closing it must not fail then.
            with suppress(OSError, TimeoutError):
                async with asyncio.timeout(CLOSE_TIMEOUT_S):
                    await writer.wait_closed()
            trace_event("dircon_disconnected")
