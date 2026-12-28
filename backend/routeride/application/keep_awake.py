"""Keep screen and PC awake while a ride is running or paused (#261, ADR 0060)."""

from collections.abc import Callable
from typing import Literal, Protocol

from routeride.diagnostic_trace import DiagnosticTrace
from routeride.domain.training import Phase

KeepAwakeStatus = Literal["off", "active", "unsupported", "failed"]
AWAKE_PHASES = frozenset({Phase.RUNNING, Phase.PAUSED})


class PowerGuardError(Exception):
    """The operating system refused the request; `code` is its error number, if there is one."""

    def __init__(self, step: str, code: int | None = None) -> None:
        super().__init__(step)
        self.step = step
        self.code = code


class PowerGuard(Protocol):
    """One temporary request of this process; it never changes the user's energy settings."""

    supported: bool

    def acquire(self) -> None: ...

    def release(self) -> None: ...


class NoPowerGuard:
    """Systems without a native request: the browser's screen wake lock is used alone."""

    supported = False

    def acquire(self) -> None:
        raise PowerGuardError("unsupported")

    def release(self) -> None:
        return


class KeepAwake:
    """Follows the ride phase; a failure is logged and shown but never stops a ride."""

    def __init__(self, guard: PowerGuard, trace: DiagnosticTrace | None = None) -> None:
        self._guard = guard
        self._trace = trace
        self.status: KeepAwakeStatus = "off"

    def follow(self, phase: Phase) -> None:
        if phase in AWAKE_PHASES:
            if self.status == "off":
                self._acquire()
        else:
            self.release()

    def _acquire(self) -> None:
        if not self._guard.supported:
            self.status = "unsupported"
        else:
            self.status = "active" if self._call("acquire", self._guard.acquire) else "failed"
        self._log("keep_awake", status=self.status)

    def release(self) -> None:
        """Idempotent. Also after a failed request, so nothing half-requested stays behind."""
        if self.status == "off":
            return
        released = not self._guard.supported or self._call("release", self._guard.release)
        self.status = "off"
        self._log("keep_awake", status="released" if released else "release_failed")

    def _call(self, action: str, call: Callable[[], None]) -> bool:
        try:
            call()
        except PowerGuardError as error:
            self._log("keep_awake_error", action=action, step=error.step, code=error.code)
            return False
        return True

    def _log(self, event: str, **details: str | int | None) -> None:
        if self._trace is not None:
            self._trace.record(event, **details)
