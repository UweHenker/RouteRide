"""Native requests against display off, screen saver and sleep (#261, ADR 0060).

Windows: power request of this process (PowerCreateRequest/PowerSetRequest). macOS: the system's own
`caffeinate`, which holds the assertions and ends together with this process. Both leave the energy
settings untouched, respect manual locking and vanish when RouteRide ends, even after a crash.
"""

import ctypes
import os
import subprocess
import sys
from ctypes import wintypes
from typing import Any

from routeride.application.keep_awake import NoPowerGuard, PowerGuard, PowerGuardError

REASON = "RouteRide: Training läuft"

# winnt.h / minwinbase.h
POWER_REQUEST_CONTEXT_VERSION = 0
POWER_REQUEST_CONTEXT_SIMPLE_STRING = 0x1
POWER_REQUEST_DISPLAY_REQUIRED = 0
POWER_REQUEST_SYSTEM_REQUIRED = 1
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

CAFFEINATE = "/usr/bin/caffeinate"
CAFFEINATE_STOP_S = 2.0


class _DetailedReason(ctypes.Structure):
    _fields_ = [
        ("LocalizedReasonModule", wintypes.HMODULE),
        ("LocalizedReasonId", wintypes.ULONG),
        ("ReasonStringCount", wintypes.ULONG),
        ("ReasonStrings", ctypes.POINTER(wintypes.LPWSTR)),
    ]


class _Reason(ctypes.Union):
    _fields_ = [("Detailed", _DetailedReason), ("SimpleReasonString", wintypes.LPWSTR)]


class ReasonContext(ctypes.Structure):
    _fields_ = [("Version", wintypes.ULONG), ("Flags", wintypes.DWORD), ("Reason", _Reason)]


def _kernel32() -> Any:
    # Resolved by name: ctypes.WinDLL exists on Windows only, also for type checkers and tests.
    kernel32 = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)  # noqa: B009
    kernel32.PowerCreateRequest.argtypes = [ctypes.POINTER(ReasonContext)]
    kernel32.PowerCreateRequest.restype = wintypes.HANDLE
    for function in (kernel32.PowerSetRequest, kernel32.PowerClearRequest):
        function.argtypes = [wintypes.HANDLE, ctypes.c_int]
        function.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32


def _last_error() -> int | None:
    read = getattr(ctypes, "get_last_error", None)
    return read() if read is not None else None


class WindowsPowerGuard:
    supported = True

    def __init__(self, kernel32: Any = None) -> None:
        self._kernel32 = kernel32
        self._handle: Any = None

    def acquire(self) -> None:
        if self._handle is not None:
            return
        if self._kernel32 is None:
            self._kernel32 = _kernel32()
        context = ReasonContext(POWER_REQUEST_CONTEXT_VERSION, POWER_REQUEST_CONTEXT_SIMPLE_STRING)
        context.Reason.SimpleReasonString = REASON
        handle = self._kernel32.PowerCreateRequest(ctypes.byref(context))
        if handle is None or handle == INVALID_HANDLE_VALUE:
            raise PowerGuardError("create", _last_error())
        self._handle = handle
        for step, request in (
            ("display", POWER_REQUEST_DISPLAY_REQUIRED),
            ("system", POWER_REQUEST_SYSTEM_REQUIRED),
        ):
            if not self._kernel32.PowerSetRequest(handle, request):
                code = _last_error()
                self.release()
                raise PowerGuardError(step, code)

    def release(self) -> None:
        handle, self._handle = self._handle, None
        if handle is None:
            return
        # Closing the only handle of a power request ends all of its requests; clear them first so
        # the system shows them as finished at once.
        self._kernel32.PowerClearRequest(handle, POWER_REQUEST_DISPLAY_REQUIRED)
        self._kernel32.PowerClearRequest(handle, POWER_REQUEST_SYSTEM_REQUIRED)
        if not self._kernel32.CloseHandle(handle):
            raise PowerGuardError("close", _last_error())


class MacPowerGuard:
    supported = True

    def __init__(self, command: str = CAFFEINATE) -> None:
        self._command = command
        self._process: subprocess.Popen[bytes] | None = None

    def acquire(self) -> None:
        if self._process is not None:
            return
        try:
            # -d display (also the idle screen saver), -i idle sleep, -w ends with this process.
            self._process = subprocess.Popen(
                [self._command, "-d", "-i", "-w", str(os.getpid())],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            raise PowerGuardError("start", error.errno) from error

    def release(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        process.terminate()
        try:
            process.wait(CAFFEINATE_STOP_S)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def platform_power_guard(platform: str = sys.platform) -> PowerGuard:
    if platform == "win32":
        return WindowsPowerGuard()
    if platform == "darwin":
        return MacPowerGuard()
    return NoPowerGuard()
